"""La grille de calibration D3 vient de la configuration de l'instrument (point d'audit A4)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from backtest.walk_forward import CANDIDATS_MULTIPLICATEUR_ATR, calibrer_multiplicateur_atr
from config.instruments import ParametresRisque, obtenir_config
from contracts.schemas import Bougie
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from strategy.rules import ajouter_signaux

FIXTURES_DIR = Path(__file__).parents[2] / "fixtures"


def test_la_grille_par_defaut_est_inchangee():
    assert ParametresRisque().candidats_multiplicateur_atr == [1.5, 2.0, 2.5, 3.0]
    assert CANDIDATS_MULTIPLICATEUR_ATR == (1.5, 2.0, 2.5, 3.0)
    assert obtenir_config("ES").risque.candidats_multiplicateur_atr == [1.5, 2.0, 2.5, 3.0]


@pytest.mark.parametrize("grille", [[], [2.0, 0.0], [-1.0]])
def test_une_grille_vide_ou_non_positive_est_refusee(grille):
    with pytest.raises(ValidationError):
        ParametresRisque(candidats_multiplicateur_atr=grille)


def test_la_calibration_lit_la_grille_de_l_instrument(monkeypatch):
    with open(FIXTURES_DIR / "backtest" / "bougies_gold_300h.json", encoding="utf-8") as fichier:
        bougies = [Bougie(**donnee) for donnee in json.load(fichier)]
    train = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), "GOLD"))

    monkeypatch.setattr(obtenir_config("GOLD").risque, "candidats_multiplicateur_atr", [3.0])
    assert calibrer_multiplicateur_atr(train, "GOLD", 1_000_000.0) == 3.0
