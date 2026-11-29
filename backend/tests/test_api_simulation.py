"""Routes D8 de l'offre technique §2.7 : /simulation/decision, /simulation/journal, /performance."""

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "pack")
    monkeypatch.setattr(main, "_etats_indicateurs", {})
    monkeypatch.setattr(main, "_dernier_signal", {})
    return TestClient(main.app)


def _bougie_suivante(o=7600.0):
    # Lendemain de la dernière bougie du pack (2026-09-13) : acceptée par le flux incrémental D2.
    return {
        "instrument_id": "ES",
        "source": "test",
        "timeframe": "1D",
        "timestamp": "2026-09-14T00:00:00Z",
        "open": o,
        "high": o + 5,
        "low": o - 5,
        "close": o + 2,
        "volume": 1000.0,
    }


def test_decision_puis_bougie_ouvre_une_position_simulee_tracee_dans_le_journal(client):
    reponse = client.post("/simulation/decision", json={"instrument_id": "ES", "decision": "entrer"})
    assert reponse.status_code == 200
    assert reponse.json()["details"]["ordre_accepte"] is True
    assert reponse.json()["details"]["bougie_decision"].startswith("2026-09-13")

    performance = client.get("/simulation/performance").json()
    assert performance["ordres_en_attente"][0]["instrument_id"] == "ES"

    assert client.post("/bougie/ES", json=_bougie_suivante()).status_code == 200
    journal = client.get("/simulation/journal", params={"instrument": "ES"}).json()
    assert [e["type"] for e in journal] == ["decision", "entree"]
    assert journal[-1]["details"]["prix_entree"] == 7600.0

    performance = client.get("/simulation/performance").json()
    assert performance["positions_ouvertes"][0]["taille"] >= 1
    assert performance["ordres_en_attente"] == []


def test_une_decision_attendre_ne_cree_aucun_ordre(client):
    client.post(
        "/simulation/decision",
        json={
            "instrument_id": "ES",
            "decision": "attendre",
            "source": "fusion",
            "justification": "sentiment négatif",
        },
    )
    assert client.get("/simulation/performance").json()["ordres_en_attente"] == []
    assert client.get("/simulation/journal", params={"limite": 1}).json()[0]["details"]["source"] == "fusion"


def test_instrument_inconnu_et_decision_invalide_sont_refusees(client):
    assert (
        client.post("/simulation/decision", json={"instrument_id": "XYZ", "decision": "entrer"}).status_code
        == 404
    )
    assert (
        client.post("/simulation/decision", json={"instrument_id": "ES", "decision": "vendre"}).status_code
        == 422
    )


def test_sans_decision_une_nouvelle_bougie_ne_produit_aucun_evenement(client):
    assert client.post("/bougie/ES", json=_bougie_suivante()).status_code == 200
    assert client.get("/simulation/journal").json() == []
    assert client.get("/simulation/performance").json()["nb_trades"] == 0
