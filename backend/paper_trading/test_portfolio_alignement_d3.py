"""Alignement de paper_trading/portfolio.py sur le moteur D3 (décisions D-017, D-020, D-022).

Avant cet alignement, le portefeuille :
- ne testait pas la bougie d'entrée contre le stop / le take-profit (D-020) ;
- sortait toujours au prix du stop, même en cas de gap baissier (D-017) ;
- pouvait rouvrir une position à l'Open de la bougie pendant laquelle la précédente
  se fermait (D-022) : sur le PACK ES, 80 trades au lieu de 79 et +180 463 $ de capital final.

Principe de ces tests : aucune valeur de stop ou de take-profit n'est écrite en dur. Elles sont
calculées par `calculer_risque` (D4) à partir de la configuration de l'instrument, et la preuve
principale est une ÉQUIVALENCE : pour un seul instrument, le portefeuille doit reproduire
exactement les trades de `simuler_trades` (D3).
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from backtest.simulator import simuler_trades
from config.instruments import obtenir_config
from contracts.schemas import Bougie
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import PackDataRepository
from paper_trading.portfolio import prix_de_sortie, simuler_portefeuille
from risk.position_sizing import calculer_risque
from strategy.rules import ajouter_signaux

# --- Données d'entrée des scénarios synthétiques --------------------------------------------------
INSTRUMENT = "ES"
CAPITAL = 2_000_000.0
PRIX_DEPART = 5000.0
NB_BOUGIES = 40
INDEX_SIGNAL = 20          # le croisement haussier se produit sur cette bougie
INDEX_ENTREE = INDEX_SIGNAL + 1  # entrée à l'Open de la bougie suivante
# Ces scénarios testent les SORTIES : le plafond d'exposition (testé ailleurs) est rendu non contraignant.
PLAFOND_NON_CONTRAIGNANT = 1_000.0
PACK = Path(__file__).parents[1] / "fixtures" / "integration" / "pack_es_v1"


def _bougie(i: int, ouverture: float, haut: float, bas: float, cloture: float) -> Bougie:
    return Bougie(
        instrument_id=INSTRUMENT,
        source="databento",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i),
        timeframe="1D",
        open=ouverture,
        high=max(haut, ouverture, cloture),
        low=min(bas, ouverture, cloture),
        close=cloture,
        volume=1000.0,
        open_interest=None,
    )


def _cloture_de_base(i: int) -> float:
    """Série plate puis un croisement net de la SMA20 à la bougie INDEX_SIGNAL."""
    if i < INDEX_SIGNAL - 1:
        return PRIX_DEPART - 1
    if i == INDEX_SIGNAL - 1:
        return PRIX_DEPART - 2
    if i == INDEX_SIGNAL:
        return PRIX_DEPART + 2
    return PRIX_DEPART + 2 + (i - INDEX_SIGNAL) * 0.5


def _serie(surcharges: dict[int, tuple[float, float, float, float]] | None = None) -> list[Bougie]:
    """Série de base ; `surcharges[i] = (open, high, low, close)` remplace la bougie i."""
    surcharges = surcharges or {}
    bougies = []
    for i in range(NB_BOUGIES):
        c = _cloture_de_base(i)
        o, h, b, cl = surcharges.get(i, (c, c + 2, c - 2, c))
        bougies.append(_bougie(i, o, h, b, cl))
    return bougies


def _niveaux():
    """(open d'entrée, stop, take-profit) calculés par D4 pour la série de base."""
    base = _serie()
    df = ajouter_indicateurs(bougies_vers_dataframe(base), INSTRUMENT)
    atr_signal = float(df["atr_14"].iloc[INDEX_SIGNAL])
    open_entree = base[INDEX_ENTREE].open
    risque = calculer_risque(open_entree, atr_signal, INSTRUMENT, CAPITAL)
    return open_entree, risque.stop_loss, risque.take_profit


OPEN_ENTREE, STOP, TP = _niveaux()


def _simuler(surcharges):
    return simuler_portefeuille(
        {INSTRUMENT: _serie(surcharges)},
        capital_initial=CAPITAL,
        plafond_exposition_ratio=PLAFOND_NON_CONTRAIGNANT,
    )


# =========================== capital obligatoire (option C) ====================================

def test_le_capital_initial_est_obligatoire():
    # Un appel qui oublie le capital doit échouer, pas simuler en silence 10 000 $ (0 contrat sur ES).
    with pytest.raises(TypeError):
        simuler_portefeuille({INSTRUMENT: _serie()})  # type: ignore[call-arg]


# =========================== règles de sortie (fonction pure) ==================================

@pytest.mark.parametrize(
    ("ouverture", "haut", "bas", "attendu"),
    [
        (100.0, 105.0, 95.0, None),     # aucun niveau touché
        (100.0, 105.0, 90.0, 90.0),     # stop touché : prix du stop
        (100.0, 120.0, 95.0, 120.0),    # take-profit touché : prix du take-profit
        (100.0, 120.0, 90.0, 90.0),     # les deux touchés : stop prioritaire
        (85.0, 88.0, 80.0, 85.0),       # gap baissier : sortie à l'Open, pas au stop
        (125.0, 130.0, 118.0, 120.0),   # gap haussier : sortie AU take-profit, pas à l'Open
    ],
)
def test_prix_de_sortie_suit_les_regles_de_d3(ouverture, haut, bas, attendu):
    stop, take_profit = 90.0, 120.0
    assert prix_de_sortie(ouverture, haut, bas, stop, take_profit) == attendu


def test_stop_exactement_egal_au_plus_bas_est_touche():
    assert prix_de_sortie(100.0, 105.0, 90.0, 90.0, 120.0) == 90.0


# =========================== bougie d'entrée (D-020) ===========================================

def test_stop_touche_sur_la_bougie_d_entree_ferme_le_trade_le_jour_meme():
    surcharge = {INDEX_ENTREE: (OPEN_ENTREE, OPEN_ENTREE, STOP - 1.0, OPEN_ENTREE)}
    resultat = _simuler(surcharge)
    assert len(resultat.trades) == 1
    trade = resultat.trades[0]
    assert trade.entree_ts == trade.sortie_ts
    assert trade.prix_sortie == STOP
    assert trade.pnl_dollars < 0


def test_take_profit_touche_sur_la_bougie_d_entree_ferme_le_trade_le_jour_meme():
    surcharge = {INDEX_ENTREE: (OPEN_ENTREE, TP + 1.0, OPEN_ENTREE, OPEN_ENTREE)}
    trade = _simuler(surcharge).trades[0]
    assert trade.entree_ts == trade.sortie_ts
    assert trade.prix_sortie == TP
    assert trade.pnl_dollars > 0


def test_stop_et_take_profit_touches_sur_la_bougie_d_entree_le_stop_est_prioritaire():
    surcharge = {INDEX_ENTREE: (OPEN_ENTREE, TP + 1.0, STOP - 1.0, OPEN_ENTREE)}
    trade = _simuler(surcharge).trades[0]
    assert trade.prix_sortie == STOP


# =========================== gap (D-017) =======================================================

def test_gap_baissier_apres_l_entree_sort_a_l_open_et_non_au_prix_du_stop():
    open_gap = STOP - 10.0
    surcharge = {INDEX_ENTREE + 1: (open_gap, open_gap + 2.0, open_gap - 5.0, open_gap)}
    trade = _simuler(surcharge).trades[0]
    assert trade.entree_ts != trade.sortie_ts
    assert trade.prix_sortie == open_gap
    assert trade.prix_sortie < STOP


def test_gap_haussier_apres_l_entree_sort_au_prix_du_take_profit():
    open_gap = TP + 10.0
    surcharge = {INDEX_ENTREE + 1: (open_gap, open_gap + 5.0, open_gap - 1.0, open_gap)}
    trade = _simuler(surcharge).trades[0]
    assert trade.prix_sortie == TP


# =========================== équivalence avec D3 sur le PACK ES ================================

def test_portefeuille_es_seul_reproduit_exactement_les_trades_de_d3_sur_le_pack():
    """Preuve d'alignement : mêmes dates, mêmes prix, mêmes PnL, même capital final.

    Un seul instrument, plafond d'exposition non atteint : le portefeuille ne doit plus se
    distinguer du moteur D3. Aucun résultat n'est figé : les deux sont recalculés depuis le PACK.
    """
    bougies = PackDataRepository(PACK).candles_validees(INSTRUMENT)
    k = obtenir_config(INSTRUMENT).risque.multiplicateur_atr_stop

    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), INSTRUMENT))
    trades_d3 = simuler_trades(df, INSTRUMENT, CAPITAL, k)
    portefeuille = simuler_portefeuille({INSTRUMENT: bougies}, capital_initial=CAPITAL)

    assert portefeuille.trades_rejetes == [], "le plafond ne doit pas intervenir sur un seul instrument"
    assert len(portefeuille.trades) == len(trades_d3)
    for p, d in zip(portefeuille.trades, trades_d3, strict=True):
        assert p.entree_ts == d["entree_ts"]
        assert p.sortie_ts == d["sortie_ts"]
        assert p.prix_entree == pytest.approx(d["prix_entree"])
        assert p.prix_sortie == pytest.approx(d["prix_sortie"])
        assert p.taille_position == d["taille"]
        assert p.pnl_dollars == pytest.approx(d["pnl_dollars"], abs=0.01)  # le portefeuille arrondit à 0,01 $

    capital_d3 = CAPITAL + sum(d["pnl_dollars"] for d in trades_d3)
    assert portefeuille.capital_final == pytest.approx(capital_d3, abs=1.0)


