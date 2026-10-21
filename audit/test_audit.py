"""Tests de audit/logger.py et de son intégration dans main.py."""

import json

import pytest
from fastapi.testclient import TestClient

from audit.logger import (
    FICHIER_AUDIT,
    ID_PROCESSUS,
    execution,
    id_execution_courant,
    journaliser_decision,
    journaliser_requete,
)
from main import EN_TETE_ID_EXECUTION, app

client = TestClient(app)


def _dernieres_lignes_json(n: int) -> list[dict]:
    with open(FICHIER_AUDIT, encoding="utf-8") as f:
        lignes = f.readlines()
    return [json.loads(ligne) for ligne in lignes[-n:]]


def test_journaliser_requete_ecrit_une_ligne_json_valide():
    journaliser_requete("GET", "/health", 200, 12.34)
    derniere = _dernieres_lignes_json(1)[0]

    assert derniere["type"] == "requete_http"
    assert derniere["methode"] == "GET"
    assert derniere["chemin"] == "/health"
    assert derniere["statut_code"] == 200
    assert derniere["duree_ms"] == 12.34
    assert "timestamp" in derniere


def test_journaliser_decision_ecrit_les_champs_fournis():
    journaliser_decision("signal_quantitatif", "GOLD", {"rsi_14": 58.3, "atr_14": 12.4})
    derniere = _dernieres_lignes_json(1)[0]

    assert derniere["type"] == "signal_quantitatif"
    assert derniere["instrument_id"] == "GOLD"
    assert derniere["rsi_14"] == 58.3
    assert derniere["atr_14"] == 12.4


def test_appel_signal_journalise_la_requete_et_la_decision():
    """Test d'intégration : UN appel HTTP doit produire DEUX lignes de journal --
    la requête (middleware) ET la décision (dans la route elle-même)."""
    client.get("/signal/GOLD")
    lignes = _dernieres_lignes_json(2)
    types_presents = {ligne["type"] for ligne in lignes}

    assert "signal_quantitatif" in types_presents
    assert "requete_http" in types_presents


def test_appel_backtest_journalise_les_metriques():
    client.get("/backtest/ES?taille_train=60&taille_test=20")
    lignes = _dernieres_lignes_json(5)
    decisions_backtest = [ligne for ligne in lignes if ligne["type"] == "validation_backtest"]

    assert len(decisions_backtest) >= 1
    assert decisions_backtest[-1]["instrument_id"] == "ES"
    assert "nb_trades" in decisions_backtest[-1]


def test_requete_en_erreur_est_aussi_journalisee():
    """Même un instrument inconnu (404) doit apparaître dans le journal --
    un audit qui ne trace que les succès ne sert à rien en cas d'incident."""
    client.get("/signal/INSTRUMENT_INCONNU")
    derniere_requete = [ligne for ligne in _dernieres_lignes_json(3) if ligne["type"] == "requete_http"]

    assert len(derniere_requete) >= 1
    assert derniere_requete[-1]["statut_code"] == 404


def test_le_fichier_de_log_existe_et_grandit_avec_l_usage():
    taille_avant = FICHIER_AUDIT.stat().st_size
    client.get("/health")
    taille_apres = FICHIER_AUDIT.stat().st_size
    assert taille_apres > taille_avant


# ---------------------------------------------------------------------------
# A9 : identifiant de corrélation de l'exécution
# ---------------------------------------------------------------------------


def test_chaque_ligne_porte_un_identifiant_d_execution():
    journaliser_decision("test_a9", "ES", {})
    assert _dernieres_lignes_json(1)[0]["id_execution"] == ID_PROCESSUS


def test_un_bloc_execution_partage_son_identifiant_puis_le_rend():
    with execution() as id_exec:
        journaliser_decision("etape_1", "ES", {})
        journaliser_decision("etape_2", "ES", {})
        assert id_execution_courant() == id_exec
    lignes = _dernieres_lignes_json(2)
    assert {ligne["id_execution"] for ligne in lignes} == {id_exec}
    assert id_execution_courant() == ID_PROCESSUS


