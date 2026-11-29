"""Finalisation : panne de la base, Signal fusionné dans D8, campagne hors-échantillon, tableau de bord D7."""

from datetime import UTC, datetime

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import main
from contracts.schemas import SignalFusionne
from paper_trading.live import Decision, SimulationEnDirect
from paper_trading.signal_fusionne import VARIABLE_ENV_PISTE_IA, lire_signal_fusionne, signal_technique_seule
from stockage.depot import VARIABLE_ENV_BASE, DepotQuant

URL_MEMOIRE = "sqlite+pysqlite:///:memory:"
URL_BASE_ARRETEE = "postgresql+psycopg://u:p@127.0.0.1:1/base"
URL_IA = "http://piste-ia.test"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv(VARIABLE_ENV_PISTE_IA, raising=False)
    monkeypatch.delenv(VARIABLE_ENV_BASE, raising=False)
    monkeypatch.setattr(main, "_depot", None)
    monkeypatch.setattr(main, "_url_depot", None)
    monkeypatch.setattr(main, "_echec_ouverture_base", None)
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    main._campagnes.clear()
    return TestClient(main.app)


def _signal_fusionne_ia(decision="entrer", mode="complet") -> dict:
    return {
        "version_contrat": "1.0.0",
        "signal_id": "b3c1e2a0-7d4f-4c8e-9a11-5f0d2c6b8e31",
        "instrument_id": "ES",
        "horodatage": "2026-10-28T09:15:00Z",
        "decision": decision,
        "conviction": "forte" if decision == "entrer" else None,
        "mode_fusion": mode,
        "explication": "Entrée proposée : croisement haussier, sentiment positif.",
        "facteurs": [{"source": "sentiment", "libelle": "Sentiment positif", "effet": "confirme"}],
        "quant": {
            "version_contrat": "1.2.0",
            "signal_entree": True,
            "taux_reussite_historique": None,
            "protocole_backtest": None,
            "date_calcul": None,
            "niveau_risque": "modere",
        },
        "sentiment": {"label": "positif", "confiance": 0.87, "nb_actualites": 3, "citations": []},
        "parametres_regle": {"seuil_confiance": 0.6, "seuil_contraire": 0.75, "fraicheur_max_h": 48},
    }


# --- Base arrêtée ------------------------------------------------------------------------------------------


def test_une_base_arretee_ne_fait_echouer_aucun_calcul(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_BASE_ARRETEE)
    assert client.get("/signal/ES").status_code == 200
    assert client.get("/simulation/performance").status_code == 200
    sante = client.get("/health").json()
    assert (sante["statut"], sante["stockage"]) == ("ok", "injoignable")
    reponse = client.get("/historique/backtests")
    assert reponse.status_code == 503
    assert "injoignable" in reponse.json()["detail"]


def test_la_connexion_nest_pas_retentee_avant_le_delai(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_BASE_ARRETEE)
    assert main._obtenir_depot() is None
    appels = []
    monkeypatch.setattr(main, "DepotQuant", lambda url: appels.append(url))
    assert main._obtenir_depot() is None
    assert appels == []
    monkeypatch.setattr(main, "DELAI_NOUVEL_ESSAI_BASE_SECONDES", -1.0)
    main._obtenir_depot()
    assert appels == [URL_BASE_ARRETEE]


def test_une_panne_pendant_une_lecture_donne_503(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_MEMOIRE)

    def panne(*_args, **_kwargs):
        raise OperationalError("SELECT", {}, Exception("base arrêtée"))

    monkeypatch.setattr(DepotQuant, "backtests", panne)
    assert client.get("/historique/backtests").status_code == 503


def test_health_sans_base_et_avec_base(client, monkeypatch):
    assert client.get("/health").json()["stockage"] == "desactive"
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_MEMOIRE)
    assert client.get("/health").json()["stockage"] == "ok"
    monkeypatch.setattr(DepotQuant, "verifier", lambda _self: False)
    assert client.get("/health").json()["stockage"] == "injoignable"


def test_la_sonde_signale_une_base_qui_ne_repond_plus():
    depot = DepotQuant(URL_MEMOIRE)
    assert depot.verifier() is True
    depot.moteur.dispose()
    depot.moteur = None
    assert depot.verifier() is False


# --- Copie du journal D8 en base ----------------------------------------------------------------------------


def _simulation_avec_evenements() -> SimulationEnDirect:
    simulation = SimulationEnDirect(100_000.0)
    instant = datetime(2026, 9, 13, tzinfo=UTC)
    simulation.enregistrer_decision(Decision(instrument_id="ES", decision="attendre"), 60.0, instant, instant)
    simulation.enregistrer_decision(Decision(instrument_id="ES", decision="attendre"), 60.0, instant, instant)
    return simulation


def test_la_copie_du_journal_est_idempotente_et_garde_les_evenements_identiques():
    depot = DepotQuant(URL_MEMOIRE)
    simulation = _simulation_avec_evenements()
    assert depot.synchroniser_evenements(simulation.evenements) == 2
    assert depot.synchroniser_evenements(simulation.evenements) == 0
    assert len(depot.evenements_simulation()) == 2


