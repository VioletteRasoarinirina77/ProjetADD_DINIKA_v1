"""Tests de l'analyse de sensibilité aux jours de roll (DA3, JT-033)."""

import pytest

from scripts import analyse_sensibilite_roll as analyse
from scripts.generer_rapport_backtest import PACK_PAR_DEFAUT

COURT = {"configurations": [(120, 40)], "dernieres_bougies": 600}


@pytest.fixture(scope="module")
def series():
    return analyse.charger_series(PACK_PAR_DEFAUT, "ES")


def test_le_pack_es_contient_58_changements_de_contrat(series):
    _, _, jours_roll = series
    assert len(jours_roll) == 58


def test_la_serie_brute_divise_chaque_prix_par_le_facteur(series):
    ajustees, brutes, _ = series
    assert len(brutes) == len(ajustees)
    # 13/03/2012 (exemple de la Piste Data) : +2,56 % sur la série ajustée, +1,22 % sur les prix bruts.
    i = next(k for k, b in enumerate(ajustees) if b.timestamp.date().isoformat() == "2012-03-13")
    assert ajustees[i].close / ajustees[i - 1].close - 1 == pytest.approx(0.0256, abs=5e-4)
    assert brutes[i].close / brutes[i - 1].close - 1 == pytest.approx(0.0122, abs=5e-4)
    # Diviser par un facteur positif garde l'ordre des prix de chaque bougie.
    assert all(b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high for b in brutes)


def test_l_analyse_compare_les_deux_series_sans_rien_promettre():
    texte = analyse.generer_analyse(**COURT)
    assert "| ajustée v1.0 | 120/40 |" in texte
    assert "| brute | 120/40 |" in texte
    assert "Aucun de ces résultats n'est une promesse de gain" in texte


def test_main_ecrit_l_analyse_sur_disque(tmp_path, monkeypatch):
    destination = tmp_path / "analyse.md"
    monkeypatch.setattr(analyse, "SORTIE_PAR_DEFAUT", destination)
    monkeypatch.setattr(analyse, "generer_analyse", lambda pack: "# Analyse")
    analyse.main()
    assert destination.read_text(encoding="utf-8") == "# Analyse"
