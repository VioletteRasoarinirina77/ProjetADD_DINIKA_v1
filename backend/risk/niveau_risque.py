"""Niveau de risque D4 transmis à la Piste IA (contrat « Signal quantitatif » v1.1, décision D-030).

Mesure : la volatilité du jour, ATR-14 rapporté au Close (``atr_pourcentage``), comparée à celle des
`fenetre` dernières séances (séance du jour comprise). Son percentile empirique (part des séances de la
fenêtre dont la volatilité est inférieure ou égale) donne la catégorie :

    percentile < seuil_faible            -> faible
    seuil_faible <= percentile <= seuil_eleve -> modere
    percentile > seuil_eleve             -> eleve

Seul le passé est utilisé. Si la fenêtre n'est pas encore complète (chauffe), aucun niveau n'est publié :
on n'invente jamais une catégorie sur un historique insuffisant.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from config.instruments import ParametresSignalQuantitatif
from contracts.schemas import EvaluationNiveauRisque, NiveauRisque


def classer_percentile(percentile: float, parametres: ParametresSignalQuantitatif) -> NiveauRisque:
    """Catégorie correspondant à un percentile de volatilité dans [0, 1]."""
    if percentile < parametres.seuil_risque_faible:
        return NiveauRisque.FAIBLE
    if percentile > parametres.seuil_risque_eleve:
        return NiveauRisque.ELEVE
    return NiveauRisque.MODERE


def evaluer_niveau_risque(
    historique_atr_pourcentage: Sequence[float],
    parametres: ParametresSignalQuantitatif,
) -> EvaluationNiveauRisque | None:
    """Évalue le niveau de risque de la DERNIÈRE valeur de `historique_atr_pourcentage`.

    `historique_atr_pourcentage` : ATR / Close des séances publiées, ordre chronologique, la dernière étant la
    séance évaluée. Seules les `fenetre_percentile_volatilite` dernières valeurs sont utilisées. Renvoie None
    si elles ne sont pas encore toutes disponibles.
    """
    fenetre = parametres.fenetre_percentile_volatilite
    valeurs = [float(v) for v in historique_atr_pourcentage if v is not None and not math.isnan(v)]
    if len(valeurs) < fenetre:
        return None
    fenetre_valeurs = valeurs[-fenetre:]
    courant = fenetre_valeurs[-1]
    percentile = sum(1 for v in fenetre_valeurs if v <= courant) / fenetre
    return EvaluationNiveauRisque(
        niveau=classer_percentile(percentile, parametres),
        atr_pourcentage=round(courant * 100.0, 4),
        percentile_volatilite=round(percentile, 4),
        fenetre_seances=fenetre,
    )
