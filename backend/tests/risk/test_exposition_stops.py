"""Tests D4 : plafond d'exposition (risk/exposure.py) et niveaux SL/TP (risk/stops.py)."""

import pytest

from config.instruments import obtenir_config
from risk.exposure import limiter_position_par_exposition
from risk.position_sizing import calculer_risque
from risk.stops import calculer_niveaux

# ---------------------------------------------------------------------------
# Plafond d'exposition
# ---------------------------------------------------------------------------


def test_sans_plafond_la_taille_est_inchangee():
    taille, plafond, limitee = limiter_position_par_exposition(3, 2400.0, 100.0, 500_000.0, None)

    assert (taille, plafond, limitee) == (3, None, False)


def test_plafond_reduit_la_taille():
    # plafond = 50 % de 500 000 = 250 000 ; un contrat vaut 240 000 -> 1 contrat max
    taille, plafond, limitee = limiter_position_par_exposition(2, 2400.0, 100.0, 500_000.0, 50.0)

    assert taille == 1
    assert plafond == 250_000.0
    assert limitee is True


def test_plafond_non_atteint_ne_change_rien():
    taille, plafond, limitee = limiter_position_par_exposition(1, 2400.0, 100.0, 500_000.0, 90.0)

    assert taille == 1
    assert plafond == 450_000.0
    assert limitee is False


def test_plafond_inferieur_a_un_contrat_donne_taille_nulle():
    taille, _, limitee = limiter_position_par_exposition(2, 2400.0, 100.0, 500_000.0, 10.0)

    assert taille == 0
    assert limitee is True


def test_valeur_de_contrat_invalide_donne_taille_nulle():
    taille, _, limitee = limiter_position_par_exposition(2, 0.0, 100.0, 500_000.0, 50.0)

    assert taille == 0
    assert limitee is True


def test_calculer_risque_applique_le_plafond_de_la_configuration(monkeypatch):
    risque_config = obtenir_config("GOLD").risque
    monkeypatch.setattr(risque_config, "exposition_max_pourcentage_capital", 50.0)

    resultat = calculer_risque(2400.0, 10.0, "GOLD", 500_000.0)

    assert resultat.taille_position_recommandee == 1
    assert resultat.exposition_limitee is True
    assert resultat.exposition_max_dollars == 250_000.0
    assert resultat.exposition_notionnelle <= 250_000.0


# ---------------------------------------------------------------------------
# Niveaux stop-loss / take-profit
# ---------------------------------------------------------------------------


def test_niveaux_stop_et_objectif():
    distance, stop_loss, take_profit = calculer_niveaux(2400.0, 10.0, 2.0, 2.0)

    assert distance == 20.0
    assert stop_loss == 2380.0
    assert take_profit == 2440.0


def test_stop_plus_loin_quand_l_atr_augmente():
    _, stop_calme, _ = calculer_niveaux(2400.0, 5.0, 2.0, 2.0)
    _, stop_volatil, _ = calculer_niveaux(2400.0, 15.0, 2.0, 2.0)

    assert stop_volatil < stop_calme


@pytest.mark.parametrize(
    "prix, atr, k, ratio",
    [
        (0.0, 10.0, 2.0, 2.0),
        (-5.0, 10.0, 2.0, 2.0),
        (2400.0, 0.0, 2.0, 2.0),
        (2400.0, 10.0, 0.0, 2.0),
        (2400.0, 10.0, 2.0, 0.0),
    ],
)
def test_niveaux_refusent_les_valeurs_invalides(prix, atr, k, ratio):
    with pytest.raises(ValueError):
        calculer_niveaux(prix, atr, k, ratio)


# ---------------------------------------------------------------------------
# Arrondi au tick (D-045)
# ---------------------------------------------------------------------------


def test_la_distance_du_stop_est_arrondie_au_tick_superieur():
    # 2,5 x 61,6454 = 154,1135 points -> 617 ticks de 0,25 = 154,25 (jamais 154,00 : risque sous-estimé)
    distance, stop_loss, take_profit = calculer_niveaux(7609.25, 61.6454, 2.5, 2.0, taille_tick=0.25)
    assert distance == 154.25
    assert stop_loss == 7455.0
    assert take_profit == 7917.75


def test_une_distance_deja_sur_le_tick_n_est_pas_agrandie():
    # 2 x 0,25 doit rester 2 ticks malgré l'arrondi binaire
    distance, _, _ = calculer_niveaux(5000.0, 0.25, 2.0, 2.0, taille_tick=0.25)
    assert distance == 0.5


def test_le_tick_refuse_une_valeur_nulle():
    with pytest.raises(ValueError):
        calculer_niveaux(5000.0, 10.0, 2.0, 2.0, taille_tick=0.0)


def test_les_niveaux_es_tombent_sur_le_tick_et_le_risque_reste_sous_la_limite():
    config = obtenir_config("ES")
    assert config.taille_tick == 0.25
    risque = calculer_risque(7609.25, 61.6454, "ES", 2_000_000.0)
    for niveau in (risque.stop_loss, risque.take_profit):
        assert (niveau / 0.25) == round(niveau / 0.25)
    assert risque.risque_par_contrat == 154.25 * config.multiplicateur_contrat
    assert risque.taille_position_recommandee * risque.risque_par_contrat <= 0.01 * 2_000_000.0
