
import httpx
import pytest
import respx
from fastapi import HTTPException

import main

BASE_URL = "http://127.0.0.1:8000"


def _candles_depuis_csv():
    return [
        {
            "instrument_id": "ES",
            "source": "databento",
            "timeframe": "1D",
            "timestamp": "2026-09-01T00:00:00Z",
            "open": 6500.0,
            "high": 6510.0,
            "low": 6490.0,
            "close": 6505.0,
            "volume": 1000,
            "open_interest": None,
            "settlement_price": None,
        }
    ]



def _mock_health():
    respx.get(f"{BASE_URL}/health").mock(return_value=httpx.Response(200, json={"statut": "ok"}))


@respx.mock
def test_obtenir_bougies_via_api_lit_la_route_marche_apres_health(monkeypatch):
    """Depuis le 2026-10-23 (DA2) : health -> /marche/{id}/series?horizon=1d ; les anciennes routes
    /api/v1/instruments/... (fichier figé au 13/09/2026) ne sont plus appelées."""
    monkeypatch.setenv("PISTE_DATA_API_URL", BASE_URL)
    _mock_health()
    respx.get(f"{BASE_URL}/marche/ES/series").mock(
        return_value=httpx.Response(200, json=_candles_depuis_csv())
    )

    bougies = main.obtenir_bougies_via_api("ES")

    assert len(bougies) == 1
    assert bougies[0].instrument_id == "ES"
    assert bougies[0].timeframe == "1D"
    chemins = [call.request.url.path for call in respx.calls]
    assert chemins == ["/health", "/marche/ES/series"]
    assert respx.calls.last.request.url.params["horizon"] == "1d"


@respx.mock
def test_obtenir_bougies_via_api_refuse_des_donnees_incoherentes(monkeypatch):
    """Doublon d'horodatage : DataRepository lève ValueError, que main.py transforme en HTTP 502."""
    monkeypatch.setenv("PISTE_DATA_API_URL", BASE_URL)
    _mock_health()
    respx.get(f"{BASE_URL}/marche/ES/series").mock(
        return_value=httpx.Response(200, json=_candles_depuis_csv() * 2)
    )

    with pytest.raises(HTTPException) as exc_info:
        main.obtenir_bougies_via_api("ES")

    assert exc_info.value.status_code == 502
    assert "double" in exc_info.value.detail


@respx.mock
def test_un_trou_dans_la_serie_ne_bloque_pas_la_recuperation(monkeypatch):
    """Un jour manquant (week-end, jour férié, coupure) n'est pas une erreur : les bougies sont rendues."""
    monkeypatch.setenv("PISTE_DATA_API_URL", BASE_URL)
    _mock_health()
    avec_trou = _candles_depuis_csv() + [
        {**_candles_depuis_csv()[0], "timestamp": "2026-09-04T00:00:00Z"}  # 2 et 3 septembre absents
    ]
    respx.get(f"{BASE_URL}/marche/ES/series").mock(return_value=httpx.Response(200, json=avec_trou))

    bougies = main.obtenir_bougies_via_api("ES")

    assert [b.timestamp.day for b in bougies] == [1, 4]
