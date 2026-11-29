"""Rapport d'évaluation du filtre d'apprentissage (scripts/evaluation_ml.py, D-043) et route ML."""

from pathlib import Path

from fastapi.testclient import TestClient

import main
from scripts import evaluation_ml
from stockage.depot import VARIABLE_ENV_BASE, DepotQuant

PACK = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"
LIGNE = {
    "instrument_id": "ES", "modele": "regle_seule", "taille_train": 250, "taille_test": 60, "seuil": None,
    "nb_signaux_test": None, "auc": None, "nb_trades": 90, "taux_reussite": 0.444, "sharpe": 0.529,
    "drawdown_max": 0.06, "part_gagnants_conserves": None, "part_gagnants_tous": None,
    "fenetres_sans_modele": None,
}


def test_le_rapport_compare_les_trois_variantes_et_cite_ses_donnees():
    texte, lignes, provenance = evaluation_ml.generer_evaluation(PACK, dernieres_bougies=900)
    assert provenance["dataset_version"] == "1.0"
    modeles = [ligne["modele"] for ligne in lignes]
    assert modeles == ["regle_seule", "regression_logistique", "gradient_boosting"]
    assert "| regle_seule | — | — | — | — |" in texte
    assert "900 bougies" in texte and provenance["sha256"] in texte
    assert "promesse de gain" in texte


def test_main_ecrit_le_rapport_et_l_enregistre_en_base(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluation_ml, "SORTIE_PAR_DEFAUT", tmp_path / "evaluation_ml_ES.md")
    provenance = {"dataset_version": "1.2", "sha256": "abc"}
    monkeypatch.setattr(evaluation_ml, "generer_evaluation", lambda pack: ("# Rapport", [LIGNE], provenance))
    depot = DepotQuant("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(evaluation_ml, "depot_depuis_environnement", lambda: depot)
    evaluation_ml.main()
    assert (tmp_path / "evaluation_ml_ES_v1.2.md").read_text(encoding="utf-8") == "# Rapport"
    enregistree = depot.evaluations_ml("ES")[0]
    trace = (enregistree["modele"], enregistree["dataset_version"], enregistree["sha256"])
    assert trace == ("regle_seule", "1.2", "abc")


def test_la_route_enregistre_l_evaluation_en_base(monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, "sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(main, "_evaluations_ml", {})
    monkeypatch.setattr(main, "evaluer_filtres", lambda bougies, instrument_id: [LIGNE])
    client = TestClient(main.app)
    assert client.get("/ml/evaluation/ES").status_code == 200
    assert main._obtenir_depot().evaluations_ml("ES")[0]["sharpe"] == 0.529


def test_un_historique_trop_court_donne_une_erreur_422(monkeypatch):
    monkeypatch.setattr(main, "_evaluations_ml", {})

    def trop_court(bougies, instrument_id):
        raise ValueError("Pas assez de bougies.")

    monkeypatch.setattr(main, "evaluer_filtres", trop_court)
    reponse = TestClient(main.app).get("/ml/evaluation/ES")
    assert reponse.status_code == 422 and "Pas assez" in reponse.json()["detail"]
