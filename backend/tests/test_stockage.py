"""Stockage PostgreSQL de la piste Quant (D-042), vérifié sur SQLite en mémoire (même code SQLAlchemy)."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

import main
from paper_trading.live import Decision, SimulationEnDirect
from stockage.depot import VARIABLE_ENV_BASE, DepotQuant, depot_depuis_environnement

URL_MEMOIRE = "sqlite+pysqlite:///:memory:"


@pytest.fixture
def client_avec_base(monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_MEMOIRE)
    monkeypatch.setattr(main, "_depot", None)
    monkeypatch.setattr(main, "_url_depot", None)
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    return TestClient(main.app)


def test_sans_base_configuree_le_stockage_est_desactive(monkeypatch):
    monkeypatch.delenv(VARIABLE_ENV_BASE, raising=False)
    assert depot_depuis_environnement() is None
    reponse = TestClient(main.app).get("/historique/backtests")
    assert reponse.status_code == 503
    assert VARIABLE_ENV_BASE in reponse.json()["detail"]


def test_un_backtest_et_ses_trades_sont_enregistres_puis_relus(client_avec_base):
    rapport = client_avec_base.post("/backtest", json={"instrument_id": "ES"}).json()

    historique = client_avec_base.get("/historique/backtests", params={"instrument_id": "ES"}).json()
    assert len(historique) == 1
    ligne = historique[0]
    assert ligne["id_backtest"] == rapport["id_backtest"]
    assert (ligne["taille_train"], ligne["taille_test"], ligne["nb_fenetres"]) == (250, 60, 70)
    assert ligne["nb_trades"] == rapport["resultat"]["nb_trades"] == 90
    assert ligne["sharpe"] == pytest.approx(rapport["resultat"]["sharpe"])
    assert ligne["sha256"] == rapport["provenance"]["sha256"]

    trades = client_avec_base.get(f"/historique/backtests/{rapport['id_backtest']}/trades").json()
    assert [t["numero"] for t in trades] == list(range(1, 91))
    assert sum(t["pnl_dollars"] for t in trades) > 0
    assert {t["motif_sortie"] for t in trades} <= {"stop", "stop_gap", "take_profit"}
    assert client_avec_base.get("/historique/backtests/inconnu/trades").status_code == 404


def test_chaque_signal_publie_est_enregistre_avec_son_identifiant_d_execution(client_avec_base):
    reponse = client_avec_base.get("/signal/ES")
    signaux = client_avec_base.get("/historique/signaux/ES").json()
    assert len(signaux) == 1
    assert signaux[0]["id_execution"] == reponse.headers["X-Id-Execution"]
    assert signaux[0]["version_contrat"] == "1.2.0"
    assert signaux[0]["taille_position"] == reponse.json()["risque"]["taille_position_recommandee"]


def test_les_evenements_du_paper_trading_sont_copies_en_base(client_avec_base):
    client_avec_base.post("/simulation/decision", json={"instrument_id": "ES", "decision": "attendre"})
    evenements = client_avec_base.get("/historique/simulation", params={"instrument_id": "ES"}).json()
    assert len(evenements) == 1
    assert evenements[0]["type"] == "decision"
    assert evenements[0]["details"]["decision"] == "attendre"


def test_la_relecture_du_journal_au_demarrage_ne_recopie_rien(tmp_path):
    copies = []
    journal = tmp_path / "simulation.jsonl"
    premiere = SimulationEnDirect(100_000.0, journal, observateur=copies.append)
    premiere.enregistrer_decision(
        Decision(instrument_id="ES", decision="attendre"), None, datetime(2026, 1, 2, tzinfo=UTC)
    )
    assert len(copies) == 1
    SimulationEnDirect(100_000.0, journal, observateur=copies.append)  # redémarrage : relecture seule
    assert len(copies) == 1


def test_une_base_en_panne_n_interrompt_pas_le_service(monkeypatch):
    evenements = []
    monkeypatch.setattr("stockage.depot.journaliser_decision", lambda t, i, d: evenements.append((t, d)))
    depot = DepotQuant(URL_MEMOIRE)

    def panne():
        raise ConnectionError("base arrêtée")

    monkeypatch.setattr(depot.moteur, "begin", panne)
    client = TestClient(main.app)
    signal = main.SignalQuantitatif.model_validate(client.get("/signal/ES").json())
    assert depot.enregistrer_signal(signal) is False
    attendu = {"operation": "enregistrer_signal", "type_erreur": "ConnectionError"}
    assert evenements == [("stockage_erreur", attendu)]

    reponse = client.post("/backtest", json={"instrument_id": "ES"})
    rapport = main.RapportBacktest.model_validate(reponse.json())
    assert depot.enregistrer_backtest(rapport, []) is False
    assert depot.enregistrer_evaluation_ml({"instrument_id": "ES", "modele": "x", "taille_train": 1,
                                            "taille_test": 1}) is False


def test_les_evaluations_ml_sont_relues_de_la_plus_recente_a_la_plus_ancienne():
    depot = DepotQuant(URL_MEMOIRE)
    for modele in ("regle_seule", "regression_logistique"):
        assert depot.enregistrer_evaluation_ml(
            {"instrument_id": "ES", "modele": modele, "taille_train": 250, "taille_test": 60, "sharpe": 0.5}
        )
    assert [e["modele"] for e in depot.evaluations_ml("ES")] == ["regression_logistique", "regle_seule"]
    assert depot.enregistrer_backtest is not None  # interface stable pour main.py


def test_l_interface_react_peut_appeler_l_api_et_lire_les_bougies():
    client = TestClient(main.app)
    reponse = client.get("/bougies/ES", params={"horizon": 3}, headers={"Origin": "http://localhost:5173"})
    assert reponse.status_code == 200
    assert reponse.headers["access-control-allow-origin"] == "http://localhost:5173"
    bougies = reponse.json()
    assert len(bougies) == 3 and bougies[0]["timestamp"] < bougies[-1]["timestamp"]
    refus = client.get("/bougies/ES", params={"horizon": 1}, headers={"Origin": "http://exemple.com"})
    assert "access-control-allow-origin" not in refus.headers
