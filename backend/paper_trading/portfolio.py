"""Exposition maximale au niveau portefeuille.

Chaque trade individuel respecte déjà son propre % de risque (D4,
calculer_risque()). Ce module ajoute une limite d'exposition globale
lorsque plusieurs instruments sont simulés simultanément.

Le plafond d'exposition est exprimé comme un ratio du capital courant.

Exemple :
    capital = 10 000 $
    ratio = 3.0
    plafond = 30 000 $

Avant d'ouvrir une nouvelle position :

    exposition_existante + exposition_nouvelle <= plafond

Si le plafond serait dépassé, la position est refusée et le rejet
est enregistré dans trades_rejetes.

Règles de sortie (alignées sur backtest/simulator.py, décisions D-017, D-020 et D-022) :

    - la bougie d'ENTRÉE est testée contre le stop et le take-profit ;
    - stop touché : sortie au prix du stop, ou à l'Open si la bougie ouvre
      déjà sous le stop (gap) ;
    - take-profit touché : sortie au prix du take-profit (aucun gain de gap) ;
    - stop et take-profit touchés sur la même bougie : le stop est prioritaire ;
    - une position fermée pendant une bougie ne peut pas être rouverte à l'Open de
      cette même bougie (elle était encore ouverte à cet Open).

IMPORTANT :
    La valeur PLAFOND_EXPOSITION_RATIO_DEFAUT est une valeur technique
    provisoire. Sa validation métier doit être faite par l'encadreur.
"""

from datetime import datetime

import pandas as pd
from pydantic import BaseModel

from backtest.walk_forward import generer_signaux_entree
from config.instruments import obtenir_config, resoudre_capital_portefeuille
from contracts.schemas import Bougie
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from risk.perte_globale import entree_autorisee_par_perte_globale
from risk.position_sizing import calculer_risque

# Valeur provisoire à soumettre à validation de l'encadreur.
PLAFOND_EXPOSITION_RATIO_DEFAUT = 3.0


class TradeRejete(BaseModel):
    """Une position refusée par le plafond d'exposition."""

    instrument_id: str
    timestamp: datetime
    exposition_deja_engagee: float
    exposition_demandee: float
    plafond: float


class PositionOuverte(BaseModel):
    """Position actuellement ouverte dans le portefeuille."""

    instrument_id: str
    entree_ts: datetime
    prix_entree: float
    stop_loss: float
    take_profit: float
    taille_position: float
    exposition_dollars: float


class TradeFerme(BaseModel):
    """Trade fermé avec son résultat."""

    instrument_id: str
    entree_ts: datetime
    sortie_ts: datetime
    prix_entree: float
    prix_sortie: float
    taille_position: float
    pnl_dollars: float
    capital_apres: float


class ResultatPortefeuille(BaseModel):
    """Résultat complet de la simulation portefeuille."""

    capital_initial: float
    capital_final: float
    plafond_exposition_ratio: float
    trades: list[TradeFerme]
    trades_rejetes: list[TradeRejete]
    courbe_capital: list[float]


def prix_de_sortie(
    ouverture: float,
    plus_haut: float,
    plus_bas: float,
    stop_loss: float,
    take_profit: float,
) -> float | None:
    """Prix de sortie d'une position sur une bougie, ou None si rien n'est touché.

    Mêmes règles que backtest/simulator.py (D-017, D-020) :

    - stop touché (plus_bas <= stop) : sortie au prix du stop, sauf gap baissier
      (la bougie ouvre sous le stop) : sortie à l'Open ;
    - sinon take-profit touché (plus_haut >= take-profit) : sortie AU prix du
      take-profit, même si la bougie ouvre au-dessus (aucun gain de gap) ;
    - stop et take-profit touchés ensemble : le stop est prioritaire, car l'ordre
      des deux événements à l'intérieur d'une bougie quotidienne est inconnu.
    """
    if plus_bas <= stop_loss:
        return min(stop_loss, ouverture)
    if plus_haut >= take_profit:
        return take_profit
    return None


