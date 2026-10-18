"""Latence de mise à jour des indicateurs D2 — exigence CDC : « mise à jour d'un indicateur < 5 s ».

Pourquoi ce fichier : `test_incremental.py` prouve que le coût d'une mise à jour est CONSTANT
(il ne croît pas avec l'historique), mais pas qu'il reste sous le seuil ABSOLU du CDC. Ces tests
mesurent donc directement la durée réelle d'une mise à jour, sur les données du PACK ES officiel.

Choix de conception :
- le seuil (5 s) est une constante nommée issue du CDC, pas une valeur cachée dans une assertion ;
- les données sont celles du PACK (4 453 bougies), jamais des valeurs fictives ;
- la mesure utilise `time.perf_counter()`, horloge monotone adaptée au chronométrage ;
- le seuil est très large par rapport à la durée réelle (de l'ordre de la milliseconde) : le test
  ne dépend donc pas de la vitesse de la machine et ne peut pas être instable.
"""

import time
from pathlib import Path

import pytest

from indicators.incremental import EtatIndicateurs, mettre_a_jour
from integration.pack_repository import PackDataRepository

# --- Exigence du cahier des charges (CDC §5.2, D2) -----------------------------------------------
SEUIL_CDC_SECONDES = 5.0

INSTRUMENT = "ES"
PACK = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"


@pytest.fixture(scope="module")
def bougies_pack_es():
    """Bougies du PACK ES, après vérification d'intégrité (SHA-256) par le repository."""
    return PackDataRepository(PACK).candles_validees(INSTRUMENT)


def _chauffer(bougies):
    """Rejoue `bougies` (hors mesure) et retourne l'état incrémental obtenu."""
    etat = EtatIndicateurs()
    for bougie in bougies:
        etat, _ = mettre_a_jour(etat, bougie)
    return etat


def test_une_mise_a_jour_apres_tout_l_historique_du_pack_respecte_le_seuil_cdc(bougies_pack_es):
    """Cas du flux temps réel : tout l'historique est déjà connu, une nouvelle bougie arrive."""
    *historique, nouvelle_bougie = bougies_pack_es
    etat = _chauffer(historique)

    debut = time.perf_counter()
    _, indicateurs = mettre_a_jour(etat, nouvelle_bougie)
    duree = time.perf_counter() - debut

    assert duree < SEUIL_CDC_SECONDES, f"mise à jour trop lente : {duree:.3f} s"
    # Garde-fou : une mise à jour rapide mais vide ne prouverait rien. Après 4 452 bougies, les
    # six indicateurs sont sortis de leur période de chauffe.
    assert indicateurs.sma_20 is not None
    assert indicateurs.ema_20 is not None
    assert indicateurs.rsi_14 is not None
    assert indicateurs.macd is not None
    assert indicateurs.macd_signal is not None
    assert indicateurs.atr_14 is not None


def test_aucune_mise_a_jour_du_rejeu_complet_du_pack_ne_depasse_le_seuil_cdc(bougies_pack_es):
    """Pire cas observé : on chronomètre CHAQUE mise à jour du rejeu et on retient la plus lente."""
    etat = EtatIndicateurs()
    duree_max = 0.0
    for bougie in bougies_pack_es:
        debut = time.perf_counter()
        etat, _ = mettre_a_jour(etat, bougie)
        duree_max = max(duree_max, time.perf_counter() - debut)

    assert duree_max < SEUIL_CDC_SECONDES, f"mise à jour la plus lente : {duree_max:.3f} s"
