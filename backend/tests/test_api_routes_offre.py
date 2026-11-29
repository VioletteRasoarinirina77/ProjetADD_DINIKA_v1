"""Routes de l'offre technique §2.7 (D-032) : D2 indicateurs, D3 backtest, D4 risque.

Elles réutilisent les calculs existants : on vérifie qu'elles renvoient les MÊMES valeurs que les modules
testés par ailleurs, et qu'elles refusent proprement les demandes invalides.
"""

import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _environnement_dev(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    main._rapports_backtest.clear()


# ------------------------------------------------------------------ D2


def test_catalogue_liste_les_six_indicateurs_et_leur_chauffe():
    catalogue = client.get("/indicateurs/catalogue").json()
    assert [i["nom"] for i in catalogue["indicateurs"]] == [
        "sma_20", "ema_20", "rsi_14", "macd", "macd_signal", "atr_14"
    ]
    es = catalogue["instruments"]["ES"]
    assert es["observations_requises"]["rsi_14"] == 15
    assert es["origine_donnees"] == "reel_gele"
    assert catalogue["version_contrat"] == "1.2.0"


def test_indicateurs_es_horizon_rend_les_dernieres_bougies_et_egale_le_signal():
    valeurs = client.get("/indicateurs/ES", params={"horizon": 3}).json()
    assert len(valeurs) == 3
    assert valeurs[-1]["timestamp"] == "2026-09-13T00:00:00Z"
    signal = client.get("/signal/ES").json()["indicateurs"]
    for nom, valeur in signal.items():
        assert valeurs[-1][nom] == pytest.approx(valeur, rel=1e-9)


def test_indicateurs_en_chauffe_valent_null_jamais_zero():
    valeurs = client.get("/indicateurs/GOLD", params={"horizon": 150}).json()
    assert valeurs[0]["sma_20"] is None and valeurs[0]["atr_14"] is None
    assert valeurs[-1]["sma_20"] is not None


@pytest.mark.parametrize(
    ("chemin", "code"), [("/indicateurs/INCONNU", 404), ("/indicateurs/ES?horizon=0", 422)]
)
def test_indicateurs_demandes_invalides(chemin, code):
    assert client.get(chemin).status_code == code


# ------------------------------------------------------------------ D4


def test_position_risque_es_par_defaut_et_avec_un_capital_choisi():
    position = client.get("/risque/ES/position").json()
    assert position["risque"]["capital_virtuel"] == 2_000_000.0
    assert position["risque"]["taille_position_recommandee"] >= 1
    assert position["prix_reference"] == pytest.approx(7615.5)
    assert position["niveau_risque"] == client.get("/signal/ES").json()["niveau_risque"]

    petit = client.get("/risque/ES/position", params={"capital_virtuel": 10_000}).json()
    assert petit["risque"]["taille_position_recommandee"] == 0


def test_position_risque_refuse_un_capital_negatif_et_un_instrument_inconnu():
    assert client.get("/risque/ES/position", params={"capital_virtuel": -1}).status_code == 422
    assert client.get("/risque/INCONNU/position").status_code == 404


def test_alertes_par_defaut_sur_les_instruments_reels_sous_5_secondes():
    reponse = client.get("/risque/alertes").json()
    assert [r["instrument_id"] for r in reponse] == ["ES"]
    assert reponse[0]["duree_calcul_secondes"] < 5.0
    assert all({"niveau", "code", "message"} <= set(a) for a in reponse[0]["alertes"])


def test_alertes_instrument_inconnu():
    assert client.get("/risque/alertes", params={"instruments": "ES,INCONNU"}).status_code == 404


# ------------------------------------------------------------------ D3


def test_post_backtest_par_defaut_reprend_le_protocole_de_reference_et_se_relit():
    reponse = client.post("/backtest", json={"instrument_id": "ES"})
    assert reponse.status_code == 201
    rapport = reponse.json()
    assert rapport["resultat"]["taux_reussite"] == pytest.approx(0.444)
    assert rapport["resultat"]["nb_trades"] == 90
    assert (rapport["demande"]["taille_train"], rapport["demande"]["taille_test"]) == (250, 60)
    assert rapport["provenance"]["sha256"].startswith("23af73a8")
    assert "ne préjuge pas" in rapport["avertissement"]

    relu = client.get(f"/backtest/{rapport['id_backtest']}/rapport")
    assert relu.status_code == 200
    assert relu.json() == rapport


def test_post_backtest_sur_une_periode_ne_garde_que_ses_bougies():
    periode = {"instrument_id": "ES", "debut": "2020-01-01T00:00:00Z", "fin": "2025-12-31T00:00:00Z"}
    rapport = client.post("/backtest", json=periode).json()
    assert rapport["nb_bougies"] < 4453
    assert rapport["resultat"]["protocole"]["debut_test"] >= "2020-01-01"
    assert rapport["resultat"]["protocole"]["fin_test"] <= "2025-12-31T00:00:00Z"


@pytest.mark.parametrize(
    ("corps", "code"),
    [
        ({"instrument_id": "INCONNU"}, 404),
        ({"instrument_id": "ES", "debut": "2020-01-01T00:00:00"}, 422),  # date sans fuseau
        ({"instrument_id": "ES", "debut": "2021-01-01T00:00:00Z", "fin": "2020-01-01T00:00:00Z"}, 422),
        ({"instrument_id": "ES", "debut": "2026-09-01T00:00:00Z"}, 422),  # trop peu de bougies
        ({"instrument_id": "ES", "strategie": "autre"}, 422),
        ({"instrument_id": "ES", "taille_train": 0}, 422),
    ],
)
def test_post_backtest_demandes_invalides(corps, code):
    assert client.post("/backtest", json=corps).status_code == code


def test_rapport_inconnu_404():
    assert client.get("/backtest/inexistant/rapport").status_code == 404


def test_les_rapports_conserves_sont_bornes(monkeypatch):
    monkeypatch.setattr(main, "NB_RAPPORTS_BACKTEST_CONSERVES", 2)
    demande = {"instrument_id": "ES", "debut": "2022-01-01T00:00:00Z"}
    ids = [client.post("/backtest", json=demande).json()["id_backtest"] for _ in range(3)]
    assert client.get(f"/backtest/{ids[0]}/rapport").status_code == 404  # le plus ancien est oublié
    assert client.get(f"/backtest/{ids[2]}/rapport").status_code == 200


# ------------------------------------------------------------------ erreurs internes traduites en codes HTTP


def _leve_valeur(*_args, **_kwargs):
    raise ValueError("historique insuffisant")


def test_indicateurs_erreur_de_calcul_422(monkeypatch):
    monkeypatch.setattr(main, "ajouter_indicateurs", _leve_valeur)
    assert client.get("/indicateurs/ES").status_code == 422


def test_alertes_erreur_de_synthese_422(monkeypatch):
    monkeypatch.setattr(main, "construire_synthese_panneau_risque", _leve_valeur)
    reponse = client.get("/risque/alertes")
    assert reponse.status_code == 422
    assert reponse.json()["detail"].startswith("ES")


def test_position_erreur_de_calcul_422(monkeypatch):
    monkeypatch.setattr(main, "_etat_ou_chauffer", _leve_valeur)
    assert client.get("/risque/ES/position").status_code == 422


def test_position_instrument_synthetique_non_autorise_403(monkeypatch):
    monkeypatch.delenv(main.VARIABLE_ENV_SYNTHETIQUE, raising=False)
    assert client.get("/risque/GOLD/position").status_code == 403


# ------------------------------------------------------------------ Instruments (interface React)


def test_les_instruments_viennent_de_la_configuration(monkeypatch):
    monkeypatch.delenv("DINIKA_AUTORISER_SYNTHETIQUE", raising=False)
    instruments = {i["instrument_id"]: i for i in client.get("/instruments").json()}
    assert set(instruments) == set(main.INSTRUMENTS)
    es = instruments["ES"]
    assert (es["origine_donnees"], es["disponible"], es["taille_tick"], es["multiplicateur_contrat"]) == (
        "reel_gele", True, 0.25, 50.0
    )
    assert (es["taille_train_reference"], es["taille_test_reference"], es["capital_virtuel_defaut"]) == (
        250, 60, 2_000_000.0
    )
    assert instruments["GOLD"]["disponible"] is False


def test_un_instrument_synthetique_devient_disponible_sur_autorisation(monkeypatch):
    monkeypatch.setenv("DINIKA_AUTORISER_SYNTHETIQUE", "1")
    gold = next(i for i in client.get("/instruments").json() if i["instrument_id"] == "GOLD")
    assert (gold["disponible"], gold["origine_donnees"]) == (True, "synthetique")
