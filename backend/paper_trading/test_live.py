"""Paper-trading en direct (D8) : décisions, exécution à la bougie d'après, journal persistant."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from config.instruments import obtenir_config
from contracts.schemas import Bougie
from integration.source_pack import charger_bougies_pack
from paper_trading.live import Decision, SimulationEnDirect, journal_json
from paper_trading.simulator import simuler_hors_echantillon_instruments
from risk.position_sizing import calculer_risque

CAPITAL = 2_000_000.0
ATR = 10.0
J0 = datetime(2026, 10, 1, tzinfo=UTC)


def _bougie(jour: int, o: float, h: float, low: float, c: float, instrument: str = "ES") -> Bougie:
    return Bougie(
        instrument_id=instrument,
        source="test",
        timeframe="1D",
        timestamp=J0 + timedelta(days=jour),
        open=o,
        high=h,
        low=low,
        close=c,
        volume=1000.0,
    )


def _entrer(sim, jour=0, instrument="ES", atr=ATR, source="quant"):
    return sim.enregistrer_decision(
        Decision(instrument_id=instrument, decision="entrer", source=source), atr, J0 + timedelta(days=jour)
    )


def _pnl_attendu(prix_entree, prix_sortie, taille, instrument="ES"):
    c = obtenir_config(instrument)
    return (
        prix_sortie - prix_entree - c.spread_points
    ) * c.multiplicateur_contrat * taille - c.commission_par_contrat_dollars * taille


def test_une_decision_attendre_est_tracee_sans_ordre():
    sim = SimulationEnDirect(CAPITAL)
    e = sim.enregistrer_decision(Decision(instrument_id="ES", decision="attendre"), ATR, J0)
    assert e.type == "decision" and e.details["ordre_accepte"] is False
    assert sim.performance().ordres_en_attente == []


def test_l_ordre_est_execute_a_l_open_de_la_bougie_d_apres_jamais_avant():
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim, jour=0)
    assert sim.traiter_bougie(_bougie(0, 5000, 5005, 4995, 5001)) == []  # bougie de la décision : rien
    evenements = sim.traiter_bougie(_bougie(1, 5010, 5015, 5005, 5012))
    assert [e.type for e in evenements] == ["entree"]
    attendu = calculer_risque(5010, ATR, "ES", CAPITAL)
    entree = evenements[0].details
    assert entree["prix_entree"] == 5010
    assert (entree["stop_loss"], entree["take_profit"], entree["taille"]) == (
        attendu.stop_loss,
        attendu.take_profit,
        attendu.taille_position_recommandee,
    )
    assert sim.performance().positions_ouvertes[0]["instrument_id"] == "ES"


def test_le_stop_touche_sur_la_bougie_d_entree_ferme_le_trade_le_jour_meme():
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim)
    stop = calculer_risque(5000, ATR, "ES", CAPITAL).stop_loss
    evenements = sim.traiter_bougie(_bougie(1, 5000, 5002, stop - 1, stop))
    assert [e.type for e in evenements] == ["entree", "sortie"]
    sortie = evenements[1].details
    taille = evenements[0].details["taille"]
    assert sortie["motif_sortie"] == "stop" and sortie["prix_sortie"] == pytest.approx(stop)
    assert sortie["pnl_dollars"] == pytest.approx(
        _pnl_attendu(5000, stop, taille), abs=0.01
    )  # commission comprise
    perf = sim.performance()
    assert perf.nb_trades == 1 and perf.taux_reussite == 0.0
    assert perf.capital == pytest.approx(CAPITAL + sortie["pnl_dollars"], abs=0.01)


def test_take_profit_puis_gap_sous_le_stop_sortent_selon_les_regles_de_d3():
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim)
    sim.traiter_bougie(_bougie(1, 5000, 5005, 4995, 5001))
    tp = sim.performance().positions_ouvertes[0]["take_profit"]
    gain = sim.traiter_bougie(_bougie(2, 5010, tp + 5, 5005, tp))
    assert gain[0].details["motif_sortie"] == "take_profit" and gain[0].details[
        "prix_sortie"
    ] == pytest.approx(tp)

    _entrer(sim, jour=2)
    sim.traiter_bougie(_bougie(3, 5000, 5005, 4995, 5001))
    stop = sim.performance().positions_ouvertes[0]["stop_loss"]
    gap = sim.traiter_bougie(_bougie(4, stop - 20, stop - 10, stop - 30, stop - 15))
    assert gap[0].details["motif_sortie"] == "stop_gap" and gap[0].details["prix_sortie"] == pytest.approx(
        stop - 20
    )
    assert sim.performance().taux_reussite == 0.5


@pytest.mark.parametrize(
    ("preparation", "motif"),
    [
        ("position", "position_deja_ouverte"),
        ("ordre", "ordre_deja_en_attente"),
        ("atr", "atr_indisponible"),
    ],
)
def test_une_entree_irrecevable_est_ignoree_avec_son_motif(preparation, motif):
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim)
    if preparation == "position":
        sim.traiter_bougie(_bougie(1, 5000, 5005, 4995, 5001))
    atr = None if preparation == "atr" else ATR
    if preparation == "atr":
        sim = SimulationEnDirect(CAPITAL)
    _entrer(sim, jour=1, atr=atr)
    assert sim.journal()[-1].type == "ordre_ignore"
    assert sim.journal()[-1].details["motif"] == motif


def test_le_coupe_circuit_de_perte_globale_bloque_les_nouvelles_entrees(monkeypatch):
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim)
    stop = calculer_risque(5000, ATR, "ES", CAPITAL).stop_loss
    sim.traiter_bougie(_bougie(1, 5000, 5002, stop - 1, stop))  # une perte
    monkeypatch.setattr(obtenir_config("ES").risque, "perte_max_globale_pourcentage", 0.01)
    _entrer(sim, jour=1)
    assert sim.journal()[-1].details["motif"] == "coupe_circuit_perte_globale"


def test_taille_nulle_et_plafond_du_portefeuille_annulent_l_ordre():
    petit = SimulationEnDirect(1_000.0)
    _entrer(petit)
    e = petit.traiter_bougie(_bougie(1, 5000, 5005, 4995, 5001))[0]
    assert (e.type, e.details["motif"]) == ("ordre_ignore", "taille_nulle")
    assert petit.performance().ordres_en_attente == []

    serre = SimulationEnDirect(CAPITAL, plafond_exposition_ratio=0.01)
    _entrer(serre)
    e = serre.traiter_bougie(_bougie(1, 5000, 5005, 4995, 5001))[0]
    assert e.details["motif"] == "plafond_exposition_portefeuille"


def test_le_journal_persistant_restaure_capital_positions_et_ordres(tmp_path):
    chemin = tmp_path / "journal.jsonl"
    sim = SimulationEnDirect(CAPITAL, chemin)
    _entrer(sim)
    stop = calculer_risque(5000, ATR, "ES", CAPITAL).stop_loss
    sim.traiter_bougie(_bougie(1, 5000, 5002, stop - 1, stop))
    _entrer(sim, jour=1)
    sim.traiter_bougie(_bougie(2, 5000, 5005, 4995, 5001))
    _entrer(sim, jour=2, instrument="GOLD")

    relue = SimulationEnDirect(CAPITAL, chemin)
    assert relue.performance() == sim.performance()
    lignes = [json.loads(x) for x in Path(chemin).read_text(encoding="utf-8").splitlines()]
    assert len(lignes) == len(sim.journal())
    assert all(datetime.fromisoformat(ligne["horodatage"].replace("Z", "+00:00")).tzinfo for ligne in lignes)


def test_journal_filtre_par_instrument_et_limite():
    sim = SimulationEnDirect(CAPITAL)
    _entrer(sim)
    _entrer(sim, instrument="GOLD")
    assert {e.instrument_id for e in sim.journal("GOLD")} == {"GOLD"}
    assert len(sim.journal(limite=1)) == 1
    assert journal_json(sim.journal())[0]["type"] == "decision"


def test_un_capital_nul_est_refuse():
    with pytest.raises(ValueError):
        SimulationEnDirect(0)


def test_validation_hors_echantillon_sur_deux_instruments():
    """Critère D8 : au moins deux instruments, chacun calibré sur sa seule zone de validation."""
    import json as j

    gold = [
        Bougie(**b)
        for b in j.loads(
            (Path(__file__).parents[1] / "fixtures" / "backtest" / "bougies_gold_300h.json").read_text(
                encoding="utf-8"
            )
        )
    ]
    resultats = simuler_hors_echantillon_instruments(
        {"ES": charger_bougies_pack("ES"), "GOLD": gold},
        taille_hors_echantillon=60,
        capitaux={"GOLD": 1_000_000.0},
    )
    assert set(resultats) == {"ES", "GOLD"}
    assert resultats["ES"].capital_initial == 2_000_000.0 and resultats["GOLD"].capital_initial == 1_000_000.0
    assert all(r.debut_zone_hors_echantillon is not None for r in resultats.values())
    with pytest.raises(ValueError):
        simuler_hors_echantillon_instruments({})
