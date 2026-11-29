"""Configuration commune de pytest (tests/, paper_trading/, audit/)."""

import pytest

from config.instruments import VARIABLE_ENV_SYNTHETIQUE


@pytest.fixture(autouse=True)
def autoriser_instruments_synthetiques(monkeypatch):
    """D-025 : l'API refuse par défaut les instruments synthétiques (GOLD).

    La suite de tests les utilise largement comme données de démonstration : l'autorisation est donc
    donnée EXPLICITEMENT ici. Les tests du comportement par défaut retirent la variable eux-mêmes
    (voir tests/test_source_unique.py).
    """
    monkeypatch.setenv(VARIABLE_ENV_SYNTHETIQUE, "1")
