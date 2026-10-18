"""Intégrité du flux incrémental D2 (point d'audit A5).

Défaut corrigé : `mettre_a_jour` acceptait une bougie déjà vue, plus ancienne ou d'un autre instrument.
Les moyennes (SMA, EMA, RSI, ATR, MACD) étaient alors recalculées sur un historique faux, sans erreur.
"""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from contracts.schemas import Bougie
from indicators.incremental import EtatIndicateurs, mettre_a_jour

FIXTURES_DIR = Path(__file__).parents[2] / "fixtures"


def _bougies_gold() -> list[Bougie]:
    with open(FIXTURES_DIR / "indicators" / "bougies_gold_30h.json", encoding="utf-8") as fichier:
        bougies = [Bougie(**donnee) for donnee in json.load(fichier)]
    return sorted(bougies, key=lambda bougie: bougie.timestamp)


def _etat_apres(bougies: list[Bougie]) -> EtatIndicateurs:
    etat = EtatIndicateurs()
    for bougie in bougies:
        etat, _ = mettre_a_jour(etat, bougie)
    return etat


def test_l_etat_memorise_l_instrument_et_la_derniere_bougie():
    bougies = _bougies_gold()
    etat = _etat_apres(bougies)
    assert etat.instrument_id == "GOLD"
    assert etat.dernier_timestamp == bougies[-1].timestamp


def test_une_bougie_deja_vue_est_refusee_sans_modifier_l_etat():
    bougies = _bougies_gold()
    etat = _etat_apres(bougies)
    copie = etat.model_copy(deep=True)

    with pytest.raises(ValueError, match="pas postérieure"):
        mettre_a_jour(etat, bougies[-1])
    assert etat == copie


def test_une_bougie_plus_ancienne_est_refusee():
    bougies = _bougies_gold()
    etat = _etat_apres(bougies)
    with pytest.raises(ValueError, match="pas postérieure"):
        mettre_a_jour(etat, bougies[5])


def test_une_bougie_d_un_autre_instrument_est_refusee():
    bougies = _bougies_gold()
    etat = _etat_apres(bougies)
    bougie_es = bougies[-1].model_copy(
        update={"instrument_id": "ES", "timestamp": bougies[-1].timestamp + timedelta(hours=1)}
    )
    with pytest.raises(ValueError, match="appartient à GOLD"):
        mettre_a_jour(etat, bougie_es)


def test_une_bougie_posterieure_est_acceptee():
    bougies = _bougies_gold()
    etat = _etat_apres(bougies[:-1])
    nouvel_etat, _ = mettre_a_jour(etat, bougies[-1])
    assert nouvel_etat.nb_bougies_vues == etat.nb_bougies_vues + 1


def test_l_api_refuse_une_bougie_en_retard_et_conserve_l_etat():
    client = TestClient(main.app)
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    client.get("/signal/GOLD")  # chauffe sur les fixtures GOLD (dernière bougie : 2026-08-07 05:00 UTC)
    etat_avant = main._etats_indicateurs["GOLD"].model_copy(deep=True)
    signal_avant = main._dernier_signal["GOLD"]

    bougie_en_retard = {
        "instrument_id": "GOLD", "source": "COMEX", "timeframe": "1h",
        "timestamp": "2026-08-01T00:00:00Z",
        "open": 2270.0, "high": 2280.0, "low": 2265.0, "close": 2278.5, "volume": 1500,
    }
    reponse = client.post("/bougie/GOLD", json=bougie_en_retard)

    assert reponse.status_code == 422
    assert "pas postérieure" in reponse.json()["detail"]
    assert main._etats_indicateurs["GOLD"] == etat_avant
    assert main._dernier_signal["GOLD"] is signal_avant