def test_une_panne_pendant_la_copie_du_journal_ne_remonte_pas():
    depot = DepotQuant(URL_MEMOIRE)
    simulation = _simulation_avec_evenements()
    depot.moteur.dispose()
    depot.moteur = None
    assert depot.synchroniser_evenements(simulation.evenements) == 0


def test_un_journal_existant_est_rattrape_en_base_au_demarrage(client, monkeypatch, tmp_path):
    journal = tmp_path / "journal.jsonl"
    simulation = SimulationEnDirect(100_000.0, journal)
    instant = datetime(2026, 9, 13, tzinfo=UTC)
    simulation.enregistrer_decision(Decision(instrument_id="ES", decision="attendre"), 60.0, instant, instant)
    monkeypatch.setenv("DINIKA_JOURNAL_SIMULATION", str(journal))
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_MEMOIRE)
    monkeypatch.setattr(main, "_simulation", None)
    assert client.get("/simulation/performance").status_code == 200
    assert len(client.get("/historique/simulation").json()) == 1
    assert client.get("/historique/resume").json()["evenements_simulation"] == 1


# --- Signal fusionné ----------------------------------------------------------------------------------------


def test_sans_piste_ia_la_decision_est_technique_seule_et_suit_le_signal(client):
    corps = client.get("/simulation/signal-fusionne/ES").json()
    signal = client.get("/signal/ES").json()
    assert corps["mode_fusion"] == "technique_seule"
    assert corps["sentiment"] is None
    assert corps["decision"] == ("entrer" if signal["signal_entree"] else "attendre")
    assert corps["quant"]["taux_reussite_historique"] == signal["taux_reussite_historique"]
    assert corps["quant"]["protocole_backtest"] == signal["protocole_backtest"]
    assert [f["effet"] for f in corps["facteurs"] if f["source"] == "sentiment"] == ["non_disponible"]


@pytest.mark.parametrize(
    ("signal_entree", "decision", "conviction"),
    [(True, "entrer", "moderee"), (False, "attendre", None), (None, "attendre", None)],
)
def test_regle_technique_seule(client, signal_entree, decision, conviction):
    client.get("/signal/ES")
    signal = main._dernier_signal["ES"].model_copy(update={"signal_entree": signal_entree})
    fusion = signal_technique_seule(signal, "Piste IA non connectée")
    assert (fusion.decision, fusion.conviction) == (decision, conviction)
    assert "Piste IA non connectée" in fusion.explication


def test_un_null_du_signal_quantitatif_reste_null(client):
    client.get("/signal/ES")
    signal = main._dernier_signal["ES"].model_copy(update={"niveau_risque": None})
    fusion = signal_technique_seule(signal, "motif")
    assert fusion.quant.niveau_risque is None
    assert "non disponible" in fusion.facteurs[-1].libelle


@respx.mock
def test_le_signal_de_la_piste_ia_est_utilise_tel_quel(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_PISTE_IA, URL_IA + "/")
    respx.get(f"{URL_IA}/signaux/ES").mock(return_value=httpx.Response(200, json=_signal_fusionne_ia()))
    corps = client.get("/simulation/signal-fusionne/ES").json()
    assert (corps["mode_fusion"], corps["conviction"]) == ("complet", "forte")
    assert corps["sentiment"]["label"] == "positif"


@pytest.mark.parametrize(
    ("reponse", "motif"),
    [
        (httpx.Response(503), "indisponible"),
        (httpx.Response(200, json={"decision": "acheter"}), "invalide"),
        (httpx.ConnectError("refus"), "injoignable"),
    ],
)
@respx.mock
def test_une_piste_ia_en_panne_donne_le_mode_degrade(client, monkeypatch, reponse, motif):
    monkeypatch.setenv(VARIABLE_ENV_PISTE_IA, URL_IA)
    route = respx.get(f"{URL_IA}/signaux/ES")
    route.mock(side_effect=reponse) if isinstance(reponse, Exception) else route.mock(return_value=reponse)
    client.get("/signal/ES")
    fusion = lire_signal_fusionne(main._dernier_signal["ES"])
    assert fusion.mode_fusion == "technique_seule"
    assert motif in fusion.explication


@respx.mock
def test_aucun_signal_publie_fait_attendre_meme_sur_un_croisement(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_PISTE_IA, URL_IA)
    respx.get(f"{URL_IA}/signaux/ES").mock(return_value=httpx.Response(404, json={"erreur": "aucun_signal"}))
    client.get("/signal/ES")
    signal = main._dernier_signal["ES"].model_copy(update={"signal_entree": True})
    fusion = lire_signal_fusionne(signal)
    assert (fusion.decision, fusion.conviction) == ("attendre", None)


def test_la_decision_technique_seule_est_tracee_comme_ia_indisponible(client):
    evenement = client.post("/simulation/decision-fusionnee/ES").json()
    details = evenement["details"]
    assert details["source"] == "quant"
    assert details["mode_fusion"] == "technique_seule"
    assert details["signal_id"]
    assert "Piste IA non connectée" in details["justification"]


