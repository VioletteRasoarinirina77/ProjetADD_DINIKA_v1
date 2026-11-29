"""Coupe-circuit de perte maximale globale D4 (décision D-028, désactivé par défaut)."""

import pandas as pd
import pytest
from pydantic import ValidationError

from backtest.simulator import simuler_trades_detaille
from config.instruments import ParametresRisque, obtenir_config
from risk.perte_globale import entree_autorisee_par_perte_globale, perte_depuis_sommet_pourcentage


def test_la_perte_est_mesuree_depuis_le_plus_haut():
    assert perte_depuis_sommet_pourcentage(90_000.0, 100_000.0) == pytest.approx(10.0)
    assert perte_depuis_sommet_pourcentage(110_000.0, 100_000.0) == 0.0


def test_sommet_invalide_refuse():
    with pytest.raises(ValueError):
        perte_depuis_sommet_pourcentage(1.0, 0.0)


def test_limite_desactivee_autorise_toujours():
    assert entree_autorisee_par_perte_globale(1.0, 100_000.0, None)


def test_entree_bloquee_a_partir_de_la_limite_et_reprise_en_dessous():
    assert entree_autorisee_par_perte_globale(81_000.0, 100_000.0, 20.0)  # perte 19 %
    assert not entree_autorisee_par_perte_globale(80_000.0, 100_000.0, 20.0)  # perte 20 %
    assert entree_autorisee_par_perte_globale(85_000.0, 100_000.0, 20.0)  # remonté : reprise


def test_desactivee_par_defaut_et_fixee_a_10_pourcent_pour_es():
    # D-034 : la règle est un paramètre par instrument ; seul ES (pack réel) en reçoit une valeur.
    assert ParametresRisque().perte_max_globale_pourcentage is None
    assert obtenir_config("ES").risque.perte_max_globale_pourcentage == 10.0
    assert obtenir_config("GOLD").risque.perte_max_globale_pourcentage is None


@pytest.mark.parametrize("valeur", [0.0, -5.0, 100.0])
def test_valeur_de_limite_hors_bornes_refusee(valeur):
    with pytest.raises(ValidationError):
        ParametresRisque(perte_max_globale_pourcentage=valeur)


# D-040 : capital assez grand pour que la seconde entrée porte au moins 1 contrat après la première perte.
CAPITAL = 1_000_000.0


def _deux_signaux_gold() -> pd.DataFrame:
    """Trade 1 : entrée 110 (bougie 1), stop 100 touché en bougie 2 (perte ~1 % de 100 000 $).

    Signal 2 en bougie 3 : entrée possible à l'Open de la bougie 4, jamais dénouée ensuite.
    """
    return pd.DataFrame(
        {
            "open": [104.0, 110.0, 109.0, 105.0, 106.0, 107.0],
            "high": [106.0, 112.0, 110.0, 107.0, 108.0, 108.0],
            "low": [103.0, 108.0, 99.0, 104.0, 105.0, 106.0],
            "close": [105.0, 111.0, 101.0, 106.0, 107.0, 107.0],
            "sma_20": [102.0] * 6,
            "atr_14": [5.0] * 6,
            "signal_entree": [True, False, False, True, False, False],
        },
        index=pd.date_range("2026-01-01", periods=6, freq="D", tz="UTC"),
    )


def test_sans_limite_la_seconde_entree_est_prise():
    trades, position = simuler_trades_detaille(_deux_signaux_gold(), "GOLD", CAPITAL, lambda _i, _c: 2.0)
    assert len(trades) == 1 and trades[0]["pnl_dollars"] < 0
    assert position is not None  # seconde position ouverte, non dénouée


def test_avec_limite_atteinte_la_seconde_entree_est_bloquee(monkeypatch):
    monkeypatch.setattr(obtenir_config("GOLD").risque, "perte_max_globale_pourcentage", 0.5)
    trades, position = simuler_trades_detaille(_deux_signaux_gold(), "GOLD", CAPITAL, lambda _i, _c: 2.0)
    assert len(trades) == 1  # le premier trade (perte ~1,03 %) a bien eu lieu
    assert position is None  # la seconde entrée a été refusée par le coupe-circuit