def test_portefeuille_et_d3_restent_identiques_quand_le_coupe_circuit_se_declenche(monkeypatch):
    """D-028 / D-034 : à 2 % (sous le drawdown réel d'ES), le coupe-circuit bloque des entrées.
    Le portefeuille doit bloquer EXACTEMENT les mêmes que D3, commission comprise."""
    risque = obtenir_config(INSTRUMENT).risque
    monkeypatch.setattr(risque, "perte_max_globale_pourcentage", 2.0)
    bougies = PackDataRepository(PACK).candles_validees(INSTRUMENT)
    k = risque.multiplicateur_atr_stop

    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), INSTRUMENT))
    trades_d3 = simuler_trades(df, INSTRUMENT, CAPITAL, k)
    monkeypatch.setattr(risque, "perte_max_globale_pourcentage", None)
    sans_coupe_circuit = simuler_trades(df, INSTRUMENT, CAPITAL, k)
    monkeypatch.setattr(risque, "perte_max_globale_pourcentage", 2.0)
    portefeuille = simuler_portefeuille({INSTRUMENT: bougies}, capital_initial=CAPITAL)

    assert len(trades_d3) < len(sans_coupe_circuit), "le coupe-circuit doit réellement bloquer des entrées"
    assert [(p.entree_ts, p.sortie_ts, p.taille_position) for p in portefeuille.trades] == [
        (d["entree_ts"], d["sortie_ts"], d["taille"]) for d in trades_d3
    ]
    capital_d3 = CAPITAL + sum(d["pnl_dollars"] for d in trades_d3)
    assert portefeuille.capital_final == pytest.approx(capital_d3, abs=1.0)