def simuler_portefeuille(
    bougies_par_instrument: dict[str, list[Bougie]],
    capital_initial: float,
    plafond_exposition_ratio: float = PLAFOND_EXPOSITION_RATIO_DEFAUT,
) -> ResultatPortefeuille:
    """Simule plusieurs instruments en parallèle.

    Une nouvelle position est ouverte uniquement si :

        exposition_existante + exposition_nouvelle <= plafond

    Le plafond est calculé à partir du capital courant :

        plafond = capital * plafond_exposition_ratio

    `capital_initial` est OBLIGATOIRE : aucune valeur par défaut, afin qu'un appel
    oubliant le capital échoue (TypeError) au lieu de simuler en silence un capital
    inadapté (0 contrat sur ES avec 10 000 $). Pour un capital issu de la
    configuration, utiliser `config.instruments.resoudre_capital_portefeuille`.
    """
    # ------------------------------------------------------------------
    # 0. Validation des paramètres
    # ------------------------------------------------------------------

    if capital_initial <= 0:
        raise ValueError(
            "capital_initial doit être strictement positif."
        )

    if plafond_exposition_ratio <= 0:
        raise ValueError(
            "plafond_exposition_ratio doit être strictement positif."
        )

    # ------------------------------------------------------------------
    # Cas sans instrument
    # ------------------------------------------------------------------

    if not bougies_par_instrument:
        return ResultatPortefeuille(
            capital_initial=capital_initial,
            capital_final=capital_initial,
            plafond_exposition_ratio=plafond_exposition_ratio,
            trades=[],
            trades_rejetes=[],
            courbe_capital=[capital_initial],
        )

    # ------------------------------------------------------------------
    # 1. Préparation des données
    # ------------------------------------------------------------------

    for instrument_id, bougies in bougies_par_instrument.items():
        if not bougies:
            raise ValueError(
                f"Aucune bougie fournie pour l'instrument {instrument_id}."
            )

    dfs = {
        instrument_id: ajouter_indicateurs(
            bougies_vers_dataframe(bougies),
            instrument_id,
        )
        for instrument_id, bougies in bougies_par_instrument.items()
    }

    signaux = {
        instrument_id: generer_signaux_entree(df)
        for instrument_id, df in dfs.items()
    }

    configs = {
        instrument_id: obtenir_config(instrument_id)
        for instrument_id in bougies_par_instrument
    }

    tous_les_timestamps = sorted(
        set().union(
            *(set(df.index) for df in dfs.values())
        )
    )

    capital = capital_initial
    # Plus haut du capital réalisé : référence du coupe-circuit de perte globale (D-028), comme dans D3.
    sommet_capital = capital_initial
    courbe_capital = [capital]

    positions_ouvertes: dict[str, PositionOuverte] = {}
    trades: list[TradeFerme] = []
    trades_rejetes: list[TradeRejete] = []

    # ------------------------------------------------------------------
    # Fermeture d'une position (utilisée à l'étape A ET juste après une
    # entrée, pour tester la bougie d'entrée : D-020)
    # ------------------------------------------------------------------

    def fermer_si_touchee(instrument_id: str, ts: datetime) -> None:
        """Ferme la position de `instrument_id` si la bougie `ts` touche son SL ou son TP.

        Met à jour le capital, la courbe de capital et la liste des trades, puis retire
        la position du portefeuille : son exposition ne compte donc plus pour les
        instruments traités ensuite à la même date.
        """
        nonlocal capital, sommet_capital

        df = dfs[instrument_id]

        if ts not in df.index:
            return

        bougie = df.loc[ts]
        position = positions_ouvertes[instrument_id]

        prix_sortie = prix_de_sortie(
            float(bougie["open"]),
            float(bougie["high"]),
            float(bougie["low"]),
            position.stop_loss,
            position.take_profit,
        )

        if prix_sortie is None:
            return

        config = configs[instrument_id]

        multiplicateur = config.multiplicateur_contrat
        cout_transaction = config.spread_points

        pnl_points = (
            prix_sortie
            - position.prix_entree
            - cout_transaction
        )

        # Même formule que D3 (backtest/simulator.py) : commission par contrat aller-retour (D-031).
        pnl_dollars = (
            pnl_points
            * multiplicateur
            * position.taille_position
            - config.commission_par_contrat_dollars * position.taille_position
        )

        capital += pnl_dollars
        sommet_capital = max(sommet_capital, capital)

        courbe_capital.append(capital)

        trades.append(
            TradeFerme(
                instrument_id=instrument_id,
                entree_ts=position.entree_ts,
                sortie_ts=ts,
                prix_entree=position.prix_entree,
                prix_sortie=prix_sortie,
                taille_position=position.taille_position,
                pnl_dollars=round(pnl_dollars, 2),
                capital_apres=round(capital, 2),
            )
        )

        del positions_ouvertes[instrument_id]

    # ------------------------------------------------------------------
    # 2. Simulation chronologique
    # ------------------------------------------------------------------

    for ts in tous_les_timestamps:

        # ==============================================================
        # ÉTAPE A — sorties des positions ouvertes lors d'une date antérieure
        # ==============================================================

        # Instruments dont la position s'est fermée pendant la bougie `ts` : elle était
        # encore ouverte à l'Open de `ts`, donc aucune nouvelle entrée n'est possible à
        # cet Open (même règle que backtest/simulator.py : un signal reçu pendant une
        # position est ignoré). Le prochain signal exploitable est celui de la bougie `ts`.
        fermees_a_cette_date: set[str] = set()

        for instrument_id in list(positions_ouvertes.keys()):
            fermer_si_touchee(instrument_id, ts)
            if instrument_id not in positions_ouvertes:
                fermees_a_cette_date.add(instrument_id)

        # ==============================================================
        # ÉTAPE B — entrées
        # ==============================================================

        for instrument_id, df in dfs.items():

            # Une seule position simultanée par instrument.
            if instrument_id in positions_ouvertes:
                continue

            # Position fermée pendant cette même bougie : pas de nouvelle entrée à son Open.
            if instrument_id in fermees_a_cette_date:
                continue

            if ts not in df.index:
                continue

            position_index = df.index.get_loc(ts)

            if position_index == 0:
                continue

            # Le signal doit être généré sur la bougie précédente.
            ts_precedent = df.index[position_index - 1]

            if not bool(signaux[instrument_id].loc[ts_precedent]):
                continue

            atr_signal = df.loc[ts_precedent, "atr_14"]

            if pd.isna(atr_signal):
                continue

            # Coupe-circuit de perte globale (D-028) : même règle que D3, sur le capital du portefeuille.
            if not entree_autorisee_par_perte_globale(
                capital, sommet_capital, configs[instrument_id].risque.perte_max_globale_pourcentage
            ):
                continue

            prix_entree = float(df.loc[ts, "open"])

            risque = calculer_risque(
                prix_entree,
                float(atr_signal),
                instrument_id,
                capital,
            )

            taille = risque.taille_position_recommandee

            # Aucun contrat possible avec le risque disponible.
            if taille <= 0:
                continue

            config = configs[instrument_id]

            # ----------------------------------------------------------
            # Exposition de la nouvelle position
            # ----------------------------------------------------------

            exposition_nouvelle = (
                prix_entree
                * config.multiplicateur_contrat
                * taille
            )

            # ----------------------------------------------------------
            # Exposition déjà engagée
            # ----------------------------------------------------------

            exposition_deja_engagee = sum(
                position.exposition_dollars
                for position in positions_ouvertes.values()
            )

            # ----------------------------------------------------------
            # Plafond global
            # ----------------------------------------------------------

            plafond = capital * plafond_exposition_ratio

            exposition_totale = (
                exposition_deja_engagee
                + exposition_nouvelle
            )

            # ----------------------------------------------------------
            # REJET
            # ----------------------------------------------------------

            if exposition_totale > plafond:

                trades_rejetes.append(
                    TradeRejete(
                        instrument_id=instrument_id,
                        timestamp=ts,
                        exposition_deja_engagee=round(
                            exposition_deja_engagee,
                            2,
                        ),
                        exposition_demandee=round(
                            exposition_nouvelle,
                            2,
                        ),
                        plafond=round(
                            plafond,
                            2,
                        ),
                    )
                )

                continue

            # ----------------------------------------------------------
            # ACCEPTATION
            # ----------------------------------------------------------

            positions_ouvertes[instrument_id] = PositionOuverte(
                instrument_id=instrument_id,
                entree_ts=ts,
                prix_entree=prix_entree,
                stop_loss=risque.stop_loss,
                take_profit=risque.take_profit,
                taille_position=taille,
                exposition_dollars=round(
                    exposition_nouvelle,
                    2,
                ),
            )

            # ----------------------------------------------------------
            # Bougie d'ENTRÉE (D-020) : elle peut déjà toucher le stop ou le
            # take-profit. La position est alors fermée le jour même.
            # ----------------------------------------------------------

            fermer_si_touchee(instrument_id, ts)

    # ------------------------------------------------------------------
    # 3. Résultat
    # ------------------------------------------------------------------

    return ResultatPortefeuille(
        capital_initial=capital_initial,
        capital_final=round(capital, 2),
        plafond_exposition_ratio=plafond_exposition_ratio,
        trades=trades,
        trades_rejetes=trades_rejetes,
        courbe_capital=[
            round(valeur, 2)
            for valeur in courbe_capital
        ],
    )


if __name__ == "__main__":
    import json
    from pathlib import Path

    bougies_par_instrument = {}

    noms_fichiers = [
        ("GOLD", "backtest/bougies_gold_300h.json"),
        ("ES", "backtest/bougies_es_300h.json"),
    ]

    for instrument_id, nom_fichier in noms_fichiers:

        chemin = (
            Path(__file__).parent.parent
            / "fixtures"
            / nom_fichier
        )

        with open(chemin, encoding="utf-8") as fichier:
            donnees = json.load(fichier)

        bougies_par_instrument[instrument_id] = [
            Bougie(**donnee)
            for donnee in donnees
        ]

    resultat = simuler_portefeuille(
        bougies_par_instrument,
        capital_initial=resoudre_capital_portefeuille(list(bougies_par_instrument)),
        plafond_exposition_ratio=3.0,
    )

    print(f"Trades exécutés : {len(resultat.trades)}")
    print(
        "Trades rejetés (plafond dépassé) : "
        f"{len(resultat.trades_rejetes)}"
    )
    print(f"Capital final : {resultat.capital_final}")
