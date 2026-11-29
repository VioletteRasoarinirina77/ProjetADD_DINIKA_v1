"""Commission de courtage par contrat (D-031, D-034) : 0 par défaut, 5 $ pour ES ; déduite du seul PnL en
dollars."""

import pandas as pd
import pytest
from pydantic import ValidationError

from backtest.simulator import simuler_trades
from config.instruments import InstrumentConfig, obtenir_config


def _trade_perdant_gold() -> pd.DataFrame:
    """Entrée 110 (bougie 1), stop 100 touché en bougie 2 (GOLD, k = 2, ATR 5)."""
    return pd.DataFrame(
        {
            "open": [104.0, 110.0, 109.0],
            "high": [106.0, 112.0, 110.0],
            "low": [103.0, 108.0, 99.0],
            "close": [105.0, 111.0, 101.0],
            "sma_20": [102.0] * 3,
            "atr_14": [5.0] * 3,
            "signal_entree": [True, False, False],
        },
        index=pd.date_range("2026-01-01", periods=3, freq="D", tz="UTC"),
    )


def test_commission_nulle_par_defaut_et_fixee_pour_es():
    # D-034 : 5 $ par contrat aller-retour pour ES (pack réel) ; 0 $ par défaut ailleurs.
    assert InstrumentConfig.model_fields["commission_par_contrat_dollars"].default == 0.0
    assert obtenir_config("ES").commission_par_contrat_dollars == 5.0
    assert obtenir_config("GOLD").commission_par_contrat_dollars == 0.0


def test_commission_deduite_du_pnl_dollars_par_contrat_sans_changer_les_points(monkeypatch):
    sans = simuler_trades(_trade_perdant_gold(), "GOLD", 1_000_000.0, 2.0)[0]
    monkeypatch.setattr(obtenir_config("GOLD"), "commission_par_contrat_dollars", 4.5)
    avec = simuler_trades(_trade_perdant_gold(), "GOLD", 1_000_000.0, 2.0)[0]

    assert avec["taille"] == sans["taille"] > 1
    assert avec["pnl_points"] == sans["pnl_points"]  # le taux de réussite n'en dépend pas
    assert avec["pnl_dollars"] == pytest.approx(sans["pnl_dollars"] - 4.5 * sans["taille"])


def test_commission_negative_refusee():
    with pytest.raises(ValidationError):
        InstrumentConfig(
            instrument_id="X", multiplicateur_contrat=1.0, sources=[], commission_par_contrat_dollars=-1.0
        )
