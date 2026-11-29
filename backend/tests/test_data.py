import httpx
import pytest
import respx

from data.repository import DataRepository, vers_bougie


@respx.mock
def test_health_appelle_l_api_data():
    route = respx.get("http://data.test/health").mock(
        return_value=httpx.Response(
            200,
            json={"status": "ok"},
        )
    )

    repository = DataRepository("http://data.test")

    resultat = repository.health()

    assert route.called
    assert resultat["status"] == "ok"


@respx.mock
def test_candles_suit_la_sequence_health_quality_gaps_candles():
    health = respx.get("http://data.test/health").mock(
        return_value=httpx.Response(
            200,
            json={"status": "ok"},
        )
    )

    quality = respx.get(
        "http://data.test/api/v1/instruments/ES/quality"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"valid": True, "errors": []},
        )
    )

    gaps = respx.get(
        "http://data.test/api/v1/instruments/ES/gaps"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "has_gaps": True,
                "gap_count": 2,
            },
        )
    )

    candles = respx.get(
        "http://data.test/api/v1/instruments/ES/candles"
    ).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "instrument_id": "ES",
                    "source": "databento",
                    "timestamp": "2026-09-02T00:00:00Z",
                    "open": 6400.0,
                    "high": 6450.0,
                    "low": 6380.0,
                    "close": 6430.0,
                    "volume": 1000,
                }
            ],
        )
    )

    repository = DataRepository("http://data.test")

    resultat = repository.candles("ES")

    assert health.called
    assert quality.called
    assert gaps.called
    assert candles.called

    assert len(resultat) == 1
    assert resultat[0].instrument_id == "ES"
    assert resultat[0].timeframe == "1D"


@respx.mock
def test_candles_refuse_donnees_invalides():
    respx.get("http://data.test/health").mock(
        return_value=httpx.Response(
            200,
            json={"status": "ok"},
        )
    )

    respx.get(
        "http://data.test/api/v1/instruments/ES/quality"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "valid": False,
                "errors": ["volume negatif"],
            },
        )
    )

    repository = DataRepository("http://data.test")

    with pytest.raises(ValueError, match="Données DATA invalides"):
        repository.candles("ES")


@respx.mock
def test_candles_convertit_le_timeframe_quotidien():
    respx.get("http://data.test/health").mock(
        return_value=httpx.Response(
            200,
            json={"status": "ok"},
        )
    )

    respx.get(
        "http://data.test/api/v1/instruments/ES/quality"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"valid": True, "errors": []},
        )
    )

    respx.get(
        "http://data.test/api/v1/instruments/ES/gaps"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"has_gaps": False, "gap_count": 0},
        )
    )

    respx.get(
        "http://data.test/api/v1/instruments/ES/candles"
    ).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "instrument_id": "ES",
                    "source": "databento",
                    "timestamp": "2026-09-03T00:00:00Z",
                    "open": 6400.0,
                    "high": 6450.0,
                    "low": 6380.0,
                    "close": 6430.0,
                    "volume": 1000,
                }
            ],
        )
    )

    repository = DataRepository("http://data.test")

    resultat = repository.candles("ES")

    assert resultat[0].timeframe == "1D"


# --- Route recommandée par la Piste DATA : GET /marche/{id}/series?horizon= (DA2, 2026-10-23) -------


def _bougie_data(jour: int) -> dict:
    return {
        "source": "databento", "timestamp": f"2026-10-{jour:02d}T00:00:00Z",
        "open": 7000.0, "high": 7010.0, "low": 6990.0, "close": 7005.0, "volume": 1000.0,
        "chargement": "lot-42",
    }


