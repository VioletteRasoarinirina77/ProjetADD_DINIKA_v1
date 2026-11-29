"""Gestion du stop-loss / take-profit sur la BOUGIE D'ENTRÉE (correction D-020).

Problème corrigé : avant D-020, `simuler_trades` ne testait pas la bougie t+1 de l'entrée. Un stop
touché le jour même de l'achat n'était détecté qu'à partir de t+2 (biais favorable au backtest).

Principe de ces tests : AUCUNE valeur de stop, de take-profit ou de taille n'est écrite en dur.
Ils sont tous calculés par `calculer_risque` (module D4) à partir de la configuration de
l'instrument. Si la configuration change (ratio risque/gain, pourcentage de risque, coût...), les
valeurs attendues suivent automatiquement et les tests restent valides.

Seules les « données d'entrée » du scénario sont choisies ici : prix d'ouverture, ATR, capital, k.
"""

from pathlib import Path

import pandas as pd
import pytest

from backtest.equity import courbe_equity
from backtest.simulator import simuler_trades
from config.instruments import obtenir_config
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from integration.pack_repository import PackDataRepository
from risk.position_sizing import calculer_risque
from strategy.rules import ajouter_signaux

# --- Données d'entrée du scénario (modifiables sans casser les tests) ------------------------
INSTRUMENT = "ES"
CAPITAL = 2_000_000.0   # capital virtuel passé EXPLICITEMENT au simulateur
K = 2.0                 # multiplicateur ATR du stop passé EXPLICITEMENT au simulateur
OPEN_ENTREE = 1000.0    # prix d'ouverture de la bougie d'entrée
ATR = 10.0              # ATR de la bougie du signal (sert à calculer stop et take-profit)

# --- Valeurs dérivées de la configuration (jamais écrites en dur) --------------------------------
CONFIG = obtenir_config(INSTRUMENT)
COUT = CONFIG.spread_points                 # coût de transaction, en points
MULT = CONFIG.multiplicateur_contrat        # dollars par point


def _niveaux(open_entree: float) -> tuple[float, float, int]:
    """Retourne (stop, take-profit, taille) calculés par D4 pour un achat à `open_entree`."""
    risque = calculer_risque(open_entree, ATR, INSTRUMENT, CAPITAL, K)
    return risque.stop_loss, risque.take_profit, risque.taille_position_recommandee


STOP, TP, TAILLE = _niveaux(OPEN_ENTREE)

# --- Bougies types, exprimées PAR RAPPORT au stop et au take-profit calculés ------------------
# Format : (open, high, low). Chaque bougie ouvre à OPEN_ENTREE sauf mention contraire.
CALME = (OPEN_ENTREE, (OPEN_ENTREE + TP) / 2, (OPEN_ENTREE + STOP) / 2)   # ne touche rien
TOUCHE_STOP = (OPEN_ENTREE, OPEN_ENTREE, STOP - 1.0)                       # low sous le stop
TOUCHE_TP = (OPEN_ENTREE, TP + 1.0, (OPEN_ENTREE + STOP) / 2)              # high au-dessus du TP
TOUCHE_LES_DEUX = (OPEN_ENTREE, TP + 1.0, STOP - 1.0)                      # SL et TP même bougie
LOW_EGAL_STOP = (OPEN_ENTREE, OPEN_ENTREE, STOP)                           # low == stop (limite)


def _serie(bougies: list[tuple], signaux: set[int]) -> pd.DataFrame:
    """Construit un DataFrame minimal lu par `simuler_trades`.

    `bougies` : liste de (open, high, low). `signaux` : indices des bougies portant un signal.
    Le close n'est pas utilisé par le simulateur (seulement par la courbe d'equity).
    """
    index = pd.date_range("2024-01-01", periods=len(bougies), freq="D", tz="UTC")
    df = pd.DataFrame(bougies, columns=["open", "high", "low"], index=index)
    df["close"] = df["open"]
    df["atr_14"] = ATR
    df["signal_entree"] = [i in signaux for i in range(len(df))]
    return df


def _simuler(bougies: list[tuple], signaux: tuple[int, ...] = (0,)):
    """Lance le simulateur sur une série synthétique et retourne (df, trades)."""
    df = _serie(bougies, set(signaux))
    return df, simuler_trades(df, INSTRUMENT, CAPITAL, K)


def _pnl_points(prix_sortie: float, prix_entree: float = OPEN_ENTREE) -> float:
    """PnL en points d'un trade long : sortie - entrée - coût de transaction."""
    return prix_sortie - prix_entree - COUT


# =========================== BOUGIE D'ENTRÉE ===================================================

