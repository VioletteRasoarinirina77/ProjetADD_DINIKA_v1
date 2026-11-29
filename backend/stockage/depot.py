"""Dépôt PostgreSQL de la piste Quant (D-042) : écriture des résultats et lecture de l'historique.

Activé par la variable `DINIKA_DATABASE_URL` (ex. `postgresql+psycopg://dinika:dinika@localhost:5432/dinika_quant`).
Sans elle, le stockage est désactivé et le service fonctionne exactement comme avant (journaux en fichiers).

Le stockage ne doit jamais faire échouer un calcul : une écriture impossible (base arrêtée, réseau) est tracée
dans le journal d'audit (`stockage_erreur`, nom de la classe d'erreur seulement) et le service continue.
"""

from __future__ import annotations

import os
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import create_engine, func, insert, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from audit.logger import journaliser_decision
from stockage.schema import (
    backtests,
    campagnes_simulation,
    evaluations_ml,
    evenements_simulation,
    metadata,
    signaux,
    trades,
)

VARIABLE_ENV_BASE = "DINIKA_DATABASE_URL"
LIMITE_LECTURE_MAX = 500
DELAI_CONNEXION_SECONDES = 2  # une base injoignable ne doit pas figer une réponse de l'API
TABLES = (backtests, trades, signaux, evenements_simulation, evaluations_ml, campagnes_simulation)


def creer_moteur(url: str) -> Engine:
    """Moteur SQLAlchemy ; une base SQLite en mémoire est partagée entre connexions (tests)."""
    if url.startswith("sqlite") and ":memory:" in url:
        return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    if url.startswith("postgresql"):
        delai = {"connect_timeout": DELAI_CONNEXION_SECONDES}
        return create_engine(url, pool_pre_ping=True, connect_args=delai)
    return create_engine(url, pool_pre_ping=True)


