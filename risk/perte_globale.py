"""Coupe-circuit de perte maximale globale D4 (décision D-028).

Principe : on mesure la perte du compte depuis son plus haut, sur le capital RÉALISÉ (trades clôturés,
coûts inclus). Si cette perte atteint la limite configurée, aucune nouvelle position n'est ouverte. Les
positions déjà ouvertes ne sont pas fermées : elles gardent leurs stops. Les entrées reprennent dès que
la perte repasse sous la limite.
"""


def perte_depuis_sommet_pourcentage(capital_courant: float, sommet_capital: float) -> float:
    """Perte du capital courant par rapport à son plus haut, en % (0 si au plus haut ou au-dessus)."""
    if sommet_capital <= 0:
        raise ValueError("Le sommet du capital doit être strictement positif.")
    return max(0.0, (sommet_capital - capital_courant) / sommet_capital * 100.0)


def entree_autorisee_par_perte_globale(
    capital_courant: float,
    sommet_capital: float,
    perte_max_globale_pourcentage: float | None,
) -> bool:
    """Vrai si une nouvelle entrée est permise ; toujours vrai si la limite est désactivée (None)."""
    if perte_max_globale_pourcentage is None:
        return True
    return perte_depuis_sommet_pourcentage(capital_courant, sommet_capital) < perte_max_globale_pourcentage
