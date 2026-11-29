"""Rapport de backtest walk-forward D3 sur le pack réel gelé (reproductible).

Usage (depuis la racine du dépôt) :
    python -m scripts.generer_rapport_backtest            # écrit docs/rapport_backtest_ES_v1.0.md

Traçabilité : le rapport mentionne la version du dataset, son SHA-256 (vérifié avant tout calcul par
`PackDataRepository`) et la période couverte. Le calcul est déterministe (aucun tirage aléatoire) :
deux exécutions produisent des chiffres strictement identiques (seule la date de génération change).

Ce rapport valide l'OUTILLAGE (protocole hors-échantillon, métriques, reproductibilité). Il ne présente
aucun résultat comme une promesse de gain : la stratégie de référence (croisement Close / SMA-20) est
volontairement simple.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path

from backtest.metrics import metriques_acheter_et_conserver
from backtest.walk_forward import walk_forward_backtest
from config.instruments import obtenir_config, resoudre_capital_virtuel
from integration.pack_repository import PackDataRepository
from integration.source_pack import PACK_DIR_DEFAUT, dossier_pack

RACINE = Path(__file__).parent.parent
PACK_PAR_DEFAUT = PACK_DIR_DEFAUT  # chemin défini une seule fois, dans integration/source_pack.py
# Les rapports vont dans docs/, à la racine du dépôt (au-dessus de backend/).
DOSSIER_DOCS = RACINE.parent / "docs"
SORTIE_PAR_DEFAUT = DOSSIER_DOCS / "rapport_backtest_ES_v1.0.md"

# (taille_train, taille_test) en nombre de bougies quotidiennes.
CONFIGURATIONS_PAR_DEFAUT = [(60, 20), (250, 60), (500, 120)]


def _regles_de_risque(instrument_id: str) -> str:
    """Règles de risque réellement appliquées, lues dans la configuration (aucune valeur recopiée ici)."""
    config = obtenir_config(instrument_id)
    risque = config.risque
    exposition = risque.exposition_max_pourcentage_capital
    perte = risque.perte_max_globale_pourcentage
    return (
        f"commission de {config.commission_par_contrat_dollars:g} $ par contrat aller-retour (D-031) ; "
        + (
            f"exposition notionnelle d'un trade plafonnée à {exposition:g} % du capital"
            if exposition is not None
            else "aucun plafond d'exposition par trade"
        )
        + " ; "
        + (
            f"aucune nouvelle entrée après {perte:g} % de perte depuis le plus haut du capital "
            "réalisé (D-028)"
            if perte is not None
            else "coupe-circuit de perte globale désactivé (D-028)"
        )
    )



def generer_rapport(
    pack_dir: str | Path = PACK_PAR_DEFAUT,
    instrument_id: str = "ES",
    configurations: list[tuple[int, int]] | None = None,
    dernieres_bougies: int | None = None,
    capital_virtuel: float | None = None,
) -> str:
    """Construit le rapport Markdown. `dernieres_bougies` restreint la série (tests rapides).

    `capital_virtuel` : voir D-012 (`config.instruments.resoudre_capital_virtuel`). Par défaut (None),
    utilise le capital par défaut de l'instrument (2 000 000 $ pour ES) — nécessaire pour que la taille
    en contrats entiers (D4) et donc l'equity (D-009) soient représentatives, pas juste le PnL en points.
    """
    configurations = configurations or CONFIGURATIONS_PAR_DEFAUT
    depot = PackDataRepository(pack_dir)
    bougies = depot.candles_validees(instrument_id)  # vérifie le SHA-256 AVANT tout calcul
    provenance = depot.provenance()
    if dernieres_bougies is not None:
        bougies = bougies[-dernieres_bougies:]
    capital_affiche = resoudre_capital_virtuel(instrument_id, capital_virtuel)
    annees = max((bougies[-1].timestamp - bougies[0].timestamp).days / 365.25, 1 / 365.25)

    lignes = [
        f"# Rapport de backtest walk-forward — {instrument_id} (D3)",
        "",
        f"- Généré le : {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        f"- Dataset : version **{provenance['dataset_version']}**, "
        f"intégrité vérifiée : {provenance.get('integrite_verifiee')}",
        f"- SHA-256 : `{provenance['sha256']}`",
        f"- Bougies : {len(bougies)} ({bougies[0].timestamp:%Y-%m-%d} → {bougies[-1].timestamp:%Y-%m-%d}), "
        "quotidiennes, dimanches conservés",
        f"- Capital virtuel (D-012) : **{capital_affiche:,.0f} $**, contrat ES standard, 1 % de risque "
        "par trade, taille dimensionnée automatiquement en nombre entier de contrats (D4)",
        "- Stratégie : achat au croisement haussier Close / SMA-20, entrée à l'Open de t+1, stop et "
        "take-profit par ATR, position longue unique, coût = `spread_points` de la config",
        "- Protocole : fenêtres glissantes [train][test] ; multiplicateur ATR calibré sur train "
        "uniquement ; résultat issu des seules fenêtres test, simulées d'un seul tenant (D-023)",
        "",
        "| Train | Test | Trades | Taux de réussite | Sharpe (annualisé √252) | Drawdown max (equity) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    references = []
    for taille_train, taille_test in configurations:
        r = walk_forward_backtest(bougies, instrument_id, taille_train, taille_test, capital_affiche)
        if r.nb_trades:
            lignes.append(
                f"| {taille_train} | {taille_test} | {r.nb_trades} | {r.taux_reussite:.1%} | "
                f"{r.sharpe:.3f} | {r.drawdown_max:.1%} |"
            )
        else:
            lignes.append(f"| {taille_train} | {taille_test} | 0 | n/a | n/a | n/a |")
        p = r.protocole
        if p is not None:
            closes = [b.close for b in bougies if p.debut_test <= b.timestamp <= p.fin_test]
            references.append((taille_train, taille_test, p, metriques_acheter_et_conserver(closes)))

    lignes += [
        "",
        "## Référence « acheter et conserver » (T5)",
        "",
        "Achat au Close de la première bougie de la zone TEST du protocole, conservation jusqu'au Close "
        "de la dernière, sans levier ; mêmes définitions de Sharpe et de drawdown que la stratégie "
        "(D-009). Règle décidée par la Piste Quant le 2026-10-23 (à présenter à l'encadreur).",
        "",
        "| Train | Test | Zone TEST | Rendement total | Sharpe (annualisé √252) | Drawdown max |",
        "|---:|---:|---|---:|---:|---:|",
    ]
    for taille_train, taille_test, p, ref in references:
        lignes.append(
            f"| {taille_train} | {taille_test} | {p.debut_test:%Y-%m-%d} → {p.fin_test:%Y-%m-%d} "
            f"| {ref['rendement_total']:.1%} | {ref['sharpe']:.3f} | {ref['drawdown_max']:.1%} |"
        )
    lignes += [
        "",
        "Lecture : la référence est entièrement investie en permanence, alors que la stratégie n'est en "
        "position qu'une partie du temps, avec 1 % de risque par trade. Le Sharpe compare le rendement par "
        "unité de risque ; le drawdown mesure la pire baisse subie. Une stratégie qui fait moins bien que "
        "la référence en Sharpe n'apporte pas de valeur ajoutée de rendement ajusté du risque sur cette "
        "période.",
    ]


    lignes += [
        "",
        "## Lecture honnête",
        "",
        "- Sharpe : rendements **journaliers** de la courbe d'equity, annualisé par **√252** "
        "(D-009, tranché par l'encadreur).",
        "- Drawdown max : chute maximale de la courbe d'**equity en dollars** (capital réel, taille en "
        "contrats entiers, coûts de transaction), en proportion du sommet précédent (D-009).",
        "- Fenêtres TEST simulées d'un seul tenant : une position ouverte continue sur la fenêtre suivante "
        "avec ses stop et take-profit d'entrée ; seule une position encore ouverte en fin de données n'est "
        "pas comptée (D-023 et D-007, décisions raisonnées de la Piste Quant, à présenter à l'encadreur).",
        f"- Règles de risque ({instrument_id}, lues dans la configuration) : "
        f"{_regles_de_risque(instrument_id)}.",

        "- Signal d'entrée : calculé UNE fois sur la série continue puis transporté dans chaque fenêtre "
        "(D-016) ; aucun croisement fictif n'est créé à la première bougie d'une fenêtre train ou test.",
        "- Sortie au stop : au prix du stop, ou à l'Open de la bougie si elle ouvre déjà sous le stop (gap, "
        "D-017) ; take-profit toujours au prix du take-profit (aucun gain de gap comptabilisé).",
        "- Prix : série continue du PACK, ajustée par ratio (`cumulative_adjustment_factor`). Les écarts "
        "de prix, donc les P&L en dollars (points x 50), des années anciennes sont exprimés en points "
        "ajustés, sans reconversion en points bruts (D-018).",
        f"- Précision statistique : sur {annees:.1f} ans, l'erreur-type approximative du Sharpe annuel est "
        f"d'environ {1 / math.sqrt(annees):.2f}. Un Sharpe inférieur à ce niveau est indiscernable de zéro.",


        "- Taux de réussite : calculé sur le PnL en points (indépendant du capital et de la taille).",
        "- Ces chiffres valident le protocole et l'outillage. La stratégie de référence est volontairement "
        "simple ; aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).",
        "",
    ]
    return "\n".join(lignes)


def sortie_pour_version(sortie_v1_0: Path, pack_dir: str | Path) -> Path:
    """Fichier du rapport : celui de la v1.0 pour le pack v1.0, sinon le même nom suffixé de la version."""
    version = PackDataRepository(pack_dir).provenance()["dataset_version"]
    if version == "1.0":
        return sortie_v1_0
    return sortie_v1_0.with_name(sortie_v1_0.name.replace("_v1.0", "").replace(".md", f"_v{version}.md"))


def main() -> None:
    """Génère le rapport sur le pack désigné par DINIKA_PACK_DIR (défaut : pack v1.0 du dépôt)."""
    pack = dossier_pack()
    sortie = sortie_pour_version(SORTIE_PAR_DEFAUT, pack)
    sortie.write_text(generer_rapport(pack), encoding="utf-8")
    print(f"Rapport écrit : {sortie.name}")


if __name__ == "__main__":
    main()
