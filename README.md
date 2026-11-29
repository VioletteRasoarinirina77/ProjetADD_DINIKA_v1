# DINIKA — Piste Quantitatif (D2 · D3 · D4)

Outil d'**aide à la décision** pour le trading sur contrats à terme (E PREST SOLUTIONS, ENI Fianarantsoa).
Aucune exécution d'ordre réel, aucune promesse de gain : un bandeau d'avertissement est affiché en
permanence dans le tableau de bord.

Cette piste fournit : les **indicateurs techniques** (D2), le **backtesting walk-forward** (D3) et la
**gestion du risque** (D4), plus la part commune **D7** (panneau) et **D8** (paper-trading hors-échantillon).

## 0. Organisation du dépôt : frontend et backend séparés

Le dépôt est découpé en deux parties indépendantes, qui ne communiquent **que par l'API HTTP** (port 8002) :

| Partie | Dossier | Contenu | Lancer seul | Tester seul |
|---|---|---|---|---|
| **Backend** | [`backend/`](backend/README.md) | API FastAPI (`main.py`), logique métier D2 (`indicators/`), D3 (`strategy/`, `backtest/`), D4 (`risk/`), D7 (`dashboard/`), D8 (`paper_trading/`), accès aux données (`data/`, `integration/`), PostgreSQL (`stockage/`), journal (`audit/`), tests | `cd backend` puis `..\.venv\Scripts\python.exe -m uvicorn main:app --port 8002` | `cd backend` puis `..\.venv\Scripts\python.exe -m pytest` |
| **Frontend** | [`frontend/`](frontend/README.md) | Interface React (Vite) : barre latérale, écrans D7, D8, flux, piste QUANT, historique, profil | `cd frontend` puis `npm run dev` | `cd frontend` puis `npm test` |

À la racine restent les éléments **communs** : `docker-compose.yml` (assemble backend, frontend et base),
`docker-compose.tls.yml` et `deploy/` (HTTPS), `docs/`, `.github/` (CI : une tâche backend, une tâche frontend),
`.env.example`, `lancer.cmd`, l'environnement Python `.venv` et les données sous licence (hors Git).

## 1. Démarrage rapide

**Lancement complet en une commande (CMD, à la racine du projet) :**

```
lancer.cmd
```

