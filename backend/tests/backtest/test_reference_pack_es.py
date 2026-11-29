"""Valeurs de référence D3 sur le PACK ES gelé v1.0 (reproductibilité exigée par le CDC).

Ces valeurs proviennent du protocole corrigé :
- signal calculé sur la série continue (aucun faux croisement au bord des fenêtres) ;
- sortie à l'Open en cas de gap sous le stop ;
- bougie d'entrée testée contre le stop et le take-profit (D-020) ;
- zone TEST simulée d'un seul tenant : positions continues entre fenêtres (D-023, à valider) ;
- Sharpe journalier annualisé par racine(252), drawdown sur l'equity en dollars (D-009) ;
- capital 2 000 000 $ (D-012).

Elles NE démontrent PAS une stratégie rentable : une seule règle, un seul instrument, un Sharpe à
environ deux erreurs-types de zéro sur 14,5 ans.

Si ce test échoue après une modification du moteur, il faut régénérer le rapport
(python -m scripts.generer_rapport_backtest), mettre à jour les valeurs ci-dessous ET expliquer
la modification dans docs/decisions.md.
"""

from pathlib import Path

import pytest

from backtest.walk_forward import walk_forward_backtest
from integration.pack_repository import PackDataRepository

PACK = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"

# --- Fenêtres walk-forward de référence (en nombre de bougies quotidiennes) ---------------------
TAILLE_TRAIN = 250
TAILLE_TEST = 60

# --- Valeurs de référence figées sur le PACK gelé (état après D-034) ------------------------------
# Avant D-023 : 82 trades, 34,1 %, Sharpe 0,022, drawdown 17,7 %.
# Avant D-034 (commission 5 $, exposition <= 100 % du capital, coupe-circuit 10 %) : Sharpe 0,533,
# drawdown 0,0604 ; trades et taux de réussite inchangés.
# Avant D-045 (stop arrondi au tick de 0,25) : Sharpe 0,529 ; trades, taux et drawdown inchangés.
NB_BOUGIES_PACK = 4453
NB_TRADES_REFERENCE = 90
TAUX_REUSSITE_REFERENCE = 0.444
SHARPE_REFERENCE = 0.533
DRAWDOWN_REFERENCE = 0.0606

# Tolérances : absorbent uniquement l'arrondi des métriques (3 à 4 décimales).
TOLERANCE_TAUX = 1e-3
TOLERANCE_SHARPE = 1e-3
TOLERANCE_DRAWDOWN = 2e-3


@pytest.fixture(scope="module")
def bougies_pack_es():
    """Les bougies du PACK, après vérification du SHA-256 par le repository."""
    return PackDataRepository(PACK).candles_validees("ES")


def test_walk_forward_250_60_sur_le_pack_es_reproduit_les_valeurs_de_reference(bougies_pack_es):
    # Garde-fou : on travaille bien sur le PACK complet attendu.
    assert len(bougies_pack_es) == NB_BOUGIES_PACK

    resultat = walk_forward_backtest(
        bougies_pack_es, "ES", taille_train=TAILLE_TRAIN, taille_test=TAILLE_TEST
    )

    assert resultat.nb_trades == NB_TRADES_REFERENCE
    assert resultat.taux_reussite == pytest.approx(TAUX_REUSSITE_REFERENCE, abs=TOLERANCE_TAUX)
    assert resultat.sharpe == pytest.approx(SHARPE_REFERENCE, abs=TOLERANCE_SHARPE)
    assert resultat.drawdown_max == pytest.approx(DRAWDOWN_REFERENCE, abs=TOLERANCE_DRAWDOWN)
