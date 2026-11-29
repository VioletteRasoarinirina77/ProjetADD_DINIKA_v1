"""Contrat « Signal quantitatif » v1.1 (D-030) : signal d'entrée, taux de réussite, niveau de risque.

Champs produits par la Piste Quant (D2/D3/D4) pour la Piste IA (D6), conformément à l'offre technique §2.4
(dépendances D3 -> D6 et D4 -> D6, sens P2 -> P3).
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
from backtest.walk_forward import walk_forward_backtest
from config.instruments import ParametresSignalQuantitatif, obtenir_config
from contracts.schemas import NiveauRisque, SignalQuantitatif
from indicators.incremental import EtatIndicateurs, mettre_a_jour
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import PackDataRepository
from risk.niveau_risque import classer_percentile, evaluer_niveau_risque
from services.quant_engine import calculer_signal_quantitatif
from strategy.rules import COLONNE_SIGNAL_ENTREE, ajouter_signaux, croisement_haussier

PACK = Path(__file__).parents[1] / "fixtures" / "integration" / "pack_es_v1"
PARAMETRES_4 = ParametresSignalQuantitatif(fenetre_percentile_volatilite=4)


# ------------------------------------------------------------------ niveau de risque (D4)


@pytest.mark.parametrize(
    ("historique", "niveau", "percentile"),
    [
        ([0.04, 0.03, 0.02, 0.01], NiveauRisque.FAIBLE, 0.25),
        ([0.01, 0.03, 0.04, 0.02], NiveauRisque.MODERE, 0.5),
        ([0.01, 0.02, 0.03, 0.04], NiveauRisque.ELEVE, 1.0),
    ],
)
def test_le_niveau_suit_le_percentile_de_la_volatilite_du_jour(historique, niveau, percentile):
    evaluation = evaluer_niveau_risque(historique, PARAMETRES_4)
    assert evaluation.niveau is niveau
    assert evaluation.percentile_volatilite == pytest.approx(percentile)
    assert evaluation.atr_pourcentage == pytest.approx(historique[-1] * 100)
    assert evaluation.fenetre_seances == 4


def test_seules_les_dernieres_seances_de_la_fenetre_comptent():
    # La valeur ancienne (0,99) sort de la fenêtre de 4 : la dernière redevient la plus haute.
    assert evaluer_niveau_risque([0.99, 0.01, 0.02, 0.03, 0.04], PARAMETRES_4).niveau is NiveauRisque.ELEVE


def test_aucun_niveau_publie_pendant_la_chauffe():
    assert evaluer_niveau_risque([0.01, 0.02, 0.03], PARAMETRES_4) is None


def test_seuils_aux_bornes():
    p = ParametresSignalQuantitatif()
    assert classer_percentile(0.32, p) is NiveauRisque.FAIBLE
    assert classer_percentile(0.33, p) is NiveauRisque.MODERE
    assert classer_percentile(0.66, p) is NiveauRisque.MODERE
    assert classer_percentile(0.67, p) is NiveauRisque.ELEVE


def test_parametres_par_defaut_et_seuils_incoherents_refuses():
    p = obtenir_config("ES").signal
    assert (p.fenetre_percentile_volatilite, p.seuil_risque_faible, p.seuil_risque_eleve) == (250, 0.33, 0.66)
    assert (p.taille_train_validation, p.taille_test_validation) == (250, 60)
    with pytest.raises(ValidationError):
        ParametresSignalQuantitatif(seuil_risque_faible=0.7, seuil_risque_eleve=0.6)


# ------------------------------------------------------------------ cohérence temps réel / batch (pack ES)


@pytest.fixture(scope="module")
def bougies_es():
    return PackDataRepository(PACK).candles_validees("ES")


def test_le_signal_d_entree_incremental_est_identique_a_celui_du_backtest(bougies_es):
    """Même règle D3 bougie par bougie (API) et sur la série (backtest), sur les 4 453 bougies du pack."""
    batch = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies_es), "ES"))
    etat, incremental = EtatIndicateurs(), []
    for bougie in bougies_es:
        precedent = etat
        etat, _ = mettre_a_jour(etat, bougie)
        incremental.append(croisement_haussier(precedent.au_dessus_sma, etat.au_dessus_sma))
    assert incremental == batch[COLONNE_SIGNAL_ENTREE].tolist()
    assert sum(incremental) == 247


def test_le_niveau_de_risque_incremental_egale_le_batch_sur_la_derniere_bougie(bougies_es):
    etat = EtatIndicateurs()
    for bougie in bougies_es:
        etat, _ = mettre_a_jour(etat, bougie)
    incremental = evaluer_niveau_risque(etat.derniers_atr_pourcentage, obtenir_config("ES").signal)
    batch = calculer_signal_quantitatif("ES", bougies_es).evaluation_risque
    assert incremental == batch
    assert len(etat.derniers_atr_pourcentage) == 250  # mémoire bornée : coût constant


def test_le_walk_forward_joint_son_protocole(bougies_es):
    resultat = walk_forward_backtest(bougies_es, "ES", 250, 60)
    protocole = resultat.protocole
    assert (protocole.taille_train, protocole.taille_test, protocole.nb_fenetres) == (250, 60, 70)
    assert protocole.debut_test == bougies_es[250].timestamp
    assert protocole.fin_test == bougies_es[250 + 70 * 60 - 1].timestamp


# ------------------------------------------------------------------ API


@pytest.fixture
def client():
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    return TestClient(main.app)


def test_get_signal_es_publie_le_contrat_v1_1_complet(client, monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    signal = client.get("/signal/ES").json()

    assert signal["version_contrat"] == "1.2.0"
    assert isinstance(signal["signal_entree"], bool)
    # Taux du walk-forward de référence 250/60 (rapport D3), avec son protocole.
    assert signal["taux_reussite_historique"] == pytest.approx(0.444)
    assert signal["validation"]["taux_reussite"] == signal["taux_reussite_historique"]
    assert signal["validation"]["protocole"]["taille_train"] == 250
    assert signal["validation"]["protocole"]["taille_test"] == 60
    # Niveau de risque et sa justification chiffrée.
    evaluation = signal["evaluation_risque"]
    assert signal["niveau_risque"] == evaluation["niveau"]
    attendu = classer_percentile(evaluation["percentile_volatilite"], obtenir_config("ES").signal)
    assert signal["niveau_risque"] == attendu.value


def test_post_bougie_conserve_la_validation_et_recalcule_signal_et_risque(client, bougies_es, monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    avant = client.get("/signal/ES").json()
    derniere = bougies_es[-1]
    nouvelle = derniere.model_copy(
        update={"timestamp": derniere.timestamp.replace(day=14), "close": derniere.close * 1.03,
                "high": derniere.high * 1.03}
    )
    reponse = client.post("/bougie/ES", json=nouvelle.model_dump(mode="json"))
    assert reponse.status_code == 200, reponse.text
    apres = reponse.json()

    assert apres["timestamp"].startswith("2026-09-14")
    assert apres["validation"] == avant["validation"]
    assert apres["taux_reussite_historique"] == avant["taux_reussite_historique"]
    assert isinstance(apres["signal_entree"], bool)
    assert apres["niveau_risque"] in {n.value for n in NiveauRisque}


def test_historique_trop_court_aucun_taux_publie(client):
    """GOLD (150 bougies synthétiques) < 250 + 60 : aucun taux n'est inventé."""
    signal = client.get("/signal/GOLD").json()
    assert signal["taux_reussite_historique"] is None
    assert signal["validation"] is None
    assert signal["niveau_risque"] is None  # 150 bougies < fenêtre de 250 séances


