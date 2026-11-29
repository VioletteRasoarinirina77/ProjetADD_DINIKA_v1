"""Stockage sur un vrai PostgreSQL (D-049). Ignoré sans DINIKA_TEST_POSTGRES_URL, actif en CI.

Chaque test travaille dans un schéma temporaire : aucune table de la base visée n'est touchée.
"""

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text

from paper_trading.live import Decision, SimulationEnDirect
from stockage.depot import TABLES, DepotQuant

URL = os.getenv("DINIKA_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="DINIKA_TEST_POSTGRES_URL non définie")


@pytest.fixture
def depot():
    schema = f"test_{uuid.uuid4().hex}"
    moteur = create_engine(URL)
    with moteur.begin() as connexion:
        connexion.execute(text(f'CREATE SCHEMA "{schema}"'))
    separateur = "&" if "?" in URL else "?"
    yield DepotQuant(f"{URL}{separateur}options=-csearch_path%3D{schema}")
    with moteur.begin() as connexion:
        connexion.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    moteur.dispose()


def test_les_tables_sont_creees_et_la_sonde_repond(depot):
    assert depot.verifier() is True
    assert depot.resume() == {table.name: 0 for table in TABLES}


def test_le_journal_d8_garde_son_fuseau_et_reste_idempotent(depot):
    simulation = SimulationEnDirect(100_000.0)
    instant = datetime(2026, 9, 13, 12, 30, tzinfo=UTC)
    simulation.enregistrer_decision(Decision(instrument_id="ES", decision="attendre"), 60.0, instant, instant)

    assert depot.synchroniser_evenements(simulation.evenements) == 1
    assert depot.synchroniser_evenements(simulation.evenements) == 0
    ligne = depot.evenements_simulation("ES")[0]
    assert ligne["horodatage"] == instant
    assert ligne["details"]["decision"] == "attendre"


def test_une_campagne_conserve_son_journal_json(depot):
    journal = [{"entree_ts": "2026-01-02T00:00:00Z", "pnl_dollars": 1250.5}]
    assert depot.enregistrer_campagne(
        {
            "instrument_id": "ES",
            "taille_hors_echantillon": 250,
            "debut_zone": datetime(2025, 9, 1, tzinfo=UTC),
            "capital_initial": 2_000_000.0,
            "capital_final": 2_001_250.5,
            "nb_trades": 1,
            "multiplicateur_atr": 2.5,
            "journal": journal,
            "dataset_version": "1.2",
            "sha256": "a" * 64,
        }
    )
    assert depot.campagnes("ES")[0]["journal"] == journal
    assert depot.resume()["campagnes_simulation"] == 1
