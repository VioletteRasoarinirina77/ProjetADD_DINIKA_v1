"""Backtesting walk-forward (D3).

Objectif :
    Valider si les signaux produits par indicators/technical.py (D2)
    sont réellement rentables de façon reproductible, avec coûts de
    transaction et sans fuite d'information du futur.

Méthodologie :
    - Découpage walk-forward en fenêtres [train][test].
    - Calibration du multiplicateur ATR uniquement sur train.
    - Application du paramètre calibré une seule fois sur test.
    - Décision sur le Close de la bougie t.
    - Entrée à l'Open de la bougie t+1.
    - Une seule position ouverte à la fois.
    - Stop-loss et take-profit calculés à l'entrée.
    - Coût de transaction basé sur spread_points de la configuration.
    - Zone TEST simulée d'un seul tenant : une position ouverte continue d'une fenêtre à la
      suivante avec ses stop/take-profit d'entrée (D-023).

Métriques (décision D-009, figée) : Sharpe journalier annualisé par racine(252) et drawdown, tous deux
sur la courbe d'equity en dollars ; capital virtuel configurable, taille automatique (D-012).

Important :
    Des choix méthodologiques restent à valider par l'encadreur :
    - continuité des positions entre fenêtres TEST (D-023) ;
    - sémantique exacte du coût de transaction ;
    - grille de calibration du multiplicateur ATR.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from backtest.equity import courbe_equity
from backtest.metrics import calculer_metriques
from backtest.simulator import simuler_trades, simuler_trades_detaille
from config.instruments import (
    TAILLE_TEST_DEFAUT,
    TAILLE_TRAIN_DEFAUT,
    ParametresRisque,
    obtenir_config,
    resoudre_capital_virtuel,
)
from contracts.schemas import Bougie, ProtocoleValidation, ValidationBacktest
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from strategy.rules import COLONNE_SIGNAL_ENTREE, ajouter_signaux, generer_signaux_entree

# Noms réexportés : `simuler_trades`, `calculer_metriques` et `generer_signaux_entree`
# restent importables depuis ce module (utilisés par paper_trading/ et les tests).
__all__ = [
    "CANDIDATS_MULTIPLICATEUR_ATR",
    "calculer_metriques",
    "calibrer_multiplicateur_atr",
    "decouper_walk_forward",
    "generer_signaux_entree",
    "simuler_trades",
    "valider_parametres_backtest",
    "walk_forward_backtest",
]

# Grille PAR DÉFAUT, en lecture seule (compatibilité des imports). La calibration lit la grille de
# l'instrument : `config/instruments.py`, `ParametresRisque.candidats_multiplicateur_atr` (point A4).
CANDIDATS_MULTIPLICATEUR_ATR = tuple(ParametresRisque().candidats_multiplicateur_atr)

# Organisation : la règle de signal vit dans strategy/rules.py, la simulation des trades
# dans backtest/simulator.py, les métriques dans backtest/metrics.py ; ce module
# orchestre uniquement le découpage walk-forward et la calibration sur TRAIN.


def decouper_walk_forward(
    df: pd.DataFrame,
    taille_train: int,
    taille_test: int,
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """Découpe la série en fenêtres walk-forward.

    Structure :

        [ TRAIN ][ TEST ]
               ↓
              avance de taille_test

        [ TRAIN ][ TEST ]

    La fenêtre est glissante et non ancrée.
    """
    fenetres: list[
        tuple[pd.DataFrame, pd.DataFrame]
    ] = []

    debut = 0

    while (
        debut + taille_train + taille_test
        <= len(df)
    ):
        train = df.iloc[
            debut : debut + taille_train
        ]

        test = df.iloc[
            debut + taille_train :
            debut + taille_train + taille_test
        ]

        fenetres.append(
            (train, test)
        )

        debut += taille_test

    return fenetres


def calibrer_multiplicateur_atr(
    train: pd.DataFrame,
    instrument_id: str,
    capital_virtuel: float,
) -> float:
    """Calibre le multiplicateur ATR-stop uniquement sur TRAIN.

    Pour chaque valeur candidate :
        1. simulation sur train ;
        2. calcul des métriques ;
        3. sélection de la valeur donnant le meilleur Sharpe.

    Le multiplicateur sélectionné est ensuite appliqué au TEST
    correspondant sans nouvelle calibration.

    La configuration globale de l'instrument n'est jamais modifiée.
    """
    config = obtenir_config(instrument_id)
    meilleur_k = config.risque.multiplicateur_atr_stop

    meilleur_sharpe = -float("inf")
    multiplicateur = config.multiplicateur_contrat

    for k_candidat in config.risque.candidats_multiplicateur_atr:
        trades_candidat = simuler_trades(
            train,
            instrument_id,
            capital_virtuel,
            k_candidat,
        )

        metriques_candidat = calculer_metriques(
            trades_candidat,
            courbe_equity(train, trades_candidat, capital_virtuel, multiplicateur),
        )

        if (
            metriques_candidat.sharpe is not None
            and metriques_candidat.sharpe
            > meilleur_sharpe
        ):
            meilleur_sharpe = (
                metriques_candidat.sharpe
            )
            meilleur_k = k_candidat

    return meilleur_k


def valider_parametres_backtest(
    taille_train: int,
    taille_test: int,
    capital_virtuel: float,
) -> None:
    """Vérifie les paramètres obligatoires du backtest."""
    if taille_train <= 0:
        raise ValueError(
            "taille_train doit être strictement positif."
        )

    if taille_test <= 0:
        raise ValueError(
            "taille_test doit être strictement positif."
        )

    if capital_virtuel <= 0:
        raise ValueError(
            "capital_virtuel doit être strictement positif."
        )


def walk_forward_backtest(
    bougies: list[Bougie],
    instrument_id: str,
    taille_train: int = TAILLE_TRAIN_DEFAUT,
    taille_test: int = TAILLE_TEST_DEFAUT,
    capital_virtuel: float | None = None,
) -> ValidationBacktest:
    """Point d'entrée principal du backtest walk-forward D3 : métriques de la zone TEST.

    Voir `walk_forward_backtest_detaille` pour les étapes et les trades eux-mêmes.
    """
    metriques, _, _ = walk_forward_backtest_detaille(
        bougies, instrument_id, taille_train, taille_test, capital_virtuel
    )
    return metriques


def walk_forward_backtest_detaille(
    bougies: list[Bougie],
    instrument_id: str,
    taille_train: int = TAILLE_TRAIN_DEFAUT,
    taille_test: int = TAILLE_TEST_DEFAUT,
    capital_virtuel: float | None = None,
    filtre_signaux: Callable[[pd.DataFrame, int, int], pd.Series] | None = None,
) -> tuple[ValidationBacktest, list[dict], dict | None]:
    """Backtest walk-forward D3 : métriques, trades de la zone TEST et position restée ouverte (ou None).

    Les trades et la position servent à la traçabilité (journal d'audit) ; les métriques sont exactement
    celles de `walk_forward_backtest`.

    Étapes :

        1. validation des paramètres ;
        2. conversion des bougies en DataFrame ;
        3. calcul des indicateurs D2 puis du signal d'entrée (série continue) ;
        4. découpage en fenêtres TRAIN/TEST ;
        5. calibration du multiplicateur ATR sur TRAIN ;
        6. application du multiplicateur calibré sur TEST ;
        7. agrégation de tous les trades TEST ;
        8. calcul des métriques finales.

    Le résultat final provient uniquement des fenêtres TEST.

    `filtre_signaux` (D-043, facultatif) : reçoit le DataFrame (indicateurs + signal), la taille de TRAIN
    et celle de TEST, et renvoie la colonne de signal à utiliser. Il ne modifie que les signaux de la zone
    TEST, avec les seules informations connues avant chaque fenêtre (ml/filtre_signal.py). None = règle seule.
    """
    capital_virtuel = resoudre_capital_virtuel(instrument_id, capital_virtuel)
    valider_parametres_backtest(
        taille_train,
        taille_test,
        capital_virtuel,
    )

    # Indicateurs D2 PUIS signal d'entrée, tous deux calculés une seule fois sur la série continue :
    # les fenêtres train/test héritent des colonnes et ne recalculent rien à leurs bords.
    df = ajouter_signaux(
        ajouter_indicateurs(
            bougies_vers_dataframe(bougies),
            instrument_id,
        )
    )
    if filtre_signaux is not None:
        df[COLONNE_SIGNAL_ENTREE] = filtre_signaux(df, taille_train, taille_test)

    fenetres = decouper_walk_forward(
        df,
        taille_train,
        taille_test,
    )

    if not fenetres:
        raise ValueError(
            f"Pas assez de bougies ({len(df)}) "
            f"pour au moins une fenêtre walk-forward "
            f"(train={taille_train} + "
            f"test={taille_test} = "
            f"{taille_train + taille_test} minimum)."
        )

    # D-023 : les fenêtres TEST sont contiguës et forment UNE zone simulée d'un seul tenant. Une position
    # ouverte en fin de fenêtre continue sur la suivante avec ses stop et take-profit d'origine, et un
    # signal sur la dernière bougie d'une fenêtre est exécuté à l'Open de la suivante. Auparavant, chaque
    # fenêtre était simulée isolément et ces positions disparaissaient (D-007), surtout des gagnantes
    # encore en cours : le taux de réussite et le Sharpe étaient biaisés.
    debut_zone_test = taille_train
    zone_test = df.iloc[debut_zone_test : debut_zone_test + len(fenetres) * taille_test]

    multiplicateur_par_fenetre: list[float] = []

    def multiplicateur_pour_bougie(i: int, capital_realise: float) -> float:
        # Calibration UNIQUEMENT sur le TRAIN de la fenêtre qui commence en i, avec le capital réalisé
        # connu à ce moment ; le multiplicateur vaut ensuite pour les entrées décidées dans cette fenêtre.
        if i % taille_test == 0:
            train, _ = fenetres[i // taille_test]
            multiplicateur_par_fenetre.append(
                calibrer_multiplicateur_atr(train, instrument_id, capital_realise)
            )
        return multiplicateur_par_fenetre[-1]

    trades_test, position_ouverte_fin = simuler_trades_detaille(
        zone_test,
        instrument_id,
        capital_virtuel,
        multiplicateur_pour_bougie,
    )
    multiplicateur = obtenir_config(instrument_id).multiplicateur_contrat

    metriques = calculer_metriques(
        trades_test,
        courbe_equity(zone_test, trades_test, capital_virtuel, multiplicateur),
    )
    # Aucune métrique publiée sans son protocole (offre technique, engagement méthodologique).
    metriques.protocole = ProtocoleValidation(
        taille_train=taille_train,
        taille_test=taille_test,
        nb_fenetres=len(fenetres),
        debut_test=zone_test.index[0],
        fin_test=zone_test.index[-1],
    )
    return metriques, trades_test, position_ouverte_fin


if __name__ == "__main__":
    import json
    from pathlib import Path

    chemin = (
        Path(__file__).parent.parent
        / "fixtures"
        / "backtest/bougies_gold_150h.json"
    )

    with open(
        chemin,
        encoding="utf-8",
    ) as fichier:
        donnees = json.load(fichier)

    bougies = [
        Bougie(**donnee)
        for donnee in donnees
    ]

    resultat = walk_forward_backtest(
        bougies,
        "GOLD",
        taille_train=TAILLE_TRAIN_DEFAUT,
        taille_test=TAILLE_TEST_DEFAUT,
    )

    print(
        resultat.model_dump_json(
            indent=2
        )
    )
