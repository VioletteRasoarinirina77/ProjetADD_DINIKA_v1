"""Garde-fou « source unique » (décisions D-024 et D-025, point d'audit A3).

Règle métier : en exécution, la SEULE source de données de marché est le PACK ES gelé, vérifié par
SHA-256 contre le manifest ET contre l'empreinte officielle épinglée dans la configuration (D-024).
Les fixtures JSON sont synthétiques : l'API ne les sert que sur autorisation explicite (D-025).
"""

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi import HTTPException

import main
from config.instruments import VARIABLE_ENV_SYNTHETIQUE, obtenir_config
from integration.pack_repository import ErreurIntegritePack, PackDataRepository
from integration.source_pack import PACK_DIR_DEFAUT, charger_bougies_pack

RACINE = Path(__file__).resolve().parent.parent
SHA_OFFICIEL_V1 = "23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac"

# Modules d'exécution de la chaîne données -> D2 -> D3 (D7 et D8 seront ajoutés à leurs lots).
MODULES_EXECUTION_D2_D3 = [
    "main.py",
    "integration/pack_repository.py",
    "integration/source_pack.py",
    "integration/charger_donnees_pack.py",
    "indicators/technical.py",
    "indicators/incremental.py",
    "indicators/conventions.py",
    "strategy/rules.py",
    "backtest/simulator.py",
    "backtest/walk_forward.py",
    "backtest/equity.py",
    "backtest/metrics.py",
    "scripts/generer_rapport_backtest.py",
]


def test_le_sha_officiel_est_epingle_dans_la_configuration():
    assert obtenir_config("ES").sha256_dataset_attendu == SHA_OFFICIEL_V1


def test_le_csv_du_pack_correspond_a_l_empreinte_officielle():
    csv_ = PACK_DIR_DEFAUT / "dataset" / "ES_quant_daily_v1.0.csv"
    assert hashlib.sha256(csv_.read_bytes()).hexdigest() == SHA_OFFICIEL_V1


def test_un_csv_modifie_avec_manifest_recalcule_est_refuse(tmp_path):
    """Faille fermée par D-024 : modifier le CSV ET recalculer le manifest ne suffit plus."""
    copie = tmp_path / "pack_falsifie"
    shutil.copytree(PACK_DIR_DEFAUT, copie)
    csv_ = copie / "dataset" / "ES_quant_daily_v1.0.csv"
    lignes = csv_.read_text(encoding="utf-8").splitlines(keepends=True)
    colonnes = lignes[0].rstrip("\r\n").split(",")
    champs = lignes[-1].rstrip("\r\n").split(",")
    champs[colonnes.index("close")] = "7620.0"  # valeur plausible, OHLC toujours cohérent
    lignes[-1] = ",".join(champs) + "\n"
    csv_.write_text("".join(lignes), encoding="utf-8")

    chemin_manifest = copie / "reproducibility" / "DATASET_MANIFEST.json"
    manifest = json.loads(chemin_manifest.read_text(encoding="utf-8"))
    manifest["sha256"] = hashlib.sha256(csv_.read_bytes()).hexdigest()
    chemin_manifest.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ErreurIntegritePack, match="empreinte officielle"):
        PackDataRepository(copie).candles_validees("ES")


def test_l_api_sert_es_uniquement_depuis_le_pack(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    bougies = main.obtenir_bougies("ES")
    assert len(bougies) == 4453
    assert bougies == charger_bougies_pack("ES")
    assert main._provenance_donnees("ES")["sha256"] == SHA_OFFICIEL_V1


def test_un_instrument_synthetique_est_refuse_par_defaut(monkeypatch):
    monkeypatch.delenv(VARIABLE_ENV_SYNTHETIQUE, raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    with pytest.raises(HTTPException) as erreur:
        main.obtenir_bougies("GOLD")
    assert erreur.value.status_code == 403
    assert VARIABLE_ENV_SYNTHETIQUE in erreur.value.detail


def test_un_instrument_synthetique_est_servi_sur_autorisation_explicite(monkeypatch):
    monkeypatch.setenv(VARIABLE_ENV_SYNTHETIQUE, "1")
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    assert main.obtenir_bougies("GOLD")
    assert main._provenance_donnees("GOLD")["origine_donnees"] == "synthetique"


def test_l_api_repond_403_pour_un_instrument_synthetique_non_autorise(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv(VARIABLE_ENV_SYNTHETIQUE, raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    main._etats_indicateurs.clear()
    main._dernier_signal.clear()
    client = TestClient(main.app)
    assert client.get("/signal/GOLD").status_code == 403
    assert client.get("/backtest/GOLD").status_code == 403
    assert client.get("/signal/ES").status_code == 200  # le pack réel reste servi


def test_es_n_a_plus_aucune_fixture_dans_l_api():
    assert "ES" not in main.FIXTURES_PAR_INSTRUMENT


@pytest.mark.parametrize("module", MODULES_EXECUTION_D2_D3)
def test_aucun_module_d_execution_ne_lit_une_fixture_synthetique_es(module):
    """Aucun module de la chaîne D2/D3 ne référence une fixture ES synthétique."""
    contenu = (RACINE / module).read_text(encoding="utf-8")
    assert not re.search(r"bougies_es_\d+h\.json", contenu), module
