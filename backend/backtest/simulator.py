"""Simulation des trades D3.

Simule la stratégie de référence sur un DataFrame déjà enrichi des indicateurs D2.
Chaque trade porte son PnL en POINTS (`pnl_points`, indépendant de la taille : il mesure la
qualité du signal) ET en DOLLARS (`pnl_dollars` = points x multiplicateur x `taille`), la taille étant
dimensionnée automatiquement par D4 avec le capital COURANT (capital initial + PnL réalisés, décision
D-012). Les stops ne dépendent pas du capital : la séquence des trades est la même quel que soit le
capital, seule la taille change. La courbe d'equity et les métriques de risque en découlent
(`backtest/equity.py`, `backtest/metrics.py`, décision D-009).
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pandas as pd

from config.instruments import obtenir_config, resoudre_capital_virtuel
from risk.perte_globale import entree_autorisee_par_perte_globale
from risk.position_sizing import calculer_risque
from strategy.rules import COLONNE_SIGNAL_ENTREE, generer_signaux_entree

__all__ = ["generer_signaux_entree", "simuler_trades", "simuler_trades_detaille"]

# Multiplicateur ATR applicable à une entrée décidée à la clôture de la bougie i, connaissant le capital
# réalisé à cet instant. None = multiplicateur de la configuration de l'instrument.
MultiplicateurPourBougie = Callable[[int, float], float | None]


def simuler_trades(
    df: pd.DataFrame,
    instrument_id: str,
    capital_virtuel: float | None = None,
    multiplicateur_atr_stop_override: float | None = None,
) -> list[dict]:
    """Simule les trades sur un DataFrame déjà enrichi des indicateurs (multiplicateur ATR constant).

    Règles : voir `simuler_trades_detaille`. Une position encore ouverte à la fin du DataFrame n'est pas
    ajoutée à la liste des trades (D-007) ; le walk-forward D3 ne découpe plus sa zone TEST en tranches
    indépendantes (D-023) : cette règle ne s'y applique donc qu'à la toute fin des données.
    """
    trades, _ = simuler_trades_detaille(
        df,
        instrument_id,
        capital_virtuel,
        lambda _i, _capital: multiplicateur_atr_stop_override,
    )
    return trades


def simuler_trades_detaille(
    df: pd.DataFrame,
    instrument_id: str,
    capital_virtuel: float | None,
    multiplicateur_pour_bougie: MultiplicateurPourBougie,
) -> tuple[list[dict], dict | None]:
    """Simule les trades et renvoie aussi la position restée ouverte à la fin (ou None).

    `multiplicateur_pour_bougie(i, capital_realise)` est appelé une fois par bougie i, dans l'ordre
    chronologique, AVANT la décision d'entrée prise à la clôture de i. Il fixe le multiplicateur ATR du
    stop d'une entrée décidée en i ; une position déjà ouverte garde les stop et take-profit calculés à son
    entrée (D-023 : le walk-forward recalibre le multiplicateur à chaque fenêtre sans toucher aux
    positions en cours).

    Règles :
        - une seule position ouverte à la fois ;
        - aucune nouvelle entrée si la perte depuis le plus haut du capital réalisé atteint
          `perte_max_globale_pourcentage` (D-028 ; désactivé par défaut) ;
        - position longue uniquement ;
        - entrée à l'Open de la bougie suivant le signal ;
        - SL/TP calculés une seule fois à l'entrée ;
        - la bougie d'entrée est elle-même testée contre le SL/TP (sortie possible le jour même,
          `sortie_ts == entree_ts`) ;
        - coût de transaction appliqué à la sortie : `spread_points` (en points) et
          `commission_par_contrat_dollars` × taille (en dollars, D-031, 0 par défaut) ;
        - si SL et TP sont touchés sur la même bougie, le SL est retenu
          comme hypothèse conservatrice ;
        - gap baissier sous le stop : sortie à l'Open de la bougie (jamais au prix du stop non
          coté) ; take-profit toujours exécuté au prix du take-profit (pas de gain de gap) ;
        - le signal est lu dans la colonne ``signal_entree`` (série continue) lorsqu'elle existe.

    Remarque :
        Une position encore ouverte à la fin du DataFrame n'est pas ajoutée à la liste des trades
        (D-007) ; elle est renvoyée à part (entrée, stop, take-profit, taille) pour rester visible.
    """
    # Signal calculé sur la série CONTINUE et transporté par la colonne ``signal_entree`` (D3, voir
    # strategy/rules.ajouter_signaux). Repli : un DataFrame fourni sans cette colonne doit être une
    # série complète, jamais une tranche (sinon la première bougie porte un faux croisement).
    if COLONNE_SIGNAL_ENTREE in df.columns:
        serie_entrees = df[COLONNE_SIGNAL_ENTREE].astype(bool)
    else:
        serie_entrees = generer_signaux_entree(df)

    # Colonnes lues UNE fois sous forme de tableaux numpy : l'accès ligne par ligne (`df.iloc[i]`)
    # coûtait ~94 % du temps d'un backtest (22 000 extractions de ligne par synthèse D7). Les valeurs
    # et les trades produits sont strictement identiques (voir tests/backtest/test_simulateur_perf.py).
    entrees = serie_entrees.to_numpy(dtype=bool)
    ouvertures = df["open"].to_numpy(dtype=float)
    plus_hauts = df["high"].to_numpy(dtype=float)
    plus_bas = df["low"].to_numpy(dtype=float)
    atrs = df["atr_14"].to_numpy(dtype=float)
    horodatages = df.index

    config = obtenir_config(instrument_id)
    cout_transaction = config.spread_points
    commission_par_contrat = config.commission_par_contrat_dollars
    multiplicateur_contrat = config.multiplicateur_contrat

    trades: list[dict] = []
    # Capital + PnL déjà réalisés : sert au dimensionnement de CHAQUE nouvelle entrée (D-012).
    capital_courant = resoudre_capital_virtuel(instrument_id, capital_virtuel)
    # Plus haut du capital réalisé : référence du coupe-circuit de perte globale (D-028, désactivé
    # par défaut).
    sommet_capital = capital_courant
    perte_max_globale = config.risque.perte_max_globale_pourcentage
    taille_position = 0

    en_position = False
    stop_loss: float | None = None
    take_profit: float | None = None
    prix_entree: float | None = None
    entree_ts = None

    # On s'arrête à len(df) - 1 car l'entrée d'un signal situé
    # sur la dernière bougie nécessiterait une bougie t+1.
    for i in range(len(df) - 1):
        # Appelé à chaque bougie, même en position : le walk-forward y recalibre le multiplicateur au
        # début de chaque fenêtre TEST avec le capital réalisé connu à cet instant.
        multiplicateur_atr = multiplicateur_pour_bougie(i, capital_courant)

        # ---------------------------------------------------------
        # Entrée
        # ---------------------------------------------------------
        if (
            not en_position
            and entrees[i]
            and not math.isnan(atrs[i])
            and entree_autorisee_par_perte_globale(capital_courant, sommet_capital, perte_max_globale)
        ):
            prix_entree = float(ouvertures[i + 1])
            entree_ts = horodatages[i + 1]

            # Dimensionné sur le capital COURANT (capital initial + PnL déjà réalisés), pas sur le
            # capital de départ figé : c'était le bug -- `capital_virtuel` (le paramètre d'entrée,
            # jamais mis à jour) était utilisé à la place de `capital_courant`, qui compte
            # `+= pnl_dollars` à chaque trade mais n'était en fait jamais lu (voir D-012).
            risque = calculer_risque(
                prix_entree,
                float(atrs[i]),
                instrument_id,
                capital_courant,
                multiplicateur_atr_stop_override=multiplicateur_atr,
            )

            # D-040 : une taille nulle (capital insuffisant pour un contrat au risque autorisé) n'ouvre
            # AUCUNE position. Auparavant, une « position de 0 contrat » occupait le compte jusqu'à sa
            # sortie, bloquait les signaux suivants et comptait comme trade. Même règle que D-037.
            if risque.taille_position_recommandee > 0:
                stop_loss = risque.stop_loss
                take_profit = risque.take_profit
                taille_position = risque.taille_position_recommandee
                en_position = True

            # Pas de `continue` : la bougie d'entrée t+1 est évaluée immédiatement par le bloc
            # « Gestion de la position » ci-dessous (correction D-020). Une bougie quotidienne
            # peut très bien toucher le stop ou le take-profit le jour même de l'entrée ; l'ignorer
            # masquait ces pertes (biais favorable). Le stop et le take-profit étant calculés à
            # partir de l'Open d'entrée, cet Open ne peut pas être déjà au-delà du stop : le cas du
            # gap à l'ouverture ne se présente que sur les bougies suivantes.

        # ---------------------------------------------------------
        # Gestion de la position
        # ---------------------------------------------------------
        if en_position:
            # Les valeurs ne peuvent pas être None ici puisque
            # en_position=True implique qu'elles ont été calculées
            # lors de l'entrée.
            assert stop_loss is not None
            assert take_profit is not None
            assert prix_entree is not None
            assert entree_ts is not None

            touche_stop = plus_bas[i + 1] <= stop_loss
            touche_profit = plus_hauts[i + 1] >= take_profit

            if touche_stop or touche_profit:
                # Hypothèse conservatrice :
                # si SL et TP sont touchés sur la même bougie,
                # on retient le stop-loss.
                if touche_stop:
                    # Gap baissier : si la bougie OUVRE déjà sous le stop, l'ordre stop devient un
                    # ordre au marché et s'exécute à l'Open, pas au prix du stop (qui n'a jamais
                    # été coté). Sinon, exécution au prix du stop.
                    prix_sortie = min(
                        stop_loss,
                        float(ouvertures[i + 1]),
                    )
                    motif_sortie = "stop_gap" if prix_sortie < stop_loss else "stop"
                else:
                    # Take-profit toujours exécuté AU prix du take-profit, même si la bougie ouvre
                    # au-dessus : hypothèse prudente, on ne comptabilise pas de gain de gap.
                    prix_sortie = take_profit
                    motif_sortie = "take_profit"

                pnl_points = (
                    prix_sortie
                    - prix_entree
                    - cout_transaction
                )

                pnl_dollars = (
                    pnl_points * multiplicateur_contrat * taille_position
                    - commission_par_contrat * taille_position  # D-031, 0 par défaut
                )
                capital_courant += pnl_dollars
                sommet_capital = max(sommet_capital, capital_courant)
                trades.append(
                    {
                        "entree_ts": entree_ts,
                        "sortie_ts": horodatages[i + 1],
                        "prix_entree": prix_entree,
                        "prix_sortie": prix_sortie,
                        "pnl_points": pnl_points,
                        "taille": taille_position,
                        "pnl_dollars": pnl_dollars,
                        # Traçabilité seulement (aucun calcul ne le lit) : « stop », « stop_gap »
                        # (exécuté à l'Open, sous le stop) ou « take_profit ».
                        "motif_sortie": motif_sortie,
                    }
                )

                en_position = False
                stop_loss = None
                take_profit = None
                prix_entree = None
                entree_ts = None
                taille_position = 0

    position_ouverte = None
    if en_position:
        position_ouverte = {
            "entree_ts": entree_ts,
            "prix_entree": prix_entree,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "taille": taille_position,
        }
    return trades, position_ouverte
