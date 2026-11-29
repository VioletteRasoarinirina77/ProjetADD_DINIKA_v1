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


@pytest.fixture(autouse=True)
def journal_simulation_temporaire(monkeypatch, tmp_path):
    """D8 : aucun test n'écrit dans le vrai journal `logs/simulation_d8.jsonl`.

    Chaque test reçoit son propre journal vide, et la simulation du service est recréée à la demande.
    """
    monkeypatch.setenv("DINIKA_JOURNAL_SIMULATION", str(tmp_path / "simulation_d8.jsonl"))
    import main

    monkeypatch.setattr(main, "_simulation", None)


@pytest.fixture(autouse=True)
def stockage_desactive_par_defaut(monkeypatch):
    """D-042 : aucun test n'écrit dans une vraie base (les tests du stockage utilisent SQLite en mémoire)."""
    monkeypatch.delenv("DINIKA_DATABASE_URL", raising=False)
    import main

    monkeypatch.setattr(main, "_depot", None)
    monkeypatch.setattr(main, "_url_depot", None)
