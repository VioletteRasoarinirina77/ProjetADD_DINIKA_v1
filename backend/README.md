# DINIKA — Backend de la piste Quantitative

API FastAPI, logique métier et accès à la base de données. Le backend ne connaît pas l'interface : il expose
des routes HTTP (port 8002, documentation sur `http://localhost:8002/docs`) que le frontend, la piste IA ou tout
autre client peuvent appeler.

## Organisation

| Couche | Dossiers | Rôle |
|---|---|---|
| Présentation (API) | `main.py` | 32 routes REST et WebSocket, validation des entrées, CORS |
| Métier | `indicators/` (D2), `strategy/` et `backtest/` (D3), `risk/` (D4), `dashboard/` (D7), `paper_trading/` (D8), `ml/` (filtre évalué), `services/` | Calculs, règles, simulation |
| Accès aux données | `data/` (API et flux de la piste Data), `integration/` (pack gelé, SHA-256), `stockage/` (PostgreSQL) | Lecture des bougies, écriture des résultats |
| Transverse | `config/` (paramètres), `contracts/` (schémas d'échange), `audit/` (journal JSON Lines) | Partagé par toutes les couches |
| Qualité | `tests/`, `fixtures/`, `conftest.py`, `pyproject.toml` | Tests, données de test, ruff, couverture |
| Outils | `scripts/` | Rapports D3, évaluation ML, sauvegarde et restauration de la base |

## Lancer (CMD Windows, depuis `backend\`)

```bat
set DINIKA_DATABASE_URL=postgresql+psycopg://dinika:dinika@localhost:5432/dinika_quant
set DINIKA_PACK_DIR=..\Reponse_Data_2026-10-26\quant_pack_ES_v1.2
set PISTE_DATA_WS_URL=ws://127.0.0.1:8765
..\.venv\Scripts\python.exe -m uvicorn main:app --port 8002
```

La base PostgreSQL se démarre depuis la racine : `docker compose up -d base-quant`. Sans `DINIKA_DATABASE_URL`, l'API
fonctionne sans historique (routes `/historique/*` en 503). Le fichier `.env` de la racine est lu automatiquement.

## Tester

```bat
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m pytest
```

## Image Docker

`Dockerfile` (contexte : ce dossier). Construite par `docker compose up -d --build` depuis la racine.
Les données sous licence ne sont jamais copiées dans l'image : elles sont montées en lecture seule.
