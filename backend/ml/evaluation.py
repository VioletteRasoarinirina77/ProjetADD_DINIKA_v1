"""Évaluation walk-forward du filtre d'apprentissage (D-043) : règle seule contre règle + modèle."""

from __future__ import annotations

from backtest.walk_forward import walk_forward_backtest_detaille
from contracts.schemas import Bougie
from indicators.technical import ajouter_indicateurs, bougies_vers_dataframe
from ml.filtre_signal import (
    MODELES,
    SEUIL_DEFAUT,
    TraceFiltre,
    auc_des_predictions,
    construire_filtre,
    etiqueter_signaux,
)
from strategy.rules import ajouter_signaux

# Colonnes stockées dans la table evaluations_ml (stockage/schema.py).
CHAMPS_BASE = (
    "instrument_id", "modele", "taille_train", "taille_test", "seuil", "nb_signaux_test",
    "auc", "nb_trades", "taux_reussite", "sharpe", "drawdown_max",
)


def evaluer_filtres(
    bougies: list[Bougie],
    instrument_id: str,
    taille_train: int = 250,
    taille_test: int = 60,
    capital_virtuel: float | None = None,
    seuil: float = SEUIL_DEFAUT,
) -> list[dict]:
    """Une ligne par variante : `regle_seule` puis chaque modèle de `MODELES`, mêmes données et protocole."""
    df = ajouter_signaux(ajouter_indicateurs(bougies_vers_dataframe(bougies), instrument_id))
    etiquettes = etiqueter_signaux(df, instrument_id).set_index("position")["gagnant"]
    lignes = []
    for nom in ["regle_seule", *MODELES]:
        trace = TraceFiltre() if nom != "regle_seule" else None
        filtre = construire_filtre(instrument_id, nom, seuil, trace) if trace is not None else None
        metriques, trades, _ = walk_forward_backtest_detaille(
            bougies, instrument_id, taille_train, taille_test, capital_virtuel, filtre_signaux=filtre
        )
        ligne = {
            "instrument_id": instrument_id,
            "modele": nom,
            "taille_train": taille_train,
            "taille_test": taille_test,
            "seuil": seuil if trace is not None else None,
            "nb_trades": metriques.nb_trades,
            "taux_reussite": metriques.taux_reussite,
            "sharpe": metriques.sharpe,
            "drawdown_max": metriques.drawdown_max,
            "nb_signaux_test": None,
            "auc": None,
            "part_gagnants_conserves": None,
            "part_gagnants_tous": None,
            "fenetres_sans_modele": None,
        }
        if trace is not None:
            predictions = zip(trace.positions, trace.probabilites, strict=True)
            issues = [(etiquettes[p], prob) for p, prob in predictions if p in etiquettes.index]
            conserves = [y for y, prob in issues if prob >= seuil]
            ligne.update(
                nb_signaux_test=len(trace.positions),
                auc=auc_des_predictions(df, instrument_id, trace),
                part_gagnants_conserves=sum(conserves) / len(conserves) if conserves else None,
                part_gagnants_tous=sum(y for y, _ in issues) / len(issues) if issues else None,
                fenetres_sans_modele=trace.fenetres_sans_modele,
            )
        lignes.append(ligne)
    return lignes