@respx.mock
def test_une_entree_de_la_piste_ia_devient_un_ordre_simule(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_PISTE_IA, URL_IA)
    respx.get(f"{URL_IA}/signaux/ES").mock(return_value=httpx.Response(200, json=_signal_fusionne_ia()))
    details = client.post("/simulation/decision-fusionnee/ES").json()["details"]
    assert (details["source"], details["ordre_accepte"], details["conviction"]) == ("fusion", True, "forte")
    assert len(client.get("/simulation/performance").json()["ordres_en_attente"]) == 1


def test_le_contrat_refuse_une_decision_inconnue():
    with pytest.raises(ValueError):
        SignalFusionne.model_validate({**_signal_fusionne_ia(), "decision": "vendre"})


# --- Campagne hors-échantillon ------------------------------------------------------------------------------


def test_campagne_hors_echantillon_sur_le_pack_reel(client):
    corps = client.get("/simulation/hors-echantillon/ES", params={"taille": 250}).json()
    assert corps["nb_trades"] == len(corps["journal"]) > 0
    assert len(corps["courbe_capital"]) == corps["nb_trades"] + 1
    assert corps["capital_final"] == corps["journal"][-1]["capital_apres"]
    rendement = corps["capital_final"] / corps["capital_initial"] - 1
    assert corps["rendement"] == pytest.approx(rendement, abs=1e-4)
    assert 0 <= corps["drawdown_max"] < 1
    assert corps["provenance"]["sha256"]
    assert {t["motif_sortie"] for t in corps["journal"]} <= {"stop", "stop_gap", "take_profit"}
    assert "ne préjuge pas" in corps["avertissement"]


def test_campagne_mise_en_cache_et_enregistree_une_seule_fois(client, monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_BASE, URL_MEMOIRE)
    premiere = client.get("/simulation/hors-echantillon/ES").json()
    assert client.get("/simulation/hors-echantillon/ES").json() == premiere
    lignes = client.get("/historique/campagnes/ES").json()
    assert len(lignes) == 1
    assert lignes[0]["nb_trades"] == premiere["nb_trades"]
    assert len(lignes[0]["journal"]) == premiere["nb_trades"]


def test_campagne_taille_impossible(client, monkeypatch):
    assert client.get("/simulation/hors-echantillon/ES", params={"taille": 5}).status_code == 422

    def trop_grande(*_args, **_kwargs):
        raise ValueError("taille_hors_echantillon trop grande")

    monkeypatch.setattr(main, "simuler_paper_trading_hors_echantillon", trop_grande)
    assert client.get("/simulation/hors-echantillon/ES", params={"taille": 2000}).status_code == 422


def test_la_commission_est_deduite_de_la_campagne_comme_dans_d3(client):
    journal = client.get("/simulation/hors-echantillon/ES").json()["journal"]
    config = main.obtenir_config("ES")
    for trade in journal:
        points = trade["prix_sortie"] - trade["prix_entree"] - config.spread_points
        attendu = (points * config.multiplicateur_contrat - config.commission_par_contrat_dollars)
        attendu *= trade["taille_position"]
        assert trade["pnl_dollars"] == pytest.approx(attendu, abs=0.01)


def test_drawdown_de_la_courbe():
    assert main._drawdown_max([100.0, 120.0, 90.0, 130.0]) == pytest.approx(0.25)
    assert main._drawdown_max([100.0]) == 0.0


# --- Tableau de bord D7 -------------------------------------------------------------------------------------


def test_tableau_de_bord_rassemble_les_donnees_et_reste_sous_trois_secondes(client):
    corps = client.get("/dashboard/ES").json()  # le premier appel chauffe l'état
    corps = client.get("/dashboard/ES").json()
    assert corps["duree_calcul_secondes"] < 3.0
    assert "aucune exécution d'ordre réel" in corps["bandeau_avertissement"]
    assert corps["signal"]["instrument_id"] == "ES"
    assert corps["decision"]["mode_fusion"] == "technique_seule"
    assert corps["simulation"]["capital_initial"] > 0
    assert corps["stockage"] == "desactive"
    assert corps["provenance"]["sha256"]
    assert len(corps["bougies"]) == main.NB_BOUGIES_MARCHE
    assert corps["bougies"][-1]["timestamp"] == corps["signal"]["timestamp"]
    assert isinstance(corps["alertes"], list)


def test_tableau_de_bord_instrument_inconnu_ou_synthetique(client, monkeypatch):
    monkeypatch.delenv(main.VARIABLE_ENV_SYNTHETIQUE, raising=False)
    assert client.get("/dashboard/INCONNU").status_code == 404
    assert client.get("/dashboard/GOLD").status_code == 403


def test_tableau_de_bord_erreur_de_donnees(client, monkeypatch):
    def erreur(_instrument_id):
        raise ValueError("Aucune bougie disponible")

    monkeypatch.setattr(main, "_etat_ou_chauffer", erreur)
    assert client.get("/dashboard/ES").status_code == 422
