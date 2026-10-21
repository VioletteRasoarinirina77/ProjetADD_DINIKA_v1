# DINIKA — Piste Quantitatif (D2 · D3 · D4)

Outil d'**aide à la décision** pour le trading sur contrats à terme (E PREST SOLUTIONS, ENI Fianarantsoa).
Aucune exécution d'ordre réel, aucune promesse de gain : un bandeau d'avertissement est affiché en
permanence dans le tableau de bord.

Cette piste fournit : les **indicateurs techniques** (D2), le **backtesting walk-forward** (D3) et la
**gestion du risque** (D4), plus la part commune **D7** (panneau) et **D8** (paper-trading hors-échantillon).

## 1. Démarrage rapide

```bash
python3.12 -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements-core.txt

ruff check .                                   # lint
pytest                                         # tests + couverture (seuil 75 %)

streamlit run dashboard/panel_quant.py         # panneau D7 (pack réel ES par défaut)
ENVIRONMENT=pack uvicorn main:app --port 8002  # API FastAPI sur le pack réel (Windows : set ENVIRONMENT=pack)
python -m scripts.generer_rapport_backtest     # rapport D3 reproductible -> docs/rapport_backtest_ES_v1.0.md
```

Modes de l'API (`ENVIRONMENT`) : `dev` / `pack` = ES depuis le pack gelé v1.0 (SHA-256 vérifié), GOLD
synthétique seulement si `DINIKA_AUTORISER_SYNTHETIQUE=1` · `prod` = API de la Piste Data. Documentation interactive : `http://localhost:8002/docs`.

Docker : `docker compose up --build` (HTTP) ou `docker compose -f docker-compose.tls.yml up --build` (HTTPS via Caddy).

## 2. Ce que fait chaque livrable

| Livrable | Où | Ce qui est vérifié |
|---|---|---|
| D2 indicateurs | `indicators/` | SMA, EMA, RSI, MACD, ATR en batch **et** en incrémental à coût constant (< 5 s) ; recoupement avec le CSV de la Piste Data |
| D3 walk-forward | `backtest/`, `strategy/` | Fenêtres [train][test] ; calibration du multiplicateur ATR sur train seulement ; résultat issu des seules fenêtres test ; déterministe ; rapport reproductible |
| D4 risque | `risk/` | Taille en **entier** de contrats ; stop-loss / take-profit par ATR ; perte maximale **par trade** (1 % nominal, voir D-021) ; plafond d'exposition par trade et perte maximale globale (D-028), tous deux désactivés par défaut ; plafond par portefeuille (`paper_trading/portfolio.py`, valeur provisoire) ; paramètres de risque dans `config/` |
| D7 panneau | `dashboard/` | Synthèse < 3 s (mesurée sur le pack réel) ; bandeau d'avertissement en haut de page ; origine des données affichée ; synthèse en cache, recalculée dès qu'une bougie utilisée change (empreinte SHA-256) ; message explicite au lieu d'une erreur sur un historique trop court |
| D8 paper-trading | `paper_trading/` | Journal horodaté ; courbe de capital ; zone hors-échantillon étanche ; aucun ordre réel |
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

## 4. Résultats de référence (pack réel ES v1.0)

Stratégie de référence volontairement simple (croisement Close / SMA-20, long seul). Capital virtuel
**2 000 000 $** (D-012, valeur par défaut de l'instrument ES — voir `docs/decisions.md`), contrat standard,
1 % de risque par trade, taille dimensionnée automatiquement en contrats entiers (D4). Sharpe annualisé
sur rendements journaliers de l'equity (`√252`), drawdown sur la courbe d'equity en dollars (D-009).
Détail et définitions : `docs/rapport_backtest_ES_v1.0.md`.

| Train / Test | Trades | Taux de réussite | Sharpe (annualisé √252) | Drawdown max (equity) |
|---:|---:|---:|---:|---:|
| 60 / 20 | 103 | 42,7 % | 0,441 | 8,5 % |
| 250 / 60 | 90 | 44,4 % | 0,533 | 6,0 % |
| 500 / 120 | 85 | 44,7 % | 0,536 | 6,9 % |

Chiffres après D-023 (positions continues entre fenêtres TEST, à valider). Avant : 250/60 donnait 82 trades,
34,1 %, Sharpe 0,022, drawdown 17,7 % — sous-estimation due aux positions ignorées en fin de fenêtre.

Ces chiffres **valident l'outillage et le protocole hors-échantillon**, pas une stratégie rentable : un Sharpe
de 0,53 représente environ deux erreurs-types sur 14,5 ans, pour une seule règle et un seul instrument. Une
performance passée ne préjuge pas des performances futures, et le projet ne promet aucun gain.

## 5. Limites assumées et points à valider avec l'encadreur

Détail numéroté dans `docs/decisions.md`.

- **D-012 — Capital et ES : tranché.** Capital virtuel configurable (argument explicite → variable
  d'environnement `DINIKA_CAPITAL_VIRTUEL` → défaut par instrument), contrat ES standard, 1 % de risque,
  sizing automatique inchangés. Défaut d'ES fixé à 2 000 000 $ (résultat mécanique de ces règles sur
  l'historique réel, pas un choix libre). Le panneau explique toujours un « 0 contrat » avec les chiffres
  si l'utilisateur choisit lui-même un capital plus faible.
- **D-009 — Métriques : tranché.** Sharpe = rendements journaliers de l'equity, annualisé par `√252`.
  Drawdown = chute maximale de l'equity en dollars (capital réel, taille entière, coûts de transaction).
- **D-003 — ATR/RSI** : D2 (lissage de Wilder) et le CSV de la Piste Data (moyenne simple) diffèrent ; D2 reste indépendant.
- **D-023 — Positions continues entre fenêtres TEST** (à valider) ; **D-007** : seule la position encore
  ouverte à la fin des données n'est pas comptée.
- **D-020 — Bougie d'entrée testée** contre le stop et le take-profit : à valider par l'encadreur (modifie les résultats de référence).
- **D-021 — Risque par trade** : le dimensionnement vise 1 % du capital courant ; mesuré sur le PACK ES (k = 2,5), la pire perte est de 1,02 % du capital courant.
- **D-028 — Perte maximale globale** : coupe-circuit codé (`risk/perte_globale.py`) mais désactivé par défaut ;
  la valeur de la limite est à fixer par l'encadreur.
- **D-029 — Panneau D7** : capital proposé par défaut = capital de l'instrument (2 000 000 $ pour ES).
- **D-030 — Contrat « Signal quantitatif » v1.1.0** : `/signal` transmet `signal_entree`,
  `taux_reussite_historique` (walk-forward 250/60, protocole joint) et `niveau_risque` (volatilité relative).
  Fiche pour la Piste IA : `docs/contrat_signal_quantitatif.md` — à relire avec elle avant gel.
- **D-031 — Commission par contrat** : paramètre prévu, 0 par défaut (valeur à fixer par l'encadreur).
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