def test_stop_touche_sur_la_bougie_d_entree_sort_le_jour_meme():
    df, trades = _simuler([CALME, TOUCHE_STOP, CALME])
    assert len(trades) == 1
    t = trades[0]
    assert t["entree_ts"] == t["sortie_ts"] == df.index[1]   # entrée et sortie le même jour
    assert t["prix_entree"] == OPEN_ENTREE
    assert t["prix_sortie"] == STOP
    assert t["taille"] == TAILLE
    assert t["pnl_points"] == pytest.approx(_pnl_points(STOP))
    assert t["pnl_dollars"] == pytest.approx(
        _pnl_points(STOP) * MULT * TAILLE - CONFIG.commission_par_contrat_dollars * TAILLE  # D-031
    )


def test_take_profit_touche_sur_la_bougie_d_entree_sort_le_jour_meme():
    df, trades = _simuler([CALME, TOUCHE_TP, CALME])
    assert len(trades) == 1
    t = trades[0]
    assert t["entree_ts"] == t["sortie_ts"] == df.index[1]
    assert t["prix_sortie"] == TP
    assert t["pnl_points"] == pytest.approx(_pnl_points(TP))


def test_stop_et_take_profit_touches_sur_la_bougie_d_entree_le_stop_est_prioritaire():
    # Avec des données OHLC, l'ordre intrabougie est inconnu : hypothèse prudente = le stop.
    _, trades = _simuler([CALME, TOUCHE_LES_DEUX, CALME])
    assert len(trades) == 1
    assert trades[0]["prix_sortie"] == STOP
    assert trades[0]["pnl_points"] == pytest.approx(_pnl_points(STOP))


def test_stop_exactement_egal_au_plus_bas_est_considere_touche():
    # Règle du simulateur : `low <= stop` (inégalité large).
    _, trades = _simuler([CALME, LOW_EGAL_STOP, CALME])
    assert len(trades) == 1
    assert trades[0]["prix_sortie"] == STOP


def test_bougie_d_entree_sans_contact_la_position_reste_ouverte():
    # La bougie d'entrée est calme : la position survit, puis le TP est touché à t+2.
    df, trades = _simuler([CALME, CALME, TOUCHE_TP, CALME])
    assert len(trades) == 1
    assert trades[0]["entree_ts"] == df.index[1]
    assert trades[0]["sortie_ts"] == df.index[2]
    assert trades[0]["prix_sortie"] == TP


def test_position_toujours_ouverte_en_fin_de_serie_n_est_pas_comptabilisee():
    # Règle documentée D-007 : une position non clôturée à la fin n'est pas un trade.
    _, trades = _simuler([CALME, CALME, CALME])
    assert trades == []


def test_signal_sur_la_derniere_bougie_n_ouvre_aucune_position():
    # Une entrée exige une bougie t+1 : sans elle, le signal est ignoré.
    _, trades = _simuler([CALME, CALME, TOUCHE_STOP], signaux=(2,))
    assert trades == []


def test_le_stop_de_la_bougie_d_entree_est_calcule_depuis_l_open_d_entree():
    # La bougie d'entrée ouvre plus haut que les autres : le stop se décale avec elle.
    open_decale = OPEN_ENTREE + 10.0
    stop_decale, _, _ = _niveaux(open_decale)
    assert stop_decale != STOP                       # sanity : le décalage change bien le stop
    bougie = (open_decale, open_decale, stop_decale - 1.0)
    _, trades = _simuler([CALME, bougie, CALME])
    assert trades[0]["prix_entree"] == open_decale
    assert trades[0]["prix_sortie"] == stop_decale


# =========================== GAPS (bougies SUIVANT l'entrée) ===================================
# Sur la bougie d'entrée le gap est impossible : stop et TP partent de son propre Open.

def test_gap_baissier_sous_le_stop_apres_l_entree_sort_a_l_open():
    open_gap = STOP - 10.0                           # la bougie ouvre déjà sous le stop
    bougie_gap = (open_gap, STOP - 5.0, STOP - 15.0)
    _, trades = _simuler([CALME, CALME, bougie_gap])
    assert trades[0]["prix_sortie"] == open_gap      # Open, et non le prix du stop jamais coté
    assert trades[0]["pnl_points"] == pytest.approx(_pnl_points(open_gap))


def test_gap_haussier_au_dessus_du_take_profit_sort_au_prix_du_take_profit():
    open_gap = TP + 10.0
    bougie_gap = (open_gap, TP + 20.0, TP + 5.0)
    _, trades = _simuler([CALME, CALME, bougie_gap])
    assert trades[0]["prix_sortie"] == TP            # aucun gain de gap comptabilisé


def test_stop_et_take_profit_touches_apres_l_entree_le_stop_est_prioritaire():
    _, trades = _simuler([CALME, CALME, TOUCHE_LES_DEUX])
    assert trades[0]["prix_sortie"] == STOP


# =========================== CONSÉQUENCES SUR LES TRADES ET L'EQUITY ============================

