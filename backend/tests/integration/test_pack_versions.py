"""Nouvelles versions du pack ES (D-039) : empreintes acceptées par version, rapport qualité au format v1.2.

Le pack v1.2 réel reste HORS de Git (licence Databento, DA6) : ces tests travaillent sur une copie
temporaire du pack v1.0, modifiée pour reproduire chaque situation.
"""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from config.instruments import obtenir_config
from integration.pack_repository import ErreurIntegritePack, PackDataRepository
from scripts.generer_rapport_backtest import sortie_pour_version

PACK_REEL = Path(__file__).parents[2] / "fixtures" / "integration" / "pack_es_v1"
CSV_V1_0 = "ES_quant_daily_v1.0.csv"

pytestmark = pytest.mark.skipif(
    not (PACK_REEL / "reproducibility" / "DATASET_MANIFEST.json").exists(),
    reason="Pack ES réel absent de fixtures/integration/pack_es_v1.",
)


def _copie(tmp_path: Path, version: str, lignes_csv=None) -> tuple[Path, str]:
    """Copie du pack v1.0 annoncée en `version`, CSV éventuellement réécrit ; rend (dossier, sha256)."""
    pack = tmp_path / "pack"
    shutil.copytree(PACK_REEL, pack)
    csv = pack / "dataset" / CSV_V1_0
    if lignes_csv is not None:
        csv.write_text("".join(lignes_csv), encoding="utf-8", newline="")
    sha = hashlib.sha256(csv.read_bytes()).hexdigest()
    manifest = pack / "reproducibility" / "DATASET_MANIFEST.json"
    contenu = json.loads(manifest.read_text(encoding="utf-8"))
    contenu.update(dataset_version=version, sha256=sha)
    manifest.write_text(json.dumps(contenu), encoding="utf-8")
    return pack, sha


def _rapport_v1_2(pack: Path, **compteurs) -> None:
    """Rapport qualité au format v1.2 (clés renommées, sans `chronological`) et sans GAPS.json."""
    rapport = {"duplicate_timestamps": 0, "invalid_ohlc": 0, "non_positive_prices": 0, "negative_volume": 0}
    chemin = pack / "quality" / "QUALITY_REPORT.json"
    chemin.write_text(json.dumps({**rapport, **compteurs}), encoding="utf-8")
    (pack / "quality" / "GAPS.json").unlink()


def test_une_version_declaree_est_acceptee_avec_sa_propre_empreinte(tmp_path, monkeypatch):
    pack, sha = _copie(tmp_path, "1.2")
    monkeypatch.setattr(obtenir_config("ES"), "sha256_autres_versions", {"1.2": sha})
    depot = PackDataRepository(pack)
    assert len(depot.candles_validees("ES")) == 4453
    assert depot.provenance()["dataset_version"] == "1.2"


def test_une_version_non_declaree_reste_controlee_contre_l_empreinte_v1_0(tmp_path):
    lignes = (PACK_REEL / "dataset" / CSV_V1_0).read_text(encoding="utf-8").splitlines(keepends=True)
    pack, _ = _copie(tmp_path, "9.9", lignes[:-1])  # CSV modifié ET manifest recalculé, version inconnue
    with pytest.raises(ErreurIntegritePack, match="officielle"):
        PackDataRepository(pack).candles_validees("ES")


def test_le_rapport_qualite_au_format_v1_2_est_lu_et_les_trous_sont_recalcules(tmp_path, monkeypatch):
    pack, sha = _copie(tmp_path, "1.2")
    monkeypatch.setattr(obtenir_config("ES"), "sha256_autres_versions", {"1.2": sha})
    _rapport_v1_2(pack)
    depot = PackDataRepository(pack)
    assert depot.quality("ES")["valid"]
    assert depot.gaps("ES") == {}
    assert len(depot.candles_validees("ES")) == 4453

    rapport = {"duplicate_timestamps": 1, "invalid_ohlc": 2, "non_positive_prices": 3, "negative_volume": 4}
    (pack / "quality" / "QUALITY_REPORT.json").write_text(json.dumps(rapport), encoding="utf-8")
    erreurs = depot.quality("ES")["errors"]
    assert len(erreurs) == 4
    with pytest.raises(ValueError, match="OHLC"):
        depot.candles_validees("ES")


def test_sans_garantie_du_rapport_le_moteur_verifie_lui_meme_l_ordre_du_csv(tmp_path, monkeypatch):
    lignes = (PACK_REEL / "dataset" / CSV_V1_0).read_text(encoding="utf-8").splitlines(keepends=True)
    lignes[10], lignes[11] = lignes[11], lignes[10]  # deux séances interverties
    pack, sha = _copie(tmp_path, "1.2", lignes)
    monkeypatch.setattr(obtenir_config("ES"), "sha256_autres_versions", {"1.2": sha})
    _rapport_v1_2(pack)
    with pytest.raises(ValueError, match="hors d'ordre"):
        PackDataRepository(pack).candles_validees("ES")


def test_le_rapport_d_une_autre_version_porte_son_numero(tmp_path, monkeypatch):
    sortie_v1_0 = Path("docs") / "rapport_backtest_ES_v1.0.md"
    assert sortie_pour_version(sortie_v1_0, PACK_REEL) == sortie_v1_0
    pack, sha = _copie(tmp_path, "1.2")
    monkeypatch.setattr(obtenir_config("ES"), "sha256_autres_versions", {"1.2": sha})
    assert sortie_pour_version(sortie_v1_0, pack).name == "rapport_backtest_ES_v1.2.md"