@respx.mock
def test_series_lit_la_route_marche_trie_et_complete_le_contrat():
    respx.get("http://data.test/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))
    route = respx.get("http://data.test/marche/ES/series").mock(
        return_value=httpx.Response(200, json={"bars": [_bougie_data(20), _bougie_data(19)]})
    )

    bougies = DataRepository("http://data.test").series("ES")

    params = route.calls.last.request.url.params
    assert params["horizon"] == "1d"
    assert params["limit"] == "5000"  # sans limit, l'API 2.4.0 ne rend que 500 bougies
    assert params["start"] == "1970-01-01T00:00:00Z"  # sans start, seulement les plus récentes
    assert [b.timestamp.day for b in bougies] == [19, 20]
    assert all(b.instrument_id == "ES" and b.timeframe == "1D" for b in bougies)


@respx.mock
def test_candles_validees_utilise_desormais_la_route_marche():
    respx.get("http://data.test/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))
    respx.get("http://data.test/marche/ES/series").mock(
        return_value=httpx.Response(200, json={"bars": [_bougie_data(20)]})
    )
    ancienne = respx.get("http://data.test/api/v1/instruments/ES/candles")

    assert len(DataRepository("http://data.test").candles_validees("ES")) == 1
    assert not ancienne.called


@respx.mock
def test_series_refuse_doublons_autre_instrument_et_reponse_qui_n_est_pas_une_liste():
    respx.get("http://data.test/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))
    route = respx.get("http://data.test/marche/ES/series")
    depot = DataRepository("http://data.test")

    route.mock(return_value=httpx.Response(200, json=[_bougie_data(20), _bougie_data(20)]))
    with pytest.raises(ValueError, match="double"):
        depot.series("ES")

    route.mock(return_value=httpx.Response(200, json=[{**_bougie_data(20), "instrument_id": "NQ"}]))
    with pytest.raises(ValueError, match="NQ"):
        depot.series("ES")

    route.mock(return_value=httpx.Response(200, json={"bougies": []}))
    with pytest.raises(ValueError, match="bars"):
        depot.series("ES")


@respx.mock
def test_series_lit_tout_l_historique_page_par_page(monkeypatch):
    """Page pleine : la lecture reprend à la dernière bougie reçue (start inclusif, sans doublon)."""
    monkeypatch.setattr("data.repository.LIMITE_SERIES", 2)
    respx.get("http://data.test/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))
    route = respx.get("http://data.test/marche/ES/series").mock(
        side_effect=[
            httpx.Response(200, json={"bars": [_bougie_data(19), _bougie_data(20)]}),
            httpx.Response(200, json={"bars": [_bougie_data(20), _bougie_data(21)]}),
            httpx.Response(200, json={"bars": [_bougie_data(21)]}),
        ]
    )

    bougies = DataRepository("http://data.test").series("ES")

    assert [b.timestamp.day for b in bougies] == [19, 20, 21]
    debuts = [call.request.url.params["start"] for call in route.calls]
    assert debuts == ["1970-01-01T00:00:00Z", "2026-10-20T00:00:00+00:00", "2026-10-21T00:00:00+00:00"]


@respx.mock
def test_series_s_arrete_si_une_page_pleine_n_apporte_rien_de_nouveau(monkeypatch):
    monkeypatch.setattr("data.repository.LIMITE_SERIES", 1)
    respx.get("http://data.test/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))
    route = respx.get("http://data.test/marche/ES/series").mock(
        return_value=httpx.Response(200, json={"bars": [_bougie_data(20)]})
    )

    assert [b.timestamp.day for b in DataRepository("http://data.test").series("ES")] == [20]
    assert route.call_count == 2


def test_series_refuse_un_horizon_inconnu():
    with pytest.raises(ValueError, match="Horizon inconnu"):
        DataRepository("http://data.test").series("ES", horizon="1w")


def test_le_timeframe_de_l_api_2_4_0_est_ramene_a_la_convention_du_moteur():
    """L'API écrit « 1d » (l'horizon) ; le pack et le moteur écrivent « 1D »."""
    bougie = vers_bougie({**_bougie_data(20), "instrument_id": "ES", "timeframe": "1d"}, "ES", "1d")
    assert bougie.timeframe == "1D"
    with pytest.raises(ValueError, match="horizon"):
        vers_bougie({**_bougie_data(20), "timeframe": "1h"}, "ES", "1d")
