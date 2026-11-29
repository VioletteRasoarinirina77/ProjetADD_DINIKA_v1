r"""Rapport d'évaluation du filtre d'apprentissage automatique (D-043), pack désigné par DINIKA_PACK_DIR.

Usage (racine du dépôt) : .venv\Scripts\python.exe -m scripts.evaluation_ml
Écrit docs/evaluation_ml_ES.md (pack v1.0) ou docs/evaluation_ml_ES_v{version}.md, et enregistre chaque
ligne dans la base PostgreSQL si DINIKA_DATABASE_URL est définie.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from integration.pack_repository import PackDataRepository
from integration.source_pack import dossier_pack
from ml.evaluation import CHAMPS_BASE, evaluer_filtres
from ml.filtre_signal import CARACTERISTIQUES, NB_EXEMPLES_MIN, SEUIL_DEFAUT
from scripts.generer_rapport_backtest import DOSSIER_DOCS
from stockage.depot import depot_depuis_environnement

SORTIE_PAR_DEFAUT = DOSSIER_DOCS / "evaluation_ml_ES.md"
ENTETE = (
    "| Variante | Signaux prédits | AUC | Gagnants parmi les signaux gardés | Gagnants parmi tous "
    "| Trades | Taux de réussite | Sharpe | Drawdown max |"
)
LECTURE = [
    "- L'AUC mesure la capacité du modèle à classer les gagnants avant les perdants : 0,5 = hasard.",
    "- Un filtre utile garde une part de gagnants supérieure à celle de l'ensemble des signaux.",
    "- Un écart de Sharpe sans AUC supérieure à 0,5 ne traduit pas une capacité de prédiction : il "
    "vient du chemin différent des trades (moins de trades, capital différent).",
    "- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).",
]


def _pct(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.1%}"


def _nb(valeur: float | int | None, chiffres: int = 3) -> str:
    if valeur is None:
        return "—"
    return str(valeur) if isinstance(valeur, int) else f"{valeur:.{chiffres}f}"


def _ligne_tableau(ligne: dict) -> str:
    cellules = [
        ligne["modele"],
        _nb(ligne["nb_signaux_test"]),
        _nb(ligne["auc"]),
        _pct(ligne["part_gagnants_conserves"]),
        _pct(ligne["part_gagnants_tous"]),
        _nb(ligne["nb_trades"]),
        _pct(ligne["taux_reussite"]),
        _nb(ligne["sharpe"]),
        _pct(ligne["drawdown_max"]),
    ]
    return "| " + " | ".join(cellules) + " |"


def generer_evaluation(
    pack_dir: str | Path,
    instrument_id: str = "ES",
    dernieres_bougies: int | None = None,
    capital_virtuel: float = 2_000_000.0,
) -> tuple[str, list[dict], dict]:
    """Rapport Markdown, lignes d'évaluation et provenance des données."""
    depot = PackDataRepository(pack_dir)
    bougies = depot.candles_validees(instrument_id)  # empreinte SHA-256 vérifiée avant tout calcul
    provenance = depot.provenance()
    if dernieres_bougies is not None:
        bougies = bougies[-dernieres_bougies:]
    lignes = evaluer_filtres(bougies, instrument_id, 250, 60, capital_virtuel)
    texte = [
        f"# Évaluation du filtre d'apprentissage automatique — {instrument_id} (D-043)",
        "",
        f"- Généré le : {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        f"- Pack : version {provenance['dataset_version']}, {len(bougies)} bougies, "
        f"SHA-256 `{provenance['sha256']}`",
        f"- Caractéristiques (bougie du signal) : {', '.join(CARACTERISTIQUES)}",
        "- Étiquette : take-profit atteint avant le stop par le trade ouvert à l'Open d'après",
        f"- Apprentissage élargi avant chaque fenêtre TEST, sur les seuls signaux d'issue connue ; "
        f"au moins {NB_EXEMPLES_MIN} exemples, sinon règle seule ; seuil {SEUIL_DEFAUT}",
        "- Protocole : walk-forward 250/60, 2 000 000 $, mêmes coûts et règles de risque que D3",
        "",
        ENTETE,
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *[_ligne_tableau(ligne) for ligne in lignes],
        "",
        "## Lecture",
        "",
        *LECTURE,
        "",
    ]
    return "\n".join(texte), lignes, provenance


def main() -> None:
    """Écrit le rapport du pack de DINIKA_PACK_DIR ; l'enregistre en base si elle est configurée."""
    texte, lignes, provenance = generer_evaluation(dossier_pack())
    version = provenance["dataset_version"]
    nom = "evaluation_ml_ES.md" if version == "1.0" else f"evaluation_ml_ES_v{version}.md"
    sortie = SORTIE_PAR_DEFAUT.with_name(nom)
    sortie.write_text(texte, encoding="utf-8")
    depot = depot_depuis_environnement()
    if depot is not None:
        for ligne in lignes:
            champs = {c: ligne[c] for c in CHAMPS_BASE}
            champs.update(dataset_version=version, sha256=provenance["sha256"])
            depot.enregistrer_evaluation_ml(champs)
    print(f"Évaluation écrite : {sortie.name}" + (" (enregistrée en base)" if depot is not None else ""))


if __name__ == "__main__":
    main()
