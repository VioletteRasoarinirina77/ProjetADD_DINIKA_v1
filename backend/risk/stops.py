"""Calcul des niveaux de stop-loss et take-profit D4."""

import math

# Tolérance des erreurs d'arrondi binaire (2 x 0,25 doit rester 2 ticks, pas 3).
_TOLERANCE_TICK = 1e-9


def calculer_niveaux(
    prix_entree: float,
    atr: float,
    multiplicateur_atr: float,
    ratio_risque_gain: float,
    taille_tick: float | None = None,
) -> tuple[float, float, float]:
    """Retourne distance du stop, stop-loss et take-profit pour une position longue.

    Avec `taille_tick` (D-045) : distance du stop arrondie au nombre entier de ticks supérieur (le risque par
    contrat n'est jamais sous-estimé), distance du take-profit arrondie au tick le plus proche. Un prix
    d'entrée sur le tick donne alors des niveaux sur le tick.
    """
    if prix_entree <= 0:
        raise ValueError("Le prix d'entrée doit être strictement positif.")
    if atr <= 0:
        raise ValueError("L'ATR doit être strictement positif.")
    if multiplicateur_atr <= 0:
        raise ValueError("Le multiplicateur ATR du stop doit être strictement positif.")
    if ratio_risque_gain <= 0:
        raise ValueError("Le ratio risque/gain doit être strictement positif.")
    if taille_tick is not None and taille_tick <= 0:
        raise ValueError("La taille du tick doit être strictement positive.")
    distance = multiplicateur_atr * atr
    distance_gain = ratio_risque_gain * distance
    if taille_tick is not None:
        distance = math.ceil(distance / taille_tick - _TOLERANCE_TICK) * taille_tick
        distance_gain = round(ratio_risque_gain * distance / taille_tick) * taille_tick
    return distance, prix_entree - distance, prix_entree + distance_gain