def test_une_requete_et_sa_decision_partagent_l_identifiant_renvoye_en_en_tete():
    reponse = client.get("/signal/GOLD")
    id_exec = reponse.headers[EN_TETE_ID_EXECUTION]
    lignes = [ligne for ligne in _dernieres_lignes_json(5) if ligne["id_execution"] == id_exec]
    assert {ligne["type"] for ligne in lignes} >= {"requete_http", "signal_quantitatif"}


def test_deux_requetes_ont_deux_identifiants_differents():
    premier = client.get("/health").headers[EN_TETE_ID_EXECUTION]
    second = client.get("/health").headers[EN_TETE_ID_EXECUTION]
    assert premier != second


def test_un_identifiant_fourni_par_l_appelant_est_repris_s_il_est_valide():
    reponse = client.get("/health", headers={EN_TETE_ID_EXECUTION: "d7-panneau_42"})
    assert reponse.headers[EN_TETE_ID_EXECUTION] == "d7-panneau_42"
    assert _dernieres_lignes_json(1)[0]["id_execution"] == "d7-panneau_42"


def test_un_identifiant_invalide_est_remplace_et_jamais_ecrit_dans_le_journal():
    reponse = client.get("/health", headers={EN_TETE_ID_EXECUTION: 'x" , "niveau": "FAUX'})
    id_exec = reponse.headers[EN_TETE_ID_EXECUTION]
    assert id_exec != 'x" , "niveau": "FAUX' and len(id_exec) == 16
    assert _dernieres_lignes_json(1)[0]["id_execution"] == id_exec



# ---------------------------------------------------------------------------
# Erreurs internes (HTTP 500) : journalisées sans donnée de la requête, puis propagées
# ---------------------------------------------------------------------------

ROUTE_EN_ERREUR = "/_test_erreur_interne"
MESSAGE_CONFIDENTIEL = "message-confidentiel secret=abc"


@pytest.fixture
def route_en_erreur():
    """Route temporaire qui lève une exception non gérée, retirée après le test."""

    def lever_une_erreur():
        raise RuntimeError(MESSAGE_CONFIDENTIEL)

    app.add_api_route(ROUTE_EN_ERREUR, lever_une_erreur, methods=["GET", "POST"], include_in_schema=False)
    route = app.router.routes[-1]
    yield
    app.router.routes.remove(route)


def _lignes_brutes_depuis(taille: int) -> list[str]:
    with open(FICHIER_AUDIT, encoding="utf-8") as f:
        f.seek(taille)
        return [ligne for ligne in f if ligne.strip()]


def test_une_erreur_interne_est_journalisee_avec_statut_type_et_identifiant(route_en_erreur):
    client_500 = TestClient(app, raise_server_exceptions=False)
    taille = FICHIER_AUDIT.stat().st_size
    reponse = client_500.post(
        f"{ROUTE_EN_ERREUR}?jeton=abc123",
        json={"mot_de_passe": "secret-xyz"},
        headers={EN_TETE_ID_EXECUTION: "test-500"},
    )
    assert reponse.status_code == 500
    lignes = [json.loads(ligne) for ligne in _lignes_brutes_depuis(taille)]
    requetes = [ligne for ligne in lignes if ligne["type"] == "requete_http"]
    assert len(requetes) == 1
    assert requetes[0]["statut_code"] == 500
    assert requetes[0]["type_erreur"] == "RuntimeError"
    assert requetes[0]["id_execution"] == "test-500"
    assert requetes[0]["chemin"] == ROUTE_EN_ERREUR  # chemin seul, sans paramètres de requête


def test_une_erreur_interne_ne_journalise_ni_message_ni_trace_ni_donnees_de_requete(route_en_erreur):
    client_500 = TestClient(app, raise_server_exceptions=False)
    taille = FICHIER_AUDIT.stat().st_size
    client_500.post(f"{ROUTE_EN_ERREUR}?jeton=abc123", json={"mot_de_passe": "secret-xyz"})
    texte = "".join(_lignes_brutes_depuis(taille))
    assert texte, "aucune ligne écrite pour l'erreur interne"
    for interdit in ("secret", "abc123", "mot_de_passe", "confidentiel", "Traceback", "jeton"):
        assert interdit not in texte


