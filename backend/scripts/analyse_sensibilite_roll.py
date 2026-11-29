"""Analyse de sensibilité aux jours de roll du pack ES v1.0 (DA3, JT-033).

Usage (depuis la racine du dépôt) :
    python -m scripts.analyse_sensibilite_roll       # écrit docs/analyse_sensibilite_roll_ES.md

Contexte : la Piste Data a signalé (2026-10-23) que les facteurs d'ajustement de la série continue
v1.0 sont mal calculés : le rendement des 58 jours de changement de contrat est à peu près élevé au carré.
En attendant le pack corrigé (v1.1), ce script relance le MÊME walk-forward sur les prix bruts, obtenus
par la formule donnée par la Piste Data : prix brut = prix ajusté ÷ `cumulative_adjustment_factor`.

Aucune règle n'est modifiée et le rapport de référence n'est pas remplacé : il s'agit d'une analyse de
sensibilité. La série brute a sa propre limite : elle contient l'écart réel entre deux contrats au jour
du roll.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from backtest.metrics import metriques_acheter_et_conserver
from backtest.walk_forward import walk_forward_backtest_detaille
from contracts.schemas import Bougie
from integration.pack_repository import PackDataRepository
from integration.source_pack import dossier_pack
from scripts.generer_rapport_backtest import CONFIGURATIONS_PAR_DEFAUT, DOSSIER_DOCS, PACK_PAR_DEFAUT

SORTIE_PAR_DEFAUT = DOSSIER_DOCS / "analyse_sensibilite_roll_ES.md"
CHAMPS_PRIX = ("open", "high", "low", "close")
LECTURE_PAR_VERSION = {
    "1.0": [
        "- La série ajustée v1.0 double à peu près le rendement des jours de roll (défaut signalé par la "
        "Piste Data). La série brute n'a pas ce défaut, mais contient l'écart réel entre deux contrats "
        "ce jour-là.",
        "- Si les deux séries donnent des conclusions proches, celles-ci ne reposent pas sur le défaut.",
        "- Les chiffres de référence restent ceux du pack gelé v1.0, en attendant le pack corrigé.",
    ],
    "1.2": [
        "- Pack v1.2 : facteurs de roll corrigés par la Piste Data (règlements des deux contrats le même "
        "jour). La série brute contient l'écart réel entre deux contrats le jour du roll.",
        "- Si les deux séries donnent des conclusions proches, celles-ci ne dépendent pas de l'ajustement.",
    ],
}


def charger_series(pack_dir: str | Path, instrument_id: str) -> tuple[list[Bougie], list[Bougie], set]:
    """Série ajustée (SHA-256 vérifié), série brute reconstruite et dates des changements de contrat."""
    depot = PackDataRepository(pack_dir)
    ajustees = depot.candles_validees(instrument_id)  # vérifie le SHA-256 AVANT tout calcul
    csv = pd.read_csv(
        Path(pack_dir) / "dataset" / depot.provenance()["dataset_name"],
        usecols=["timestamp", "contract_instrument_id", "cumulative_adjustment_factor"],
        parse_dates=["timestamp"],
    ).sort_values("timestamp")
    facteurs = dict(zip(csv["timestamp"], csv["cumulative_adjustment_factor"], strict=True))
    brutes = [
        b.model_copy(update={c: getattr(b, c) / facteurs[b.timestamp] for c in CHAMPS_PRIX}) for b in ajustees
    ]
    changement = csv["contract_instrument_id"].ne(csv["contract_instrument_id"].shift())
    jours_roll = set(csv.loc[changement, "timestamp"].iloc[1:])  # la première ligne n'est pas un roll
    return ajustees, brutes, jours_roll


def _ligne(nom: str, serie: list[Bougie], instrument_id: str, train: int, test: int, jours_roll: set) -> str:
    metriques, trades, _ = walk_forward_backtest_detaille(serie, instrument_id, train, test)
    p = metriques.protocole
    closes = [b.close for b in serie if p.debut_test <= b.timestamp <= p.fin_test]
    ref = metriques_acheter_et_conserver(closes)
    a_cheval = sum(any(t["entree_ts"] <= j <= t["sortie_ts"] for j in jours_roll) for t in trades)
    return (
        f"| {nom} | {train}/{test} | {metriques.nb_trades} | {metriques.taux_reussite:.1%} | "
        f"{metriques.sharpe:.3f} | {metriques.drawdown_max:.1%} | {a_cheval} | "
        f"{ref['sharpe']:.3f} | {ref['drawdown_max']:.1%} |"
    )


def generer_analyse(
    pack_dir: str | Path = PACK_PAR_DEFAUT,
    instrument_id: str = "ES",
    configurations: list[tuple[int, int]] | None = None,
    dernieres_bougies: int | None = None,
) -> str:
    """Construit l'analyse Markdown. `dernieres_bougies` restreint la série (tests rapides)."""
    configurations = configurations or CONFIGURATIONS_PAR_DEFAUT
    ajustees, brutes, jours_roll = charger_series(pack_dir, instrument_id)
    version = PackDataRepository(pack_dir).provenance()["dataset_version"]
    if dernieres_bougies is not None:
        ajustees, brutes = ajustees[-dernieres_bougies:], brutes[-dernieres_bougies:]
    lignes = [
        f"# Analyse de sensibilité aux jours de roll — {instrument_id} (DA3)",
        "",
        f"- Généré le : {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        f"- Pack : version {version} ; changements de contrat : {len(jours_roll)}",
        "- Série brute : prix ajusté ÷ `cumulative_adjustment_factor` (formule de la Piste Data, 2026-10-23)",
        "- Mêmes règles, mêmes paramètres et même capital que le rapport de référence ; rien n'est modifié",
        "",
        "| Série | Train/Test | Trades | Taux de réussite | Sharpe (√252) | Drawdown max | Trades à cheval "
        "sur un roll | Acheter et conserver : Sharpe | Acheter et conserver : drawdown |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for train, test in configurations:
        lignes.append(_ligne(f"ajustée v{version}", ajustees, instrument_id, train, test, jours_roll))
        lignes.append(_ligne("brute", brutes, instrument_id, train, test, jours_roll))
    lignes += [
        "",
        "## Lecture",
        "",
        *LECTURE_PAR_VERSION.get(version, LECTURE_PAR_VERSION["1.2"]),
        "- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).",
        "",
    ]
    return "\n".join(lignes)


def main() -> None:
    """Génère l'analyse sur le pack désigné par DINIKA_PACK_DIR (défaut : pack v1.0 du dépôt)."""
    pack = dossier_pack()
    version = PackDataRepository(pack).provenance()["dataset_version"]
    sortie = SORTIE_PAR_DEFAUT if version == "1.0" else SORTIE_PAR_DEFAUT.with_name(
        SORTIE_PAR_DEFAUT.name.replace(".md", f"_v{version}.md")
    )
    sortie.write_text(generer_analyse(pack), encoding="utf-8")
    print(f"Analyse écrite : {sortie.name}")


if __name__ == "__main__":
    main()
