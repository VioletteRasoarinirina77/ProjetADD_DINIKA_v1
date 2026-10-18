"""Tests de la correction D-023 : la zone TEST du walk-forward est simulée d'un seul tenant.

Défaut corrigé (D-007 appliqué à chaque fenêtre) : chaque fenêtre TEST était simulée isolément ; une
position encore ouverte à sa dernière bougie disparaissait, et un signal sur cette dernière bougie était
perdu. Mesuré sur le PACK ES (250/60) : 42 positions ignorées pour 82 trades comptés, dont 39 gagnantes
au dernier Close de leur fenêtre.
"""

from pathlib import Path

import pandas as pd
import pytest

import backtest.walk_forward as walk_forward
from backtest.equity import courbe_equity
from backtest.metrics import calculer_metriques
from backtest.simulator import simuler_trades, simuler_trades_detaille
from config.instruments import obtenir_config
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import PackDataRepository
from strategy.rules import ajouter_signaux

PACK = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"
CAPITAL_ES = 2_000_000.0


def _scenario_gold(low_bougie_2: float, high_bougie_2: float = 112.0) -> pd.DataFrame:
    """Signal en 0, entrée à 110 en 1 ; ATR 5 -> stop 100 et take-profit 130 avec k = 2 (GOLD)."""
    return pd.DataFrame(
        {
            "open": [104.0, 110.0, 109.0, 108.0],
            "high": [106.0, 112.0, high_bougie_2, 109.0],
            "low": [103.0, 108.0, low_bougie_2, 107.0],
            "close": [105.0, 111.0, 108.0, 108.0],
            "sma_20": [102.0] * 4,
            "atr_14": [5.0] * 4,
            "signal_entree": [True, False, False, False],
        },
        index=pd.date_range("2026-01-01", periods=4, freq="D", tz="UTC"),
    )


def test_une_position_ouverte_garde_le_stop_calcule_a_son_entree():
    """Le multiplicateur change après l'entrée (nouvelle fenêtre) : le stop de la position ne bouge pas."""
    df = _scenario_gold(low_bougie_2=99.0)  # touche 100 (k = 2), pas 95 (k = 3)
    trades, position = simuler_trades_detaille(
        df, "GOLD", 1_000_000.0, lambda i, _capital: 2.0 if i == 0 else 3.0
    )
    assert position is None
    assert len(trades) == 1
    assert trades[0]["prix_sortie"] == pytest.approx(100.0)


def test_la_position_restee_ouverte_est_renvoyee_et_non_comptee():
    df = _scenario_gold(low_bougie_2=107.0)
    trades, position = simuler_trades_detaille(df, "GOLD", 1_000_000.0, lambda _i, _capital: 2.0)
    assert trades == []
    assert position["entree_ts"] == df.index[1]
    assert position["prix_entree"] == pytest.approx(110.0)
    assert position["stop_loss"] == pytest.approx(100.0)
    assert position["take_profit"] == pytest.approx(130.0)
    assert simuler_trades(df, "GOLD", 1_000_000.0, 2.0) == []  # D-007 : comportement inchangé


def test_le_multiplicateur_est_demande_a_chaque_bougie_avec_le_capital_realise():
    df = _scenario_gold(low_bougie_2=99.0)
    appels = []

    def multiplicateur(i, capital):
        appels.append((i, capital))
        return 2.0

    trades, _ = simuler_trades_detaille(df, "GOLD", 1_000_000.0, multiplicateur)
    assert [i for i, _ in appels] == list(range(len(df) - 1))
    assert appels[0][1] == pytest.approx(1_000_000.0)
    # La sortie a lieu en traitant la bougie 2 (itération 1) : le capital suivant inclut ce PnL.
    assert appels[2][1] == pytest.approx(1_000_000.0 + trades[0]["pnl_dollars"])


@pytest.fixture(scope="module")
def bougies_es():
    return PackDataRepository(PACK).candles_validees("ES")


def test_le_walk_forward_equivaut_a_une_simulation_continue_de_la_zone_test(bougies_es, monkeypatch):
    """Multiplicateur fixé (une seule valeur candidate) : le walk-forward ne coupe plus rien aux bords."""
    monkeypatch.setattr(obtenir_config("ES").risque, "candidats_multiplicateur_atr", [2.5])
    taille_train, taille_test = 250, 60

    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies_es), "ES"))
    nb_fenetres = len(walk_forward.decouper_walk_forward(df, taille_train, taille_test))
    zone_test = df.iloc[taille_train : taille_train + nb_fenetres * taille_test]
    trades = simuler_trades(zone_test, "ES", CAPITAL_ES, 2.5)
    attendu = calculer_metriques(trades, courbe_equity(zone_test, trades, CAPITAL_ES, 50.0))

    resultat = walk_forward.walk_forward_backtest(bougies_es, "ES", taille_train, taille_test, CAPITAL_ES)
    assert resultat.model_dump(exclude={"protocole"}) == attendu.model_dump(exclude={"protocole"})

    # Preuve que des positions franchissent bien la frontière entre deux fenêtres TEST.
    fenetre = {ts: position // taille_test for position, ts in enumerate(zone_test.index)}
    assert any(fenetre[t["entree_ts"]] != fenetre[t["sortie_ts"]] for t in trades)


def test_la_calibration_de_chaque_fenetre_ne_voit_que_son_train(bougies_es, monkeypatch):
    """Aucune fuite : une calibration par fenêtre, sur son TRAIN, strictement avant son TEST."""
    bougies = bougies_es[:1000]
    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), "ES"))
    fenetres = walk_forward.decouper_walk_forward(df, 250, 60)
    trains_recus = []
    reel = walk_forward.calibrer_multiplicateur_atr

    def espion(train, *args, **kwargs):
        trains_recus.append(train)
        return reel(train, *args, **kwargs)

    monkeypatch.setattr(walk_forward, "calibrer_multiplicateur_atr", espion)
    walk_forward.walk_forward_backtest(bougies, "ES", 250, 60, CAPITAL_ES)

    assert len(trains_recus) == len(fenetres)
    for train_recu, (train, test) in zip(trains_recus, fenetres, strict=True):
        assert train_recu.index.equals(train.index)
        assert train_recu.index.max() < test.index.min()
