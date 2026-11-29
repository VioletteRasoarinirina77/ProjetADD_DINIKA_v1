"""Filtre d'apprentissage des signaux (D-043) : étiquettes, absence de fuite du futur, évaluation."""

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import main
from backtest.walk_forward import walk_forward_backtest, walk_forward_backtest_detaille
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import PackDataRepository
from ml import filtre_signal
from ml.evaluation import evaluer_filtres
from ml.filtre_signal import TraceFiltre, caracteristiques, construire_filtre, etiqueter_signaux
from strategy.rules import COLONNE_SIGNAL_ENTREE, ajouter_signaux

PACK = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"


@pytest.fixture(scope="module")
def bougies_es():
    return PackDataRepository(PACK).candles_validees("ES")


@pytest.fixture(scope="module")
def df_es(bougies_es):
    return ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies_es), "ES"))


def _df_synthetique(ouvertures, hauts, bas, atr=10.0):
    index = pd.date_range("2024-01-01", periods=len(ouvertures), freq="D", tz="UTC")
    df = pd.DataFrame({"open": ouvertures, "high": hauts, "low": bas}, index=index)
    df["close"] = df["open"]
    df["atr_14"] = atr
    df[COLONNE_SIGNAL_ENTREE] = [i == 0 for i in range(len(df))]
    return df


def test_l_etiquette_suit_les_regles_de_sortie_du_simulateur():
    # ES : k = 2,5 et ratio 2 -> entrée 1000, stop 975, take-profit 1050.
    gagnant = _df_synthetique([1000, 1000, 1001], [1000, 1010, 1051], [1000, 990, 999])
    attendu = [{"position": 0, "gagnant": 1, "connu_a": 2}]
    assert etiqueter_signaux(gagnant, "ES").to_dict("records") == attendu
    les_deux = _df_synthetique([1000, 1000], [1000, 1060], [1000, 970])  # stop prioritaire
    assert etiqueter_signaux(les_deux, "ES")["gagnant"].tolist() == [0]
    sans_issue = _df_synthetique([1000, 1000, 1000], [1000, 1010, 1010], [1000, 990, 990])
    assert etiqueter_signaux(sans_issue, "ES").empty  # jamais devinée


def test_les_caracteristiques_n_utilisent_que_le_passe(df_es):
    x = caracteristiques(df_es)
    tronque = caracteristiques(df_es.iloc[:1000])
    pd.testing.assert_frame_equal(x.iloc[:1000], tronque)  # ajouter le futur ne change pas le passé
    assert list(x.columns) == filtre_signal.CARACTERISTIQUES


@pytest.mark.parametrize("nom_modele", ["regression_logistique", "gradient_boosting"])
def test_couper_l_avenir_ne_change_aucune_decision_passee(df_es, nom_modele):
    """Absence de fuite du futur : si une étiquette encore inconnue servait à l'apprentissage, retirer
    les données postérieures à une fenêtre changerait les décisions prises dans cette fenêtre."""
    complet = construire_filtre("ES", nom_modele)(df_es, 250, 60)
    for nb_fenetres in (30, 50):
        fin = 250 + nb_fenetres * 60
        tronque = construire_filtre("ES", nom_modele)(df_es.iloc[:fin], 250, 60)
        assert tronque.equals(complet.iloc[:fin])


def test_le_filtre_ne_touche_que_la_zone_test(df_es):
    signal = construire_filtre("ES", "regression_logistique")(df_es, 250, 60)
    original = df_es[COLONNE_SIGNAL_ENTREE].fillna(False).astype(bool)
    assert signal.iloc[:250].equals(original.iloc[:250])
    assert not (signal & ~original).any()  # un filtre retire des signaux, il n'en crée jamais


def test_sans_historique_suffisant_la_regle_seule_s_applique(df_es):
    trace = TraceFiltre()
    court = df_es.iloc[:400]  # environ 22 signaux : moins que les 30 exemples requis
    signal = construire_filtre("ES", "gradient_boosting", trace=trace)(court, 250, 60)
    assert signal.equals(court[COLONNE_SIGNAL_ENTREE].fillna(False).astype(bool))
    assert trace.fenetres_sans_modele > 0 and trace.positions == []


def test_modele_inconnu_refuse():
    with pytest.raises(ValueError, match="Modèle inconnu"):
        construire_filtre("ES", "reseau_de_neurones")


def test_sans_filtre_le_walk_forward_est_inchange(bougies_es):
    reference = walk_forward_backtest(bougies_es, "ES", 250, 60)
    avec_none, _, _ = walk_forward_backtest_detaille(bougies_es, "ES", 250, 60, filtre_signaux=None)
    assert avec_none == reference


def test_l_evaluation_est_deterministe_et_compare_trois_variantes(bougies_es):
    premiere = evaluer_filtres(bougies_es, "ES", 250, 60, 2_000_000.0)
    seconde = evaluer_filtres(bougies_es, "ES", 250, 60, 2_000_000.0)
    assert premiere == seconde
    variantes = ["regle_seule", "regression_logistique", "gradient_boosting"]
    assert [ligne["modele"] for ligne in premiere] == variantes
    regle = premiere[0]
    assert (regle["nb_trades"], regle["sharpe"]) == (90, pytest.approx(0.533))
    for ligne in premiere[1:]:
        assert 0.0 <= ligne["auc"] <= 1.0
        assert ligne["nb_trades"] <= regle["nb_trades"]


def test_route_d_evaluation_mise_en_cache(monkeypatch):
    appels = []

    def evaluer(bougies, instrument_id):
        appels.append(instrument_id)
        return [{"modele": "regle_seule", "sharpe": 0.5, "auc": None}]

    monkeypatch.setattr(main, "evaluer_filtres", evaluer)
    monkeypatch.setattr(main, "_evaluations_ml", {})
    client = TestClient(main.app)
    assert client.get("/ml/evaluation/ES").json()[0]["modele"] == "regle_seule"
    client.get("/ml/evaluation/ES")
    assert appels == ["ES"]
    assert client.get("/ml/evaluation/XX").status_code == 404