def test_une_erreur_interne_sans_identifiant_fourni_recoit_un_identifiant_genere(route_en_erreur):
    client_500 = TestClient(app, raise_server_exceptions=False)
    taille = FICHIER_AUDIT.stat().st_size
    client_500.get(ROUTE_EN_ERREUR)
    ligne = json.loads(_lignes_brutes_depuis(taille)[-1])
    assert ligne["statut_code"] == 500 and len(ligne["id_execution"]) == 16


def test_l_exception_interne_est_toujours_propagee(route_en_erreur):
    """Comportement inchangé : le middleware journalise puis relance l'exception."""
    with pytest.raises(RuntimeError):
        TestClient(app).get(ROUTE_EN_ERREUR)


def test_une_requete_normale_n_a_pas_de_champ_type_erreur():
    client.get("/health")
    assert "type_erreur" not in _dernieres_lignes_json(1)[0]


# ---------------------------------------------------------------------------
# Une ligne par trade simulé d'un backtest (entrée, sortie, motif)
# ---------------------------------------------------------------------------

MOTIFS_CLOTURE = {"stop", "stop_gap", "take_profit"}
CHAMPS_TRADE = {"numero", "entree_ts", "prix_entree", "sortie_ts", "prix_sortie", "motif_sortie", "taille",
                "pnl_dollars"}


def _trades_journalises(taille: int, id_exec: str) -> list[dict]:
    return [
        ligne for ligne in (json.loads(brute) for brute in _lignes_brutes_depuis(taille))
        if ligne["type"] == "trade_simule" and ligne["id_execution"] == id_exec
    ]


def test_get_backtest_journalise_une_ligne_par_trade_de_la_zone_test():
    taille = FICHIER_AUDIT.stat().st_size
    reponse = client.get(
        "/backtest/ES?taille_train=60&taille_test=20", headers={EN_TETE_ID_EXECUTION: "bt-get"}
    )
    assert reponse.status_code == 200
    lignes = _trades_journalises(taille, "bt-get")
    clotures = [ligne for ligne in lignes if ligne["motif_sortie"] in MOTIFS_CLOTURE]
    ouvertes = [ligne for ligne in lignes if ligne["motif_sortie"] == "non_cloturee_fin_des_donnees"]
    assert len(clotures) == reponse.json()["nb_trades"]
    assert len(ouvertes) <= 1
    assert [ligne["numero"] for ligne in lignes] == list(range(1, len(lignes) + 1))
    for ligne in clotures:
        assert CHAMPS_TRADE <= ligne.keys()
        assert ligne["sortie_ts"] >= ligne["entree_ts"]
    for ligne in ouvertes:
        assert ligne["sortie_ts"] is None and ligne["pnl_dollars"] is None


def test_post_backtest_relie_chaque_trade_au_rapport():
    taille = FICHIER_AUDIT.stat().st_size
    reponse = client.post(
        "/backtest", json={"instrument_id": "ES"}, headers={EN_TETE_ID_EXECUTION: "bt-post"}
    )
    assert reponse.status_code == 201
    rapport = reponse.json()
    lignes = _trades_journalises(taille, "bt-post")
    clotures = [ligne for ligne in lignes if ligne["motif_sortie"] in MOTIFS_CLOTURE]
    assert len(clotures) == rapport["resultat"]["nb_trades"]
    assert {ligne["id_backtest"] for ligne in lignes} == {rapport["id_backtest"]}


def test_le_journal_des_trades_ne_change_pas_le_resultat_du_backtest():
    """Le résultat de la route est identique à celui du moteur appelé directement."""
    from backtest.walk_forward import walk_forward_backtest
    from main import obtenir_bougies

    attendu = walk_forward_backtest(obtenir_bougies("ES"), "ES", 60, 20)
    obtenu = client.get("/backtest/ES?taille_train=60&taille_test=20").json()
    assert obtenu["nb_trades"] == attendu.nb_trades
    assert obtenu["sharpe"] == attendu.sharpe
    assert obtenu["taux_reussite"] == attendu.taux_reussite
