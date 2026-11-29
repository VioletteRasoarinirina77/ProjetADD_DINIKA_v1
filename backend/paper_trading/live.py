"""Paper-trading en direct (D8) : décisions reçues, exécution simulée, journal persistant.

Routes de l'offre technique §2.7 : `POST /simulation/decision`, `GET /simulation/journal`,
`GET /simulation/performance` (main.py). Aucun ordre réel n'est jamais passé.

Règles d'exécution, identiques au backtest D3 (backtest/simulator.py) et au portefeuille
(paper_trading/portfolio.py) :

- une décision « entrer » prise sur la bougie t est exécutée à l'Open de la bougie t+1
  (aucune fuite du futur) ;
- taille, stop-loss et take-profit sont calculés à l'exécution, sur le prix d'entrée réel, avec
  l'ATR connu à la décision et le capital courant (D4, D-012) ; plafond d'exposition par trade et
  coupe-circuit de perte globale compris (D-028, D-034) ;
- la bougie d'entrée est testée contre le stop et le take-profit (D-020), stop prioritaire, sortie
  à l'Open en cas de gap (D-017) ; coût = spread + commission par contrat (D-031) ;
- une seule position par instrument ; plafond d'exposition du portefeuille (D-022).

Source des décisions : « quant » (signal quantitatif seul, mode dégradé si la piste IA est
indisponible) ou « fusion » (signal fusionné de D6, quand son contrat sera défini). Le journal est
un fichier JSON Lines en ajout seulement, relu au démarrage : capital, positions et ordres en
attente survivent à un redémarrage.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from config.instruments import obtenir_config
from contracts.schemas import Bougie
from paper_trading.portfolio import PLAFOND_EXPOSITION_RATIO_DEFAUT, prix_de_sortie
from risk.perte_globale import entree_autorisee_par_perte_globale
from risk.position_sizing import calculer_risque


class Decision(BaseModel):
    """Décision transmise au paper-trading (par D6, D7 ou le signal quantitatif seul)."""

    instrument_id: str
    decision: Literal["entrer", "attendre"]
    source: Literal["quant", "fusion"] = "quant"
    justification: str | None = Field(default=None, max_length=2000)
    # Renseignés pour une décision issue du Signal fusionné (D-048) : traçabilité dans le journal.
    signal_id: str | None = None
    mode_fusion: Literal["complet", "technique_seule"] | None = None
    conviction: Literal["forte", "moderee", "faible"] | None = None


class Evenement(BaseModel):
    """Une ligne du journal horodaté de la simulation (exigence D8)."""

    horodatage: datetime
    type: Literal["decision", "ordre_ignore", "entree", "sortie"]
    instrument_id: str
    details: dict


class PerformanceSimulation(BaseModel):
    """Synthèse de la simulation en direct."""

    capital_initial: float
    capital: float
    pnl_dollars: float
    nb_trades: int
    taux_reussite: float | None
    positions_ouvertes: list[dict]
    ordres_en_attente: list[dict]
    courbe_capital: list[float]


class SimulationEnDirect:
    """État du paper-trading en direct, reconstruit à partir de son journal."""

    def __init__(
        self,
        capital_initial: float,
        chemin_journal: str | Path | None = None,
        plafond_exposition_ratio: float = PLAFOND_EXPOSITION_RATIO_DEFAUT,
        observateur: Callable[[Evenement], object] | None = None,
    ):
        """`chemin_journal` : fichier JSON Lines ; None = journal en mémoire seulement (tests, démo).

        `observateur` : appelé pour chaque NOUVEL événement, après son écriture dans le fichier (copie en base
        PostgreSQL, D-042) ; jamais lors de la relecture du journal au démarrage.
        """
        if capital_initial <= 0:
            raise ValueError("Le capital initial doit être strictement positif.")
        self.capital_initial = float(capital_initial)
        self.capital = float(capital_initial)
        self.sommet = float(capital_initial)
        self.plafond_exposition_ratio = plafond_exposition_ratio
        self.chemin = Path(chemin_journal) if chemin_journal is not None else None
        self.evenements: list[Evenement] = []
        self.positions: dict[str, dict] = {}
        self.ordres: dict[str, dict] = {}
        self.pnl_points: list[float] = []
        self.courbe = [self.capital]
        self.observateur = None  # pas de copie pendant la relecture du journal existant
        if self.chemin is not None and self.chemin.exists():
            for ligne in self.chemin.read_text(encoding="utf-8").splitlines():
                if ligne.strip():
                    self._appliquer(Evenement.model_validate_json(ligne))
        self.observateur = observateur

    # --- Journal -------------------------------------------------------------------------------------------

    def _ajouter(self, type_: str, instrument_id: str, horodatage: datetime, details: dict) -> Evenement:
        evenement = Evenement(horodatage=horodatage, type=type_, instrument_id=instrument_id, details=details)
        if self.chemin is not None:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            with open(self.chemin, "a", encoding="utf-8") as fichier:
                fichier.write(evenement.model_dump_json() + "\n")
        self._appliquer(evenement)
        if self.observateur is not None:
            self.observateur(evenement)
        return evenement

    def _appliquer(self, e: Evenement) -> None:
        """Met l'état à jour à partir d'un événement (utilisé en direct ET à la relecture du journal)."""
        self.evenements.append(e)
        d = e.details
        if e.type == "decision" and d.get("ordre_accepte"):
            self.ordres[e.instrument_id] = {"atr": d["atr"], "decision_ts": d["bougie_decision"]}
        elif e.type == "ordre_ignore" and d.get("ordre_annule"):
            self.ordres.pop(e.instrument_id, None)
        elif e.type == "entree":
            self.ordres.pop(e.instrument_id, None)
            self.positions[e.instrument_id] = {
                k: d[k] for k in ("prix_entree", "stop_loss", "take_profit", "taille", "exposition_dollars")
            } | {"entree_ts": d["entree_ts"]}
        elif e.type == "sortie":
            self.positions.pop(e.instrument_id, None)
            self.capital += d["pnl_dollars"]
            self.sommet = max(self.sommet, self.capital)
            self.pnl_points.append(d["pnl_points"])
            self.courbe.append(self.capital)

    # --- Décisions -----------------------------------------------------------------------------------------

    def enregistrer_decision(
        self,
        decision: Decision,
        atr: float | None,
        bougie_decision: datetime,
        maintenant: datetime | None = None,
    ) -> Evenement:
        """Trace la décision ; une entrée recevable devient un ordre exécuté à la bougie d'après."""
        maintenant = maintenant or datetime.now(UTC)
        commun = {
            "decision": decision.decision,
            "source": decision.source,
            "justification": decision.justification,
            "bougie_decision": bougie_decision.isoformat(),
        }
        if decision.signal_id is not None:
            commun |= {
                "signal_id": decision.signal_id,
                "mode_fusion": decision.mode_fusion,
                "conviction": decision.conviction,
            }
        motif = None
        if decision.decision == "entrer":
            if decision.instrument_id in self.positions:
                motif = "position_deja_ouverte"
            elif decision.instrument_id in self.ordres:
                motif = "ordre_deja_en_attente"
            elif atr is None or atr <= 0:
                motif = "atr_indisponible"
            elif not entree_autorisee_par_perte_globale(
                self.capital,
                self.sommet,
                obtenir_config(decision.instrument_id).risque.perte_max_globale_pourcentage,
            ):
                motif = "coupe_circuit_perte_globale"
        if decision.decision == "attendre" or motif is not None:
            evenement = self._ajouter(
                "decision", decision.instrument_id, maintenant, {**commun, "ordre_accepte": False}
            )
            if motif is not None:
                self._ajouter("ordre_ignore", decision.instrument_id, maintenant, {"motif": motif})
            return evenement
        return self._ajouter(
            "decision",
            decision.instrument_id,
            maintenant,
            {**commun, "ordre_accepte": True, "atr": float(atr)},
        )

    # --- Exécution sur une nouvelle bougie -----------------------------------------------------------------

    def traiter_bougie(self, bougie: Bougie) -> list[Evenement]:
        """Exécute l'ordre en attente à l'Open, puis teste stop et take-profit sur cette bougie (D-020)."""
        produits: list[Evenement] = []
        iid = bougie.instrument_id
        ordre = self.ordres.get(iid)
        if ordre is not None and bougie.timestamp.isoformat() > ordre["decision_ts"]:
            produits.append(self._executer_ordre(bougie, ordre))
        position = self.positions.get(iid)
        if position is not None and bougie.timestamp.isoformat() >= position["entree_ts"]:
            prix = prix_de_sortie(
                bougie.open, bougie.high, bougie.low, position["stop_loss"], position["take_profit"]
            )
            if prix is not None:
                config = obtenir_config(iid)
                pnl_points = prix - position["prix_entree"] - config.spread_points
                pnl = (
                    pnl_points * config.multiplicateur_contrat * position["taille"]
                    - config.commission_par_contrat_dollars * position["taille"]
                )
                motif = (
                    ("stop_gap" if prix < position["stop_loss"] else "stop")
                    if prix <= position["stop_loss"]
                    else "take_profit"
                )
                produits.append(
                    self._ajouter(
                        "sortie",
                        iid,
                        bougie.timestamp,
                        {
                            "sortie_ts": bougie.timestamp.isoformat(),
                            "prix_sortie": round(prix, 4),
                            "motif_sortie": motif,
                            "pnl_points": round(pnl_points, 6),
                            "pnl_dollars": round(pnl, 2),
                            "capital_apres": round(self.capital + pnl, 2),
                        },
                    )
                )
        return produits

    def _executer_ordre(self, bougie: Bougie, ordre: dict) -> Evenement:
        iid = bougie.instrument_id
        risque = calculer_risque(bougie.open, ordre["atr"], iid, self.capital)
        if risque.taille_position_recommandee <= 0:
            return self._ajouter(
                "ordre_ignore", iid, bougie.timestamp, {"motif": "taille_nulle", "ordre_annule": True}
            )
        exposition = (
            bougie.open * obtenir_config(iid).multiplicateur_contrat * risque.taille_position_recommandee
        )
        engagee = sum(p["exposition_dollars"] for p in self.positions.values())
        if engagee + exposition > self.capital * self.plafond_exposition_ratio:
            return self._ajouter(
                "ordre_ignore",
                iid,
                bougie.timestamp,
                {"motif": "plafond_exposition_portefeuille", "ordre_annule": True},
            )
        return self._ajouter(
            "entree",
            iid,
            bougie.timestamp,
            {
                "entree_ts": bougie.timestamp.isoformat(),
                "prix_entree": bougie.open,
                "stop_loss": risque.stop_loss,
                "take_profit": risque.take_profit,
                "taille": risque.taille_position_recommandee,
                "exposition_dollars": round(exposition, 2),
            },
        )

    # --- Lecture ------------------------------------------------------------------------------------------

    def journal(self, instrument_id: str | None = None, limite: int | None = None) -> list[Evenement]:
        """Événements du journal, du plus ancien au plus récent ; `limite` garde les plus récents."""
        evenements = [e for e in self.evenements if instrument_id is None or e.instrument_id == instrument_id]
        return evenements[-limite:] if limite else evenements

    def performance(self) -> PerformanceSimulation:
        """Capital, résultat, taux de réussite (PnL en points > 0, comme D3), positions et ordres en cours."""
        n = len(self.pnl_points)
        return PerformanceSimulation(
            capital_initial=self.capital_initial,
            capital=round(self.capital, 2),
            pnl_dollars=round(self.capital - self.capital_initial, 2),
            nb_trades=n,
            taux_reussite=round(sum(p > 0 for p in self.pnl_points) / n, 3) if n else None,
            positions_ouvertes=[{"instrument_id": i, **p} for i, p in self.positions.items()],
            ordres_en_attente=[{"instrument_id": i, **o} for i, o in self.ordres.items()],
            courbe_capital=[round(c, 2) for c in self.courbe],
        )


def journal_json(evenements: list[Evenement]) -> list[dict]:
    """Forme JSON du journal (horodatages ISO 8601)."""
    return [json.loads(e.model_dump_json()) for e in evenements]
