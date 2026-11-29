"""Moniteur du flux temps réel de la Piste DATA (data/moniteur_flux.py, D-051).

Barres SYNTHÉTIQUES : les vraies barres du paquet Data sont sous licence et restent hors du dépôt.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from websockets.asyncio.server import serve

import main
from data import flux_bougies
from data.moniteur_flux import MoniteurFlux, adresse_du_flux, ecouter

T0 = datetime(2026, 10, 21, 13, 30, tzinfo=UTC)
MAINTENANT = datetime(2026, 11, 6, 12, 0, tzinfo=UTC)


def _barre(seconde: int, close: float = 7779.0, contrat: int = 10252, source: str = "databento_replay"):
    return {
        "instrument_id": "ES", "timeframe": "1s", "timestamp": (T0 + timedelta(seconds=seconde)).isoformat(),
        "contract_instrument_id": contrat, "open": close, "high": close + 0.5, "low": close - 0.5,
        "close": close, "volume": 100, "open_interest": None, "settlement_price": None,
        "source": source, "run_id": "test",
    }


def _message(genre: str, barres: list[dict]) -> str:
    return json.dumps({"type": genre, "instrument_id": "ES", "horizon": "1s", "bars": barres})


def test_instantane_puis_barres_alimentent_les_indicateurs_d2_et_les_compteurs():
    m = MoniteurFlux("ES")
    m.statut = "connecte"
    m.traiter_message(_message("snapshot", [_barre(i, 7779 + i * 0.25) for i in range(30)]), MAINTENANT)
    m.traiter_message(_message("bars", [_barre(30), _barre(31)]), MAINTENANT)
    etat = m.etat(MAINTENANT)
    assert etat["compteurs"]["instantane"] == 30
    assert etat["compteurs"]["direct"] == 2
    assert etat["indicateurs"]["sma_20"] is not None  # 20 barres suffisent pour la SMA 20
    assert etat["derniere_barre"]["timestamp"].startswith("2026-10-21T13:30:31")
    assert len(etat["points"]) == 32
    assert etat["statut"] == "connecte" and etat["signaux_suspendus"] is False


def test_rejeu_jamais_presente_comme_cotation_en_direct():
    m = MoniteurFlux("ES")
    m.traiter_message(_message("bars", [_barre(0)]), MAINTENANT)
    etat = m.etat(MAINTENANT)
    assert etat["source"] == "databento_replay"
    assert etat["donnees_en_direct"] is False
    assert "pas des cotations en direct" in etat["libelle_source"]


def test_doublon_de_reconnexion_ignore_sur_la_cle_timestamp_et_contrat():
    m = MoniteurFlux("ES")
    m.traiter_message(_message("snapshot", [_barre(0), _barre(1)]), MAINTENANT)
    m.traiter_message(_message("snapshot", [_barre(0), _barre(1), _barre(2)]), MAINTENANT)
    assert m.compteurs["doublons_ignores"] == 2
    assert m.compteurs["instantane"] == 3


def test_barres_desordonnees_triees_et_barre_en_retard_hors_indicateurs():
    m = MoniteurFlux("ES")
    m.traiter_message(_message("bars", [_barre(5), _barre(3), _barre(4)]), MAINTENANT)
    assert [p["timestamp"][17:19] for p in m.points] == ["03", "04", "05"]
    m.traiter_message(_message("bars", [_barre(1)]), MAINTENANT)  # rattrapage plus ancien que la dernière
    assert m.compteurs["en_retard_ignorees"] == 1
    assert len(m.points) == 3


def test_barre_hors_contrat_bougie_comptee_et_ecartee():
    mauvaise = {**_barre(0), "high": 7000.0}  # high inférieur au close : règle OHLC violée
    m = MoniteurFlux("ES")
    m.traiter_message(_message("bars", [mauvaise, _barre(1)]), MAINTENANT)
    assert m.compteurs["hors_contrat"] == 1
    assert m.compteurs["direct"] == 1


def test_revision_comptee_mais_non_appliquee():
    m = MoniteurFlux("ES")
    m.traiter_message(_message("bars", [_barre(0, 7779.0)]), MAINTENANT)
    revision = {"type": "revision", "revision_id": 3, "detected_at": MAINTENANT.isoformat(),
                "changed_fields": ["close"], "bar": _barre(0, 7780.0)}
    m.traiter_message(json.dumps(revision), MAINTENANT)
    assert m.compteurs["revisions"] == 1
    assert m.points[-1]["close"] == 7779.0
    assert "non appliquée" in m.journal[0]["detail"]


def test_alerte_silence_suspend_les_signaux_puis_le_flux_reprend():
    m = MoniteurFlux("ES")
    m.statut = "connecte"
    m.traiter_message(_message("bars", [_barre(0)]), MAINTENANT)
    alerte = {"type": "alert", "kind": "silence", "message": "aucune barre depuis 15 s",
              "bar_timestamp": _barre(0)["timestamp"], "detected_at": MAINTENANT.isoformat()}
    m.traiter_message(json.dumps(alerte), MAINTENANT)
    etat = m.etat(MAINTENANT)
    assert etat["statut"] == "silence" and etat["signaux_suspendus"] is True
    assert etat["derniere_alerte"]["type"] == "silence"
    m.traiter_message(_message("bars", [_barre(1)]), MAINTENANT)
    assert m.etat(MAINTENANT)["signaux_suspendus"] is False


def test_silence_detecte_localement_apres_15_secondes_sans_barre():
    m = MoniteurFlux("ES")
    m.statut = "connecte"
    m.traiter_message(_message("bars", [_barre(0)]), MAINTENANT)
    assert m.etat(MAINTENANT + timedelta(seconds=10))["statut"] == "connecte"
    assert m.etat(MAINTENANT + timedelta(seconds=16))["statut"] == "silence"


def test_battement_et_erreur_serveur_comptes():
    m = MoniteurFlux("ES")
    m.traiter_message(json.dumps({"type": "heartbeat", "server_time": "2026-11-06T12:00:00Z"}), MAINTENANT)
    m.traiter_message(json.dumps({"type": "error", "detail": "base indisponible"}), MAINTENANT)
    assert m.compteurs["battements"] == 1 and m.compteurs["erreurs_serveur"] == 1
    assert m.dernier_battement == "2026-11-06T12:00:00Z"


def test_la_cle_d_acces_n_apparait_jamais_dans_l_adresse_affichee():
    adresse, affichee = adresse_du_flux("ws://h:8001/", "ES", "1s", 300, "secret&x")
    assert adresse.endswith("&api_key=secret%26x")
    assert "secret" not in affichee and affichee == "ws://h:8001/stream/ES?horizon=1s&snapshot=300"


def test_horizon_inconnu_refuse():
    with pytest.raises(ValueError):
        MoniteurFlux("ES", "5s")


def test_ecoute_d_un_vrai_serveur_websocket_au_format_du_contrat():
    async def serveur_data(connexion):
        await connexion.send(_message("snapshot", [_barre(0), _barre(1)]))
        await connexion.send(json.dumps({"type": "heartbeat", "server_time": "2026-11-06T12:00:00Z"}))
        await connexion.send(_message("bars", [_barre(2)]))

    async def scenario():
        m = MoniteurFlux("ES")
        async with serve(serveur_data, "127.0.0.1", 0) as serveur:
            port = serveur.sockets[0].getsockname()[1]
            await ecouter(m, f"ws://127.0.0.1:{port}/stream/ES?horizon=1s&snapshot=2", reconnecter=False)
        return m

    m = asyncio.run(scenario())
    assert m.compteurs["instantane"] == 2 and m.compteurs["direct"] == 1 and m.compteurs["battements"] == 1
    assert m.statut == "deconnecte"  # le serveur de test ferme après l'envoi


def test_relais_reconnait_une_alerte_de_l_api_2_6_0():
    alerte = {"type": "alert", "kind": "silence", "message": "m", "bar_timestamp": "t", "detected_at": "d"}
    assert flux_bougies.alerte_du_message(json.dumps(alerte)) == {
        "type_alerte": "silence", "message": "m", "horodatage_barre": "t"}
    assert flux_bougies.alerte_du_message(json.dumps({"type": "bars", "bars": []})) is None


# --------------------------------------------------------------------- API
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "pack")
    monkeypatch.setattr(main, "_etats_indicateurs", {})
    monkeypatch.setattr(main, "_dernier_signal", {})
    monkeypatch.setattr(main, "_timeframes_etat", {})
    monkeypatch.setattr(main, "_moniteurs_flux", {})
    monkeypatch.setattr(main, "_taches_flux", {})
    return TestClient(main.app)


def test_une_barre_d_une_seconde_ne_modifie_jamais_l_etat_journalier(client):
    avant = client.get("/signal/ES").json()
    reponse = client.post("/bougie/ES", json={**_barre(0), "timestamp": "2026-10-21T13:30:00Z"})
    assert reponse.status_code == 422
    assert "1s" in reponse.json()["detail"] and "/flux" in reponse.json()["detail"]
    assert client.get("/signal/ES").json()["timestamp"] == avant["timestamp"]


def test_etat_du_flux_avant_demarrage_404(client):
    assert client.get("/flux/ES/etat").status_code == 404


def test_demarrer_puis_arreter_le_flux_sans_divulguer_la_cle(client, monkeypatch):
    monkeypatch.setenv("PISTE_DATA_WS_URL", "ws://127.0.0.1:9")  # port fermé : aucune connexion réelle
    monkeypatch.setenv("PISTE_DATA_API_KEY", "cle-secrete")
    with client:
        demarre = client.post("/flux/ES/demarrer?snapshot=50")
        assert demarre.status_code == 200
        assert demarre.json()["adresse"] == "ws://127.0.0.1:9/stream/ES?horizon=1s&snapshot=50"
        assert "cle-secrete" not in demarre.text
        assert client.get("/flux/ES/etat").status_code == 200
        arrete = client.post("/flux/ES/arreter").json()
        assert arrete["statut"] == "arrete" and arrete["signaux_suspendus"] is True
    assert client.post("/flux/ES/demarrer?horizon=5s").status_code == 422
