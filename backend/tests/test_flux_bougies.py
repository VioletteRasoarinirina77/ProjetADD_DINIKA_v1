"""Relais du flux WebSocket de la Piste DATA vers D2 (`data/flux_bougies.py`, DA7)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from websockets.asyncio.server import serve

from contracts.schemas import Bougie
from data import flux_bougies as flux

MAINTENANT = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def _bougie(jour: int, close: float = 7000.0, instrument: str = "ES") -> dict:
    return {
        "instrument_id": instrument, "source": "databento", "timestamp": f"2026-10-{jour:02d}T00:00:00Z",
        "open": close, "high": close + 10, "low": close - 10, "close": close, "volume": 1000.0,
        "chargement": "lot-42",  # champ propre à la Piste DATA : ignoré par le contrat Bougie
    }


def test_un_message_de_controle_ne_contient_aucune_bougie():
    assert flux.decoder_message(json.dumps({"type": "controle", "horodatage": "2026-10-23T12:00:00Z"})) == []


def test_un_message_peut_porter_une_bougie_ou_une_liste_de_bougies():
    assert len(flux.decoder_message(json.dumps(_bougie(20)))) == 1
    assert len(flux.decoder_message(json.dumps([_bougie(20), _bougie(21), {"type": "controle"}]))) == 2


def test_les_messages_snapshot_et_bars_de_l_api_2_4_0_portent_des_bougies():
    snapshot = {"type": "snapshot", "instrument_id": "ES", "horizon": "1d",
                "bars": [_bougie(19), _bougie(20)]}
    assert [b["timestamp"][8:10] for b in flux.decoder_message(json.dumps(snapshot))] == ["19", "20"]
    assert len(flux.decoder_message(json.dumps({"type": "bars", "bars": [_bougie(21)]}))) == 1
    battement = {"type": "heartbeat", "server_time": "2026-10-26T12:00:00Z"}
    assert flux.decoder_message(json.dumps(battement)) == []
    assert flux.decoder_message(json.dumps({"type": "error", "detail": "base indisponible"})) == []


def test_une_revision_n_est_pas_transmise_mais_journalisee():
    revision = {"type": "revision", "revision_id": 7, "detected_at": "2026-10-26T12:00:00Z",
                "changed_fields": ["close"], "bar": _bougie(20, close=7001.0)}
    texte = json.dumps(revision)
    assert flux.decoder_message(texte) == []  # l'état incrémental n'avance que dans le temps (D-026)
    assert flux.revision_du_message(texte) == {
        "revision_id": 7, "horodatage": "2026-10-20T00:00:00Z", "champs_modifies": ["close"],
        "action": "non_appliquee_rechauffe_necessaire",
    }
    assert flux.revision_du_message(json.dumps({"type": "bars", "bars": []})) is None


def test_une_bougie_du_jour_en_cours_n_est_pas_cloturee():
    du_jour = Bougie.model_validate({**_bougie(23), "timeframe": "1D"})
    d_hier = Bougie.model_validate({**_bougie(22), "timeframe": "1D"})
    assert not flux.bougie_cloturee(du_jour, MAINTENANT)
    assert flux.bougie_cloturee(d_hier, MAINTENANT)


def test_le_filtre_trie_refuse_doublons_retards_autre_instrument_et_bougie_en_cours():
    filtre = flux.FiltreFlux("ES", dernier_horodatage=datetime(2026, 10, 20, tzinfo=UTC))
    message = json.dumps([_bougie(22), _bougie(19), _bougie(21), _bougie(20), _bougie(23)])
    acceptees, refus = flux.traiter_message(message, filtre, "1d", MAINTENANT)

    assert [b.timestamp.day for b in acceptees] == [21, 22]  # triées, strictement après le 20
    assert all(b.timeframe == "1D" for b in acceptees)
    motifs = sorted(m for _, m in refus)
    assert motifs == ["deja_recue_ou_plus_ancienne", "deja_recue_ou_plus_ancienne", "non_cloturee"]
    # Rejouée après une reconnexion, la même bougie n'est jamais transmise deux fois.
    assert flux.traiter_message(json.dumps(_bougie(22)), filtre, "1d", MAINTENANT)[0] == []


def test_une_bougie_d_un_autre_instrument_est_refusee_par_le_filtre():
    filtre = flux.FiltreFlux("ES")
    autre = Bougie.model_validate({**_bougie(20, instrument="NQ"), "timeframe": "1D"})
    assert filtre.motif_de_refus(autre, MAINTENANT) == "autre_instrument"


def test_le_relais_transmet_les_bougies_acceptees_depuis_un_vrai_serveur_websocket():
    chemins, envoyees = [], []

    async def serveur_data(connexion):
        chemins.append(connexion.request.path)
        await connexion.send(json.dumps([_bougie(21), _bougie(20)]))  # dernières bougies à l'ouverture
        await connexion.send(json.dumps({"type": "controle"}))
        await connexion.send(json.dumps(_bougie(22)))
        await connexion.send(json.dumps(_bougie(22)))  # doublon
        await connexion.send(json.dumps(_bougie(23)))  # journée non terminée

    async def envoyer(bougie):
        envoyees.append(bougie.timestamp.day)
        return 200

    async def scenario():
        async with serve(serveur_data, "127.0.0.1", 0) as serveur:
            port = serveur.sockets[0].getsockname()[1]
            return await flux.relayer(
                f"ws://127.0.0.1:{port}", "ES", envoyer,
                dernier_horodatage=datetime(2026, 10, 20, tzinfo=UTC),
                maintenant=lambda: MAINTENANT, reconnecter=False,
            )

    filtre = asyncio.run(scenario())
    assert chemins == ["/stream/ES?horizon=1d"]
    assert envoyees == [21, 22]
    assert filtre.dernier_horodatage == datetime(2026, 10, 22, tzinfo=UTC)


def test_le_relais_comprend_le_flux_de_l_api_2_4_0(monkeypatch):
    """Scénario au format réel de la Piste DATA (README_API.md, 2026-10-26)."""
    evenements, envoyees = [], []
    monkeypatch.setattr(flux, "journaliser_decision", lambda t, i, d: evenements.append(t))

    async def serveur_data(connexion):
        # Format réel : chaque barre porte le timeframe sous la forme de l'horizon, « 1d ».
        await connexion.send(json.dumps({"type": "snapshot", "instrument_id": "ES", "horizon": "1d",
                                         "bars": [{**_bougie(20), "timeframe": "1d"},
                                                  {**_bougie(21), "timeframe": "1d"}]}))
        await connexion.send(json.dumps({"type": "heartbeat", "server_time": "2026-10-23T12:00:05Z"}))
        # La bougie du 19 est rattrapée après une coupure : déjà connue, elle est refusée.
        await connexion.send(json.dumps({"type": "bars", "bars": [_bougie(19), _bougie(22)]}))
        await connexion.send(json.dumps({"type": "revision", "revision_id": 1,
                                         "detected_at": "2026-10-23T12:00:06Z", "changed_fields": ["close"],
                                         "bar": _bougie(21, close=7002.0)}))

    async def envoyer(bougie):
        envoyees.append(bougie.timestamp.day)
        return 200

    async def scenario():
        async with serve(serveur_data, "127.0.0.1", 0) as serveur:
            port = serveur.sockets[0].getsockname()[1]
            await flux.relayer(f"ws://127.0.0.1:{port}", "ES", envoyer,
                               dernier_horodatage=datetime(2026, 10, 19, tzinfo=UTC),
                               maintenant=lambda: MAINTENANT, reconnecter=False)

    asyncio.run(scenario())
    assert envoyees == [20, 21, 22]
    assert "bougie_flux_revision" in evenements
    assert evenements.count("bougie_flux_ignoree") == 1  # la bougie du 19, déjà connue


def test_une_coupure_est_tracee_sans_planter(monkeypatch):
    evenements = []
    monkeypatch.setattr(flux, "journaliser_decision", lambda t, i, d: evenements.append((t, d)))

    async def envoyer(bougie):  # jamais appelé : aucune connexion
        return 200

    asyncio.run(flux.relayer("ws://127.0.0.1:9", "ES", envoyer, reconnecter=False))
    assert evenements and evenements[0][0] == "flux_bougies_coupure"
    assert "type_erreur" in evenements[0][1]


def test_un_horizon_inconnu_est_refuse():
    async def envoyer(bougie):
        return 200

    with pytest.raises(ValueError):
        asyncio.run(flux.relayer("ws://127.0.0.1:9", "ES", envoyer, horizon="1w", reconnecter=False))


@respx.mock
def test_l_envoyeur_poste_la_bougie_au_service_quant_au_format_du_contrat():
    route = respx.post("http://quant.test/bougie/ES").mock(return_value=httpx.Response(200, json={}))
    bougie = Bougie.model_validate({**_bougie(21), "timeframe": "1D"})

    statut = asyncio.run(flux.envoyeur_http("http://quant.test/")(bougie))

    assert statut == 200
    corps = json.loads(route.calls.last.request.content)
    assert corps["timestamp"].startswith("2026-10-21") and "chargement" not in corps


@respx.mock
def test_la_derniere_bougie_connue_vient_du_signal_du_service_quant():
    respx.get("http://quant.test/signal/ES").mock(
        return_value=httpx.Response(200, json={"timestamp": "2026-09-13T00:00:00Z"})
    )
    assert flux.dernier_horodatage_quant("http://quant.test", "ES") == datetime(2026, 9, 13, tzinfo=UTC)


def test_chaque_timeframe_du_contrat_a_une_duree():
    assert set(flux.TIMEFRAME_PAR_HORIZON.values()) <= set(flux.DUREE_PAR_TIMEFRAME)
    assert flux.DUREE_PAR_TIMEFRAME["1D"] == timedelta(days=1)


def test_apres_une_coupure_le_relais_se_reconnecte_avec_un_delai_qui_double(monkeypatch):
    delais = []

    class ArretDuTest(Exception):
        pass

    async def sommeil_enregistre(secondes):
        delais.append(secondes)
        if len(delais) == 7:
            raise ArretDuTest

    monkeypatch.setattr(flux.asyncio, "sleep", sommeil_enregistre)
    monkeypatch.setattr(flux, "journaliser_decision", lambda *a: None)

    async def envoyer(bougie):  # aucune connexion n'aboutit
        return 200

    with pytest.raises(ArretDuTest):
        asyncio.run(flux.relayer("ws://127.0.0.1:9", "ES", envoyer))
    assert delais == [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0]  # plafonné à 30 s


def test_main_relie_les_adresses_des_variables_d_environnement(monkeypatch):
    appels = {}
    monkeypatch.setenv("PISTE_DATA_WS_URL", "ws://data.test:8001")
    monkeypatch.setenv("QUANT_API_URL", "http://quant.test:8002")
    monkeypatch.setattr(
        flux, "dernier_horodatage_quant", lambda url, iid: appels.setdefault("signal", (url, iid))
    )

    def executer(coroutine):
        appels["relais"] = coroutine.cr_frame.f_locals
        coroutine.close()

    monkeypatch.setattr(flux.asyncio, "run", executer)
    flux.main(["--instrument", "ES", "--horizon", "1d"])

    assert appels["signal"] == ("http://quant.test:8002", "ES")
    assert appels["relais"]["url_flux"] == "ws://data.test:8001"
    assert appels["relais"]["instrument_id"] == "ES"
    assert appels["relais"]["horizon"] == "1d"