def test_un_signal_v1_0_reste_valide():
    """Compatibilité ascendante : un message v1.0 (sans les nouveaux champs) est toujours accepté."""
    signal_v1_0 = {
        "instrument_id": "ES", "source": "databento", "timeframe": "1D",
        "timestamp": "2026-09-13T00:00:00Z",
        "indicateurs": {"sma_20": 7687.5},
        "risque": {
            "taille_position_recommandee": 2, "stop_loss": 7461.4, "take_profit": 7923.7,
            "capital_virtuel": 2_000_000.0, "risque_max_dollars": 20_000.0, "risque_par_contrat": 7706.6,
            "exposition_notionnelle": 761_550.0, "pourcentage_risque_engage": 0.0077,
        },
    }
    signal = SignalQuantitatif.model_validate(signal_v1_0)
    assert signal.signal_entree is None and signal.niveau_risque is None


# ------------------------------------------------------------------ v1.2.0 (D-041, demandes IA1 et IA4)


def test_get_signal_publie_le_protocole_et_la_date_du_taux(client, monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    avant = datetime.now(UTC)
    signal = client.get("/signal/ES").json()
    assert signal["protocole_backtest"] == (
        "walk-forward glissant 250/60, 70 fenêtres, TEST du 2012-12-20 au 2026-09-09"
    )
    date_calcul = datetime.fromisoformat(signal["date_calcul_taux_reussite"].replace("Z", "+00:00"))
    assert avant <= date_calcul <= datetime.now(UTC)


def test_la_date_du_taux_ne_change_pas_quand_le_taux_est_reutilise(client, bougies_es, monkeypatch):
    """IA4 : le taux, calculé à la chauffe puis réutilisé, garde sa date (D6 signale un taux ancien)."""
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    avant = client.get("/signal/ES").json()
    derniere = bougies_es[-1]
    nouvelle = derniere.model_copy(update={"timestamp": derniere.timestamp.replace(day=14)})
    apres = client.post("/bougie/ES", json=nouvelle.model_dump(mode="json")).json()
    assert apres["date_calcul_taux_reussite"] == avant["date_calcul_taux_reussite"]
    assert apres["protocole_backtest"] == avant["protocole_backtest"]


def test_sans_taux_ni_protocole_ni_date(client):
    signal = client.get("/signal/GOLD").json()
    assert signal["protocole_backtest"] is None
    assert signal["date_calcul_taux_reussite"] is None


def test_un_message_v1_1_reste_valide_et_son_protocole_est_derive():
    """Un message v1.1 (sans les champs v1.2) reste accepté ; le résumé vient de son protocole."""
    message = {
        "version_contrat": "1.1.0", "instrument_id": "ES", "source": "databento", "timeframe": "1D",
        "timestamp": "2026-09-13T00:00:00Z", "indicateurs": {},
        "risque": {
            "taille_position_recommandee": 2, "stop_loss": 7461.4, "take_profit": 7923.7,
            "capital_virtuel": 2_000_000.0, "risque_max_dollars": 20_000.0, "risque_par_contrat": 7706.6,
            "exposition_notionnelle": 761_550.0, "pourcentage_risque_engage": 0.0077,
        },
        "validation": {"sharpe": 0.6, "drawdown_max": 0.06, "taux_reussite": 0.45, "nb_trades": 86,
                       "protocole": {"taille_train": 250, "taille_test": 60, "nb_fenetres": 71,
                                     "debut_test": "2012-12-17T00:00:00Z",
                                     "fin_test": "2026-09-10T00:00:00Z"}},
    }
    signal = SignalQuantitatif.model_validate(message)
    attendu = "walk-forward glissant 250/60, 71 fenêtres, TEST du 2012-12-17 au 2026-09-10"
    assert signal.protocole_backtest == attendu
    assert signal.date_calcul_taux_reussite is None
