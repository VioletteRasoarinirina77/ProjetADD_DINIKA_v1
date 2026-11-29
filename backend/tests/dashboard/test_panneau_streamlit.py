"""Test de fumée du panneau D7 exécuté réellement via Streamlit (AppTest)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from integration import source_pack

PANNEAU = str(Path(__file__).parents[2] / "dashboard" / "panel_quant.py")


@pytest.fixture(scope="module")
def application():
    return AppTest.from_file(PANNEAU, default_timeout=120).run()


def test_le_panneau_s_execute_sans_exception(application):
    assert not application.exception


def test_le_bandeau_d_avertissement_est_affiche(application):
    assert any("aucune exécution d'ordre réel" in w.value for w in application.warning)


def test_par_defaut_le_panneau_affiche_le_pack_reel_gele_pour_es(application):
    assert application.selectbox[0].value == "ES"
    assert application.selectbox[1].value.startswith("Pack réel gelé")
    assert any("réelles gelées" in i.value for i in application.info)
    assert not any("SYNTHÉTIQUES" in i.value for i in application.info)


def test_par_defaut_le_capital_propose_pour_es_est_celui_de_d012(application):
    """Ouvert sans réglage, le panneau propose 2 000 000 $ pour ES : au moins un contrat, aucun « 0 »."""
    assert application.number_input[0].value == 2_000_000.0
    assert not any("0 contrat recommandé" in w.value for w in application.warning)


def test_le_panneau_es_reel_explique_pourquoi_la_taille_est_zero():
    """Avec 10 000 $ saisis, 1 contrat ES dépasse le risque autorisé : la taille est 0 et une
    alerte doit l'expliquer avec des chiffres plutôt que d'afficher un « 0 » sans contexte."""
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    application.number_input[0].set_value(10_000.0).run()
    assert not application.exception
    assert any("0 contrat recommandé" in w.value for w in application.warning)


def test_les_alertes_affichent_leur_temps_de_calcul_sous_5_secondes(application):
    lignes = [c.value for c in application.caption if "alerte(s) calculée(s) en" in c.value]
    assert lignes, "aucune légende de chronométrage des alertes trouvée"
    duree = float(lignes[0].split("en ")[1].split(" s")[0])
    assert duree < 5.0


def test_aucune_alerte_de_reconciliation_sans_anomalie_fournie(application):
    """Le panneau de démonstration n'appelle pas encore la réconciliation multi-sources : pas
    d'alerte de ce type tant qu'aucune anomalie ne lui est transmise."""
    assert not any("écart de" in w.value and "%" in w.value for w in application.warning)


def test_le_panneau_annonce_des_donnees_synthetiques_pour_les_fixtures():
    """Sur fixtures : jamais présentées comme réelles."""
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    application.selectbox[1].select("Fixtures synthétiques (démonstration)").run()
    assert not application.exception
    assert any("SYNTHÉTIQUES" in i.value for i in application.info)
    assert not any("réelles gelées" in i.value for i in application.info)


def test_gold_ne_propose_que_les_fixtures_synthetiques():
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    application.selectbox[0].select("GOLD").run()
    assert not application.exception
    assert list(application.selectbox[1].options) == ["Fixtures synthétiques (démonstration)"]


def test_le_drawdown_affiche_reste_un_pourcentage_vraisemblable(application):
    """Régression : l'ancien calcul affichait des drawdowns de plusieurs milliers de %."""
    valeurs = [m.value for m in application.metric if m.label == "Drawdown max"]
    assert valeurs, "métrique « Drawdown max » absente du panneau"
    assert all(v == "N/A" or float(v.rstrip("%")) <= 100.0 for v in valeurs)


def test_le_panneau_fonctionne_pour_chaque_instrument():
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    for instrument in application.selectbox[0].options:
        application.selectbox[0].select(instrument).run()
        assert not application.exception, f"exception pour {instrument}"


def test_le_panneau_affiche_les_champs_du_contrat_v1_1(application):
    """D-030 : signal d'entrée et niveau de risque visibles, avec les mêmes valeurs que le moteur."""
    valeurs = {m.label: m.value for m in application.metric}
    assert valeurs.get("Signal d'entrée") in {"Oui", "Non", "N/A"}
    assert valeurs.get("Niveau de risque") in {"Faible", "Modéré", "Élevé", "N/A"}


def test_la_bulle_du_drawdown_suit_la_decision_d009(application):
    aides = [m.help for m in application.metric if m.label == "Drawdown max"]
    assert aides and "dollars" in aides[0] and "100 % investi" not in aides[0]


def test_la_synthese_est_mise_en_cache_et_s_affiche_sous_3_secondes(application):
    """Streamlit réexécute le script à chaque action : la synthèse déjà calculée doit venir du cache."""
    application.run()  # même réglage : relecture du cache
    lignes = [c.value for c in application.caption if c.value.startswith("Synthèse affichée en")]
    assert lignes, "légende de chronométrage de la synthèse absente"
    assert float(lignes[0].split("en ")[1].split(" s")[0]) < 3.0


def test_d8_sans_trade_affiche_un_message_explicite_et_non_une_courbe_plate(application):
    if any("Aucun trade complet" in i.value for i in application.info):
        assert not any(m.label == "Capital final" for m in application.metric)


def test_d8_propose_60_250_et_500_bougies_sur_le_pack_es(application):
    reglage = [s for s in application.select_slider if s.label.startswith("Période simulée par D8")]
    assert reglage
    assert list(reglage[0].options) == ["60 bougies", "250 bougies (≈ 1 an)", "500 bougies (≈ 2 ans)"]
    assert reglage[0].value == 60