Ce script démarre la base PostgreSQL, l'API (port 8002) et l'interface (http://localhost:5173), avec le pack v1.2 s'il
est présent. Tout dans Docker (interface sur http://localhost:8080) : `docker compose up -d --build`.

Sauvegarde et restauration de la base (la restauration va par défaut dans une base séparée) :

```
backend\scripts\sauvegarder_base.cmd
backend\scripts\restaurer_base.cmd sauvegardes\fichier.dump
```


```bash
python3.12 -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r backend/requirements-core.txt
cd backend                                     # toutes les commandes Python suivantes : depuis backend/

ruff check .                                   # lint
pytest                                         # tests + couverture (seuil 75 %)

streamlit run dashboard/panel_quant.py         # panneau D7 (pack réel ES par défaut)
ENVIRONMENT=pack uvicorn main:app --port 8002  # API FastAPI sur le pack réel (Windows : set ENVIRONMENT=pack)
python -m scripts.generer_rapport_backtest     # rapport D3 reproductible -> docs/rapport_backtest_ES_v1.0.md
```

Modes de l'API (`ENVIRONMENT`) : `dev` / `pack` = ES depuis le pack gelé (v1.0 versionné, ou v1.2 via `DINIKA_PACK_DIR` ; SHA-256 vérifié), GOLD
synthétique seulement si `DINIKA_AUTORISER_SYNTHETIQUE=1` · `prod` = API de la Piste Data. En `prod`, l'historique vient de
`GET /marche/{id}/series?horizon=1d` (variable `PISTE_DATA_API_URL`). Les nouvelles bougies arrivent par le relais
`python -m data.flux_bougies --instrument ES` : il écoute `WebSocket /stream/{id}` de la Piste Data (`PISTE_DATA_WS_URL`)
et transmet chaque bougie nouvelle et clôturée à `POST /bougie/{id}` du service Quant (`QUANT_API_URL`) — D-036. Documentation interactive : `http://localhost:8002/docs`.

Docker : `docker compose up --build` (HTTP) ou `docker compose -f docker-compose.tls.yml up --build` (HTTPS via Caddy).

### PostgreSQL, modèle d'apprentissage et interface React (D-042 à D-044)

Commandes CMD Windows, depuis la racine du dépôt :

```bat
:: Base PostgreSQL (Docker Desktop démarré)
docker compose up -d base-quant

:: Backend : API branchée sur la base
cd backend
set DINIKA_DATABASE_URL=postgresql+psycopg://dinika:dinika@localhost:5432/dinika_quant
set DINIKA_PACK_DIR=..\Reponse_Data_2026-10-26\quant_pack_ES_v1.2
set ENVIRONMENT=pack
..\.venv\Scripts\python.exe -m uvicorn main:app --port 8002

:: Interface React (second terminal) : http://localhost:5173
cd frontend
npm install
npm run dev

:: Évaluation du filtre d'apprentissage (depuis backend\) : docs/evaluation_ml_ES.md
..\.venv\Scripts\python.exe -m scripts.evaluation_ml
```

Pour utiliser le pack v1.2, définir `DINIKA_PACK_DIR`. Ce pack est conservé hors Git.

Sans `DINIKA_DATABASE_URL`, le service tourne comme avant et les routes `/historique/*` répondent 503.

Nouvelles routes :
- `GET /instruments` (paramètres lus par l'interface, D-046) ;
- `GET /historique/backtests` ;
- `GET /historique/backtests/{id}/trades` ;
- `GET /historique/signaux/{id}` ;
- `GET /historique/simulation` ;
- `GET /historique/campagnes/{id}` ;
- `GET /historique/resume` (nombre de lignes par table) ;
- `GET /ml/evaluation/{id}` ;
- `GET /bougies/{id}`.

Le panneau Streamlit reste disponible en secours.

### Tableau de bord D7 et paper-trading D8 (D-047 à D-050)

L'onglet **Démonstration** suit une décision de la donnée à la simulation, en 6 étapes et avec les valeurs du moteur. Chaque onglet a son adresse directe, par exemple `http://localhost:5173/#simulation`. Le rejeu de campagne se trouve dans l'onglet Paper-trading.

| Route | Rôle |
|---|---|
| `GET /health` | état de l'API et du stockage (`ok`, `desactive`, `injoignable`) |
| `GET /dashboard/{id}` | synthèse D7 : marché, risque, alertes, décision, simulation |
| `GET /simulation/signal-fusionne/{id}` | Signal fusionné de la Piste IA, ou décision « technique seule » si elle est absente |
| `POST /simulation/decision-fusionnee/{id}` | trace cette décision dans le journal D8 |
| `GET /simulation/hors-echantillon/{id}?taille=250` | campagne D8 rejouée sur les bougies les plus récentes |

Une base PostgreSQL arrêtée ne bloque aucun calcul : l'état passe à `injoignable`, et le journal D8 est recopié en base
au retour de la connexion. Sans `PISTE_IA_API_URL`, D8 fonctionne en mode dégradé « technique seule » (IA10).

Tests de stockage sur un vrai PostgreSQL (facultatifs en local, actifs en CI) :

```
cd backend
set DINIKA_TEST_POSTGRES_URL=postgresql+psycopg://dinika:dinika@localhost:5432/dinika_quant
..\.venv\Scripts\python.exe -m pytest tests\test_stockage_postgresql.py --no-cov
```

## 2. Ce que fait chaque livrable

| Livrable | Où | Ce qui est vérifié |
|---|---|---|
| D2 indicateurs | `indicators/` | SMA, EMA, RSI, MACD, ATR en batch **et** en incrémental à coût constant (< 5 s) ; recoupement avec le CSV de la Piste Data |
| D3 walk-forward | `backtest/`, `strategy/` | Fenêtres [train][test] ; calibration du multiplicateur ATR sur train seulement ; résultat issu des seules fenêtres test ; déterministe ; rapport reproductible |
| D4 risque | `risk/` | Taille en **entier** de contrats ; stop-loss / take-profit par ATR, distance du stop arrondie au tick supérieur (D-045) ; perte maximale **par trade** (1 % nominal, voir D-021) ; pour ES : exposition d'un trade ≤ 100 % du capital, coupe-circuit de perte globale à 10 % (D-028), commission 5 $ par contrat (D-031) — D-034 ; plafond par portefeuille (`paper_trading/portfolio.py`, 3,0 × capital) ; paramètres de risque dans `config/` |
| D7 panneau | `dashboard/` | Synthèse < 3 s (mesurée sur le pack réel) ; walk-forward 250/60 sur le pack réel, comme le rapport D3 (60/20 sur les fixtures courtes) ; bandeau d'avertissement en haut de page ; origine des données affichée ; synthèse en cache, recalculée dès qu'une bougie utilisée change (empreinte SHA-256) ; message explicite au lieu d'une erreur sur un historique trop court |
| D8 paper-trading | `paper_trading/` | Paper-trading en direct (`/simulation/decision`, `/simulation/journal`, `/simulation/performance`) : ordre exécuté à la bougie d'après, journal persistant relu au démarrage (D-037) ; validation hors-échantillon sur plusieurs instruments (250 bougies par défaut) ; mêmes règles de coût et de risque que D3 ; aucun ordre réel |
| Transverse | `audit/`, `integration/`, `main.py` | Journal d'audit JSON avec identifiant d'exécution ; SHA-256 du dataset vérifié avant tout calcul ; clés en variables d'environnement |

Architecture détaillée : `docs/architecture.md`. Méthodologie : `docs/methodology.md`.

## 3. Données et traçabilité

Dataset officiel `DINIKA_ES_QUANT_PACK_v1_0` (ES, quotidien, 4453 bougies, 2012-02-29 → 2026-09-13), **gelé**,
SHA-256 `23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac`.

- `integration/pack_repository.py` recalcule le SHA-256 avant tout chargement ; en cas d'écart le pipeline
  s'arrête (`ErreurIntegritePack`, HTTP 503 côté API) plutôt que de calculer sur un fichier modifié.
- Les valeurs manquantes (`open_interest`, `settlement_price`) restent `None` : jamais imputées.
- Les 744 dimanches du dataset sont conservés : aucun filtre par jour de semaine.
- Chaque résultat (API `/provenance/{instrument}`, journal d'audit, rapport) porte la version du dataset
  et son SHA-256. L'origine annoncée (`reel_gele` / `synthetique`) suit la source **réellement** lue.
- Le SHA-256 est comparé au manifest **et** à l'empreinte officielle épinglée dans `config/instruments.py`
  (D-024) : un CSV et un manifest modifiés ensemble sont refusés.
- GOLD ne dispose d'aucun pack réel : il n'existe qu'en fixtures synthétiques et n'est jamais présenté comme réel.
  L'API le refuse (HTTP 403) sauf si `DINIKA_AUTORISER_SYNTHETIQUE=1` (D-025).
- Le flux incrémental D2 refuse une bougie déjà vue, plus ancienne ou d'un autre instrument (D-026).

Journal d'audit (`logs/audit.jsonl`, une ligne JSON par événement, en ajout seulement) :

- chaque ligne porte un `id_execution` ; une requête HTTP est une exécution, et l'identifiant est renvoyé dans
  l'en-tête `X-Id-Execution` (un appelant peut fournir le sien : lettres, chiffres, `-` et `_`, 64 caractères au plus) ;
- un refus du pack est tracé avant l'erreur (`rejet_integrite_pack` : motif, nom du fichier, empreintes attendue et
  obtenue ; jamais de chemin local) ;
- `GET /backtest/{instrument}` et `POST /backtest` écrivent une ligne `trade_simule` par trade de la zone TEST
  (entrée, sortie, `motif_sortie` = `stop`, `stop_gap` ou `take_profit`, taille, PnL), plus une ligne pour la position
  éventuellement non clôturée en fin de données ;
- une erreur interne (HTTP 500) est tracée avec son statut et le seul nom du type d'erreur : jamais le message, la
  trace, les paramètres ni le contenu de la requête.

## 4. Résultats de référence (pack réel ES v1.2)

Le pack **v1.2** (jours de roll corrigés, 4 512 bougies, 2012-02-29 → 2026-09-13) est la référence du mémoire (D-040).
Il est conservé hors Git (licence DA6) et désigné par `DINIKA_PACK_DIR`. Les tests automatisés tournent sur le pack
v1.0, seul versionné.

Stratégie de référence volontairement simple (croisement Close / SMA-20, long seul). Capital virtuel
**2 000 000 $** (D-012), contrat standard, 1 % de risque par trade, taille en contrats entiers (D4), commission de 5 $,
stop arrondi au tick de 0,25 (D-045). Sharpe annualisé sur rendements journaliers de l'equity (`√252`), drawdown sur la
courbe d'equity en dollars (D-009). Détail : `docs/rapport_backtest_ES_v1.2.md`.

| Train / Test | Trades | Taux de réussite | Sharpe (annualisé √252) | Drawdown max (equity) |
|---:|---:|---:|---:|---:|
| 60 / 20 | 96 | 41,7 % | 0,397 | 8,4 % |
| **250 / 60** | **86** | **45,3 %** | **0,602** | **6,4 %** |
| 500 / 120 | 81 | 42,0 % | 0,385 | 7,6 % |

Pour comparaison, le pack v1.0 donne 90 trades, 44,4 %, un Sharpe de 0,533 et 6,1 % de drawdown en 250/60
(`docs/rapport_backtest_ES_v1.0.md`). Analyse des jours de roll : `docs/analyse_sensibilite_roll_ES_v1.2.md`.

**Comparaison honnête (T5)** : sur la même zone TEST 250/60, acheter et conserver sans levier donne +393,3 %, un
Sharpe de **0,702** et un drawdown de **35,1 %**. La stratégie fait moins bien en rendement ajusté du risque, avec un
drawdown cinq fois plus faible.

**Filtre d'apprentissage automatique (D-043)** : AUC de 0,458 (régression logistique) et 0,470 (gradient boosting),
sous le hasard (0,5). Le filtre n'est pas retenu pour le signal. Détail : `docs/evaluation_ml_ES_v1.2.md`.

Ces chiffres **valident l'outillage et le protocole hors-échantillon**, pas une stratégie rentable : un Sharpe
de 0,60 représente environ deux erreurs-types sur 14,5 ans, pour une seule règle et un seul instrument. Une
performance passée ne préjuge pas des performances futures, et le projet ne promet aucun gain.

## 5. Limites assumées et points à présenter à l'encadreur

Détail numéroté dans `docs/decisions.md`. Depuis le 2026-10-23, les points qui attendaient l'encadreur sont tranchés
**par raisonnement** par la Piste Quant (D-034) : ils s'appliquent, restent à lui présenter, et il peut les modifier.

- **D-012 — Capital et ES : tranché.** Capital virtuel configurable (argument explicite → variable
  d'environnement `DINIKA_CAPITAL_VIRTUEL` → défaut par instrument), contrat ES standard, 1 % de risque,
  sizing automatique inchangés. Défaut d'ES fixé à 2 000 000 $ (résultat mécanique de ces règles sur
  l'historique réel, pas un choix libre). Le panneau explique toujours un « 0 contrat » avec les chiffres
  si l'utilisateur choisit lui-même un capital plus faible.
- **D-009 — Métriques : tranché.** Sharpe = rendements journaliers de l'equity, annualisé par `√252`.
  Drawdown = chute maximale de l'equity en dollars (capital réel, taille entière, coûts de transaction).
- **D-003 — ATR/RSI** : convention de Wilder retenue (D-034) ; le CSV de la Piste Data (moyenne simple) diffère ; D2 reste indépendant.
- **D-023 — Positions continues entre fenêtres TEST** (D-034) ; **D-007** : seule la position encore
  ouverte à la fin des données n'est pas comptée (D-034).
- **D-020 — Bougie d'entrée testée** contre le stop et le take-profit (D-034 : l'ignorer serait une hypothèse favorable).
- **D-021 — Risque par trade** : le dimensionnement vise 1 % du capital courant ; mesuré sur le PACK ES (k = 2,5), la pire perte est de 1,02 % du capital courant.
- **D-028 — Perte maximale globale** : coupe-circuit (`risk/perte_globale.py`) à 10 % pour ES (D-034), appliqué
  par D3 et par le portefeuille D8 ; ne se déclenche pas sur l'historique ES.
- **D-029 — Panneau D7** : capital proposé par défaut = capital de l'instrument (2 000 000 $ pour ES).
- **D-030 — Contrat « Signal quantitatif » v1.1.0** : `/signal` transmet `signal_entree`,
  `taux_reussite_historique` (walk-forward 250/60, protocole joint) et `niveau_risque` (volatilité relative).
  Fiche pour la Piste IA : `docs/contrat_signal_quantitatif.md` — à relire avec elle avant gel.
- **D-031 — Commission par contrat** : 5 $ par contrat aller-retour pour ES (D-034, ordre de grandeur ; source précise
  à citer dans le mémoire).
- **D-032 — Routes de l'offre §2.7** : `GET /indicateurs/catalogue`, `GET /indicateurs/{id}?horizon=`,
  `POST /backtest` + `GET /backtest/{id}/rapport`, `GET /risque/{id}/position`, `GET /risque/alertes`.

Dossier de recette J3 (décisions à valider) : `docs/dossier_recette_J3.md` ; demandes aux autres pistes et
grille de revue croisée : `docs/demandes_coordination.md`. Journal de travail : `docs/journal_travail.md`.
- **D-022 — Portefeuille aligné sur D3** : le portefeuille reproduit exactement les trades de D3 pour un seul instrument ; le capital initial est désormais obligatoire.
- **TLS (D-008)** : configuration Caddy validée structurellement, **jamais exécutée sous Docker** — à faire avant la recette J5.
- **Intégration** avec `piste-data` / `piste-ia` : services encore en placeholder dans `docker-compose.yml`.
- Le panneau D7 travaille sur les 1000 dernières bougies du pack (le walk-forward complet dépasse 3 s) — D-011.
- **Alertes D7** (`dashboard/alertes.py`) : drawdown élevé, Sharpe très négatif, taille nulle, ATR
  indisponible, peu de trades, écart de réconciliation — chronométrées et testées sous 5 s (D-014). Seuils
  de travail, à valider comme les autres seuils du projet.
- **Disponibilité** : `HEALTHCHECK` Docker + `restart: unless-stopped` (D-014) rendent l'état mesurable et
  partiellement auto-réparant, sans démontrer un SLA de 99 % (dépend de l'hébergement).

## 6. Choix de bibliothèques

pandas / numpy (séries temporelles), pandas-ta (indicateurs, pur Python), pydantic v2 (contrat inter-pistes),
FastAPI + uvicorn (service), Streamlit (panneau), pytest / pytest-cov / ruff (qualité). **TA-Lib écartée** :
compilation C source de blocages sans bénéfice ici. **vectorbt** (backtest multi-instruments) n'est utilisée par
aucun module : elle reste dans `requirements-vectorbt.txt`, hors de l'image Docker et de la CI.
scikit-learn / statsmodels sont réservées à D9 (Piste Data).