class DepotQuant:
    """Écritures et lectures de la piste Quant ; crée les tables manquantes à l'ouverture."""

    def __init__(self, url: str):
        """`url` : URL SQLAlchemy de la base (PostgreSQL en exploitation, SQLite dans les tests)."""
        self.moteur = creer_moteur(url)
        metadata.create_all(self.moteur)

    # --- Écritures ------------------------------------------------------------------------------------------

    def _executer(self, operation: str, instrument_id: str, requete, lignes) -> bool:
        if not lignes:
            return True
        try:
            with self.moteur.begin() as connexion:
                connexion.execute(requete, lignes)
            return True
        except Exception as erreur:  # le stockage n'interrompt jamais le service
            journaliser_decision(
                "stockage_erreur",
                instrument_id,
                {"operation": operation, "type_erreur": type(erreur).__name__},
            )
            return False

    def enregistrer_backtest(self, rapport, liste_trades: list[dict]) -> bool:
        """Un rapport `POST /backtest` et ses trades, dans une même transaction."""
        resultat, protocole, provenance = rapport.resultat, rapport.resultat.protocole, rapport.provenance
        ligne = {
            "id_backtest": rapport.id_backtest,
            "instrument_id": rapport.demande.instrument_id,
            "cree_le": rapport.cree_le,
            "taille_train": rapport.demande.taille_train,
            "taille_test": rapport.demande.taille_test,
            "nb_fenetres": protocole.nb_fenetres if protocole else None,
            "debut_test": protocole.debut_test if protocole else None,
            "fin_test": protocole.fin_test if protocole else None,
            "nb_bougies": rapport.nb_bougies,
            "capital_virtuel": rapport.demande.capital_virtuel,
            "nb_trades": resultat.nb_trades,
            "taux_reussite": resultat.taux_reussite,
            "sharpe": resultat.sharpe,
            "drawdown_max": resultat.drawdown_max,
            "dataset_version": provenance.get("dataset_version"),
            "sha256": provenance.get("sha256"),
            "origine_donnees": provenance.get("origine_donnees"),
        }
        lignes_trades = [
            {
                "id_backtest": rapport.id_backtest,
                "numero": numero,
                "entree_ts": t["entree_ts"].to_pydatetime() if hasattr(t["entree_ts"], "to_pydatetime")
                else t["entree_ts"],
                "sortie_ts": t["sortie_ts"].to_pydatetime() if hasattr(t["sortie_ts"], "to_pydatetime")
                else t["sortie_ts"],
                "prix_entree": float(t["prix_entree"]),
                "prix_sortie": float(t["prix_sortie"]),
                "taille": int(t["taille"]),
                "pnl_points": float(t["pnl_points"]),
                "pnl_dollars": float(t["pnl_dollars"]),
                "motif_sortie": t["motif_sortie"],
            }
            for numero, t in enumerate(liste_trades, start=1)
        ]
        try:
            with self.moteur.begin() as connexion:
                connexion.execute(insert(backtests), [ligne])
                if lignes_trades:
                    connexion.execute(insert(trades), lignes_trades)
            return True
        except Exception as erreur:
            journaliser_decision(
                "stockage_erreur",
                rapport.demande.instrument_id,
                {"operation": "enregistrer_backtest", "type_erreur": type(erreur).__name__},
            )
            return False

    def enregistrer_signal(self, signal, id_execution: str | None = None) -> bool:
        """Un Signal quantitatif publié."""
        ligne = {
            "instrument_id": signal.instrument_id,
            "horodatage_bougie": signal.timestamp,
            "publie_le": datetime.now(UTC),
            "version_contrat": signal.version_contrat,
            "signal_entree": signal.signal_entree,
            "taux_reussite_historique": signal.taux_reussite_historique,
            "niveau_risque": signal.niveau_risque.value if signal.niveau_risque is not None else None,
            "taille_position": signal.risque.taille_position_recommandee,
            "stop_loss": signal.risque.stop_loss,
            "take_profit": signal.risque.take_profit,
            "rsi_14": signal.indicateurs.rsi_14,
            "atr_14": signal.indicateurs.atr_14,
            "id_execution": id_execution,
        }
        return self._executer("enregistrer_signal", signal.instrument_id, insert(signaux), [ligne])

    def synchroniser_evenements(self, evenements: list) -> int:
        """Copie en base les événements du journal D8 qui n'y sont pas encore ; renvoie leur nombre.

        Le fichier JSON Lines reste la référence (D-037). Copie idempotente : un événement écrit pendant une
        panne de la base est rattrapé à l'écriture suivante, et aucun n'est copié deux fois.
        """
        try:
            with self.moteur.begin() as connexion:
                requete = select(
                    evenements_simulation.c.horodatage,
                    evenements_simulation.c.type,
                    evenements_simulation.c.instrument_id,
                )
                en_base = Counter((_instant_utc(h), t, i) for h, t, i in connexion.execute(requete))
                manquants = []
                for e in evenements:
                    cle = (_instant_utc(e.horodatage), e.type, e.instrument_id)
                    if en_base[cle] > 0:
                        en_base[cle] -= 1
                    else:
                        manquants.append(
                            {
                                "horodatage": e.horodatage,
                                "type": e.type,
                                "instrument_id": e.instrument_id,
                                "details": e.details,
                            }
                        )
                if manquants:
                    connexion.execute(insert(evenements_simulation), manquants)
            return len(manquants)
        except Exception as erreur:  # le stockage n'interrompt jamais le service
            journaliser_decision(
                "stockage_erreur",
                "D8",
                {"operation": "synchroniser_evenements", "type_erreur": type(erreur).__name__},
            )
            return 0

    def enregistrer_evaluation_ml(self, evaluation: dict) -> bool:
        """Une évaluation walk-forward du filtre d'apprentissage automatique (D-043)."""
        ligne = {"cree_le": datetime.now(UTC), **evaluation}
        return self._executer(
            "enregistrer_evaluation_ml", evaluation["instrument_id"], insert(evaluations_ml), [ligne]
        )

    def enregistrer_campagne(self, campagne: dict) -> bool:
        """Une campagne D8 sur la zone hors-échantillon et son journal de trades (D-047)."""
        ligne = {"cree_le": datetime.now(UTC), **campagne}
        return self._executer(
            "enregistrer_campagne", campagne["instrument_id"], insert(campagnes_simulation), [ligne]
        )

    # --- Lectures -------------------------------------------------------------------------------------------

    def verifier(self) -> bool:
        """Vrai si la base répond à une requête."""
        try:
            with self.moteur.connect() as connexion:
                connexion.execute(text("SELECT 1"))
            return True
        except Exception:  # sonde de disponibilité : une panne est un résultat, pas une erreur
            return False

    def resume(self) -> dict[str, int]:
        """Nombre de lignes de chaque table."""
        with self.moteur.connect() as connexion:
            return {
                table.name: connexion.execute(select(func.count()).select_from(table)).scalar_one()
                for table in TABLES
            }

    def _lire(self, requete, limite: int) -> list[dict]:
        with self.moteur.connect() as connexion:
            resultat = connexion.execute(requete.limit(min(limite, LIMITE_LECTURE_MAX)))
            return [dict(ligne._mapping) for ligne in resultat]

    def backtests(self, instrument_id: str | None = None, limite: int = 50) -> list[dict]:
        """Backtests enregistrés, du plus récent au plus ancien."""
        requete = select(backtests).order_by(backtests.c.cree_le.desc())
        if instrument_id is not None:
            requete = requete.where(backtests.c.instrument_id == instrument_id)
        return self._lire(requete, limite)

    def trades_du_backtest(self, id_backtest: str) -> list[dict]:
        """Trades d'un backtest, dans l'ordre chronologique."""
        requete = select(trades).where(trades.c.id_backtest == id_backtest).order_by(trades.c.numero)
        return self._lire(requete, LIMITE_LECTURE_MAX)

    def signaux(self, instrument_id: str, limite: int = 50) -> list[dict]:
        """Derniers signaux publiés pour un instrument."""
        requete = (
            select(signaux).where(signaux.c.instrument_id == instrument_id).order_by(signaux.c.id.desc())
        )
        return self._lire(requete, limite)

    def evenements_simulation(self, instrument_id: str | None = None, limite: int = 100) -> list[dict]:
        """Derniers événements du journal D8."""
        requete = select(evenements_simulation).order_by(evenements_simulation.c.id.desc())
        if instrument_id is not None:
            requete = requete.where(evenements_simulation.c.instrument_id == instrument_id)
        return self._lire(requete, limite)

    def evaluations_ml(self, instrument_id: str, limite: int = 20) -> list[dict]:
        """Dernières évaluations du filtre d'apprentissage automatique."""
        requete = (
            select(evaluations_ml)
            .where(evaluations_ml.c.instrument_id == instrument_id)
            .order_by(evaluations_ml.c.id.desc())
        )
        return self._lire(requete, limite)

    def campagnes(self, instrument_id: str, limite: int = 20) -> list[dict]:
        """Dernières campagnes D8 d'un instrument."""
        requete = (
            select(campagnes_simulation)
            .where(campagnes_simulation.c.instrument_id == instrument_id)
            .order_by(campagnes_simulation.c.id.desc())
        )
        return self._lire(requete, limite)


def _instant_utc(instant: datetime) -> datetime:
    """Instant comparable entre PostgreSQL (avec fuseau) et SQLite (sans fuseau), en UTC."""
    return instant.astimezone(UTC).replace(tzinfo=None) if instant.tzinfo else instant


def depot_depuis_environnement() -> DepotQuant | None:
    """Dépôt configuré par `DINIKA_DATABASE_URL`, ou None si le stockage est désactivé."""
    url = os.getenv(VARIABLE_ENV_BASE)
    return DepotQuant(url) if url else None