def test_d8_sur_500_bougies_affiche_des_trades_et_signale_le_recouvrement():
    """Sur ~2 ans, D8 produit des trades sur le pack ES (9 lors de la mesure JT-017) : courbe et journal
    s'affichent, et la légende dit que la période recouvre celle du backtest D7."""
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    reglage = [s for s in application.select_slider if s.label.startswith("Période simulée par D8")][0]
    reglage.set_value(500).run()
    assert not application.exception
    assert any(m.label == "Capital final" for m in application.metric)
    assert any("recouvre en partie" in c.value for c in application.caption)


def test_d8_ne_propose_que_60_bougies_sur_les_fixtures_courtes():
    """300 bougies synthétiques : 250 ou 500 laisseraient trop peu de données pour calibrer."""
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    application.selectbox[1].select("Fixtures synthétiques (démonstration)").run()
    reglage = [s for s in application.select_slider if s.label.startswith("Période simulée par D8")][0]
    assert list(reglage.options) == ["60 bougies"]


# ---------------------------------------------------------------------------
# Historique court : message explicite au lieu d'un plantage (JT-022). Sur le pack, la synthèse demande
# 60 bougies réservées à D8 + une fenêtre 250/60 = 370 bougies (D-034)
# ---------------------------------------------------------------------------


def _panneau_avec_les_dernieres_bougies(monkeypatch, nb_bougies):
    """Lance le panneau avec le pack ES réduit en mémoire à ses `nb_bougies` dernières bougies."""
    vraie_fonction = source_pack.charger_bougies_pack
    monkeypatch.setattr(source_pack, "charger_bougies_pack", lambda iid: vraie_fonction(iid)[-nb_bougies:])
    return AppTest.from_file(PANNEAU, default_timeout=120).run()


def test_moins_de_120_bougies_affiche_des_messages_au_lieu_de_planter(monkeypatch):
    application = _panneau_avec_les_dernieres_bougies(monkeypatch, 100)
    assert not application.exception
    assert any("aucune exécution d'ordre réel" in w.value for w in application.warning)  # bandeau conservé
    assert any("Historique trop court" in e.value for e in application.error)
    assert any("Paper-trading D8 indisponible" in w.value for w in application.warning)
    assert not [s for s in application.select_slider if s.label.startswith("Période simulée par D8")]
    assert any(m.label == "Trades exécutés" for m in application.metric)  # vue portefeuille toujours là


def test_entre_120_et_369_bougies_seul_le_panneau_risque_est_remplace(monkeypatch):
    application = _panneau_avec_les_dernieres_bougies(monkeypatch, 369)
    assert not application.exception
    assert any("Historique trop court" in e.value for e in application.error)
    reglage = [s for s in application.select_slider if s.label.startswith("Période simulée par D8")]
    assert reglage and list(reglage[0].options) == ["60 bougies"]
    # La légende D8 ne renvoie pas à un backtest qui n'est pas affiché
    legendes_d8 = [c.value for c in application.caption if c.value.startswith("Zone hors-échantillon")]
    assert legendes_d8
    assert not any("affiché plus haut" in legende for legende in legendes_d8)


def test_a_partir_de_370_bougies_le_panneau_est_inchange(monkeypatch):
    application = _panneau_avec_les_dernieres_bougies(monkeypatch, 370)
    assert not application.exception
    assert not any("Historique trop court" in e.value for e in application.error)
    assert not any("D8 indisponible" in w.value for w in application.warning)
    assert any(m.label == "Sharpe" for m in application.metric)
    mention = "n'ont pas servi au backtest walk-forward affiché plus haut"
    assert any(mention in c.value for c in application.caption)



def test_le_cache_est_invalide_quand_une_bougie_utilisee_change(monkeypatch):
    """Une bougie modifiée au milieu de la série (même longueur, mêmes dates extrêmes, même dernier Close)
    doit relancer le calcul : l'ancienne clé ne voyait pas ce changement (JT-022)."""
    import dashboard.synthese as synthese

    appels = []
    vraie_synthese = synthese.construire_synthese_panneau_risque

    def synthese_comptee(*args, **kwargs):
        appels.append(1)
        return vraie_synthese(*args, **kwargs)

    monkeypatch.setattr(synthese, "construire_synthese_panneau_risque", synthese_comptee)
    serie = source_pack.charger_bougies_pack("ES")[-700:]  # longueur propre à ce test : pas de cache existant
    milieu = serie[350]
    modifiee = list(serie)
    nouveau_close = milieu.low if milieu.close != milieu.low else milieu.high
    modifiee[350] = milieu.model_copy(update={"close": nouveau_close})
    actuelle = {"serie": serie}
    monkeypatch.setattr(source_pack, "charger_bougies_pack", lambda iid: actuelle["serie"])

    AppTest.from_file(PANNEAU, default_timeout=120).run()
    apres_premier_calcul = len(appels)
    AppTest.from_file(PANNEAU, default_timeout=120).run()
    assert len(appels) == apres_premier_calcul, "mêmes données : le résultat doit venir du cache"

    actuelle["serie"] = modifiee
    application = AppTest.from_file(PANNEAU, default_timeout=120).run()
    assert not application.exception
    assert len(appels) == apres_premier_calcul + 1, "bougie utilisée modifiée : le calcul doit être relancé"