def test_une_taille_nulle_n_ouvre_aucune_position_et_ne_bloque_pas_le_signal_suivant():
    # D-040 : ATR énorme sur le 1er signal -> 0 contrat au risque autorisé -> aucune position. Le 2e signal,
    # à ATR normal, entre normalement. Avant la correction, une « position de 0 contrat » bloquait le 2e.
    df = _serie([CALME, CALME, TOUCHE_TP, CALME], {0, 1})
    atr_enorme = CAPITAL * 0.01 / (K * MULT) * 10  # risque d'un contrat = 10 fois le risque autorisé
    assert calculer_risque(OPEN_ENTREE, atr_enorme, INSTRUMENT, CAPITAL, K).taille_position_recommandee == 0
    df.loc[df.index[0], "atr_14"] = atr_enorme
    trades = simuler_trades(df, INSTRUMENT, CAPITAL, K)
    assert len(trades) == 1
    assert trades[0]["entree_ts"] == df.index[2]
    assert trades[0]["taille"] == TAILLE > 0


def test_aucun_trade_de_zero_contrat_sur_un_capital_trop_faible():
    trop_faible = K * ATR * MULT * 50  # 1 % de ce capital = la moitié du risque d'un contrat
    df = _serie([CALME, TOUCHE_TP, CALME], {0})
    assert simuler_trades(df, INSTRUMENT, trop_faible, K) == []


def test_sortie_le_jour_de_l_entree_libere_la_position_pour_un_signal_de_cette_bougie():
    # Signal en 0 -> entrée Open[1], stop touché en 1. Signal en 1 -> nouvelle entrée Open[2].
    df, trades = _simuler([CALME, TOUCHE_STOP, TOUCHE_TP, CALME], signaux=(0, 1))
    assert len(trades) == 2
    assert trades[0]["sortie_ts"] == df.index[1]
    assert trades[1]["entree_ts"] == df.index[2]
    assert trades[1]["sortie_ts"] == df.index[2]     # TP touché le jour de la 2e entrée


def test_equity_coherente_avec_un_trade_ouvert_et_clos_le_meme_jour():
    df, trades = _simuler([CALME, TOUCHE_STOP, CALME])
    equity = courbe_equity(df, trades, CAPITAL, MULT)
    assert len(equity) == len(df) + 1                # capital initial + une valeur par bougie
    assert equity[0] == CAPITAL
    assert equity[-1] == pytest.approx(CAPITAL + trades[0]["pnl_dollars"])


# =========================== PROPRIÉTÉ SUR LE PACK OFFICIEL ES =================================

def test_sur_le_pack_es_aucune_position_ne_survit_a_un_stop_touche_le_jour_de_l_entree():
    """Pour chaque trade du PACK : si le plus bas du jour d'entrée touche le stop, le trade doit
    être clôturé ce jour-là, au prix du stop. Aucune donnée n'est figée : tout est relu du PACK."""
    k_pack = 2.5
    pack = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"
    bougies = PackDataRepository(pack).candles_validees(INSTRUMENT)
    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), INSTRUMENT))

    trades = simuler_trades(df, INSTRUMENT, CAPITAL, k_pack)
    assert trades, "le simulateur doit produire des trades sur le PACK"

    for t in trades:
        i = df.index.get_loc(t["entree_ts"])
        atr_signal = float(df["atr_14"].iloc[i - 1])  # ATR de la bougie du signal (veille de l'entrée)
        stop = calculer_risque(t["prix_entree"], atr_signal, INSTRUMENT, CAPITAL, k_pack).stop_loss
        if df["low"].iloc[i] <= stop:
            assert t["sortie_ts"] == t["entree_ts"], "stop touché à l'entrée mais position conservée"
            assert t["prix_sortie"] == stop


# =========================== MOTIF DE SORTIE (traçabilité, aucun effet sur le calcul) =============

@pytest.mark.parametrize(
    ("bougies", "motif_attendu"),
    [
        ([CALME, TOUCHE_STOP, CALME], "stop"),
        ([CALME, LOW_EGAL_STOP, CALME], "stop"),
        ([CALME, TOUCHE_TP, CALME], "take_profit"),
        ([CALME, TOUCHE_LES_DEUX, CALME], "stop"),  # stop prioritaire
        ([CALME, CALME, (STOP - 10.0, STOP - 5.0, STOP - 15.0)], "stop_gap"),  # ouvre sous le stop
        ([CALME, CALME, (TP + 10.0, TP + 20.0, TP + 5.0)], "take_profit"),  # gap haussier : prix du TP
    ],
)
def test_le_motif_de_sortie_correspond_a_la_regle_appliquee(bougies, motif_attendu):
    _, trades = _simuler(bougies)
    assert len(trades) == 1
    assert trades[0]["motif_sortie"] == motif_attendu
