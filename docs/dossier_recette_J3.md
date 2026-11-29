# Dossier de recette J3 — Piste Quantitative (D2 · D3 · D4)

**Destinataire :** M. RANAIVOSOA Sandamampianina, encadreur professionnel (E PREST SOLUTIONS).
**Présenté par :** RASOARINIRINA Marie Violette, Piste 2 — Quantitatif.
**Date de préparation :** 2026-10-18 (UTC+3). **Jalon :** J3 — recette des cœurs de lot (planning : fin S8).
**Données :** pack `DINIKA_ES_QUANT_PACK_v1_0` (ES, quotidien, 4 453 bougies, 2012-02-29 → 2026-09-13),
SHA-256 `23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac`.

> Outil d'aide à la décision : aucune exécution d'ordre réel, aucune promesse de gain. Les résultats de backtest
> sont historiques et ne préjugent pas des performances futures.

**Mise à jour du 2026-10-23.** Les décisions V1 à V12 ont été tranchées par raisonnement par la Piste Quant
(`docs/decisions.md`, D-034) et appliquées : V1 (D-023), V2 (D-007), V3 (Wilder), V4, V8, V9, V10, V11 et V12 conservées ;
V5 = 10 % (ES), V6 = 100 % du capital (ES), V7 = 5 $ par contrat (ES). Elles restent à présenter à l'encadreur, qui peut
les modifier. Résultats 250/60 après D-034 : 90 trades, 44,4 %, Sharpe 0,529, drawdown 6,1 %. Les tableaux ci-dessous
sont ceux du 2026-10-18.

---

## Partie 1 — Décisions à valider (point 8)

Pour chaque décision : cocher une case et, si besoin, inscrire la valeur retenue. Le détail de chaque décision est
dans `docs/decisions.md`.

| N° | Décision | Proposition de la Piste Quant | Effet sur les résultats | Validation |
|---|---|---|---|---|
| V1 | **D-023** Positions continues entre fenêtres TEST du walk-forward | une position ouverte en fin de fenêtre continue sur la suivante (stops d'entrée conservés) | oui : 250/60 passe de 82 trades / 34,1 % / Sharpe 0,022 / DD 17,7 % à 90 / 44,4 % / 0,533 / 6,0 % | ☐ validé ☐ refusé ☐ autre : ____ |
| V2 | **D-007** Position encore ouverte à la toute fin des données | non comptée (une au plus) | marginal | ☐ validé ☐ la clôturer au dernier Close |
| V3 | **D-003** Convention ATR / RSI | D2 garde le lissage de Wilder (pandas-ta) ; le CSV de la Piste Data utilise une moyenne simple | aucun sur D2 tel quel | ☐ Wilder ☐ moyenne simple ☐ à voir avec la Piste Data |
| V4 | Grille de calibration du stop (D-027) | k ∈ {1,5 ; 2 ; 2,5 ; 3} × ATR, choisi sur TRAIN au meilleur Sharpe | référence actuelle | ☐ validée ☐ autre grille : ____ |
| V5 | **D-028** Perte maximale globale | coupe-circuit : aucune nouvelle entrée si perte ≥ X % depuis le plus haut du capital réalisé ; **désactivé** | aucun tant que X n'est pas fixé | X = ____ % ☐ laisser désactivé |
| V6 | Plafond d'exposition notionnelle par trade (`risk/exposure.py`) | **désactivé** | aucun tant que non fixé | ____ % du capital ☐ laisser désactivé |
| V7 | **D-031** Commission par contrat | 0 $ (spread de 0,5 point seul) | aucun tant que 0 | ____ $ par contrat aller-retour |
| V8 | **D-030** Niveau de risque transmis à la Piste IA | percentile de l'ATR / Close sur 250 séances ; faible < 0,33 ≤ modéré ≤ 0,66 < élevé | aucun sur le backtest | ☐ validé ☐ autres seuils : ____ |
| V9 | **D-030** Protocole du taux de réussite transmis | walk-forward 250/60 | — | ☐ validé ☐ autre : ____ |
| V10 | **D-025** Instruments synthétiques (GOLD) refusés par l'API par défaut | HTTP 403 sauf `DINIKA_AUTORISER_SYNTHETIQUE=1` | aucun | ☐ validé ☐ refusé |
| V11 | Plafond d'exposition du portefeuille D8 (commun, D-022) | 3,0 × capital, provisoire | D8 seulement | ☐ validé ☐ autre : ____ |
| V12 | **D-018** Prix ajustés par ratio (série continue du pack) | aucune reconversion ; PnL des années anciennes sous-estimés jusqu'à ~13 % | limite documentée | ☐ accepté ☐ demander une série brute à la Piste Data |

Décisions **déjà tranchées** par l'encadreur (rappel) : D-009 (Sharpe journalier √252, drawdown sur l'equity en
dollars), D-012 (capital configurable, 2 000 000 $ par défaut pour ES, contrat standard, 1 % de risque par trade).

---

## Partie 2 — Critères d'acceptation et preuves (point 12)

Critères : planning, feuille « Critères & Paramètres » ; rapport d'audit §5.2 et annexe A.2.

### D2 — Moteur d'indicateurs techniques
Critère : « mise à jour d'un indicateur < 5 s ; calcul incrémental ; valeurs reproductibles & testées ».

| Exigence | Preuve | Commande de vérification |
|---|---|---|
| SMA, EMA, RSI, MACD, ATR | `indicators/technical.py`, `indicators/incremental.py` | `pytest tests\indicators --no-cov` |
| Calcul incrémental à coût constant | `test_incremental.py::test_cout_de_mise_a_jour_est_constant_pas_croissant` | idem |
| Mise à jour < 5 s sur données réelles | `test_latence_d2.py` (rejeu des 4 453 bougies du pack) | idem |
| Reproductible : batch = incrémental | écart ≤ 2·10⁻¹² sur la dernière bougie ; `test_conventions.py` | idem |
| Flux protégé (doublon, retard, autre instrument refusés) | `test_integrite_flux_incremental.py` (D-026) | idem |

### D3 — Backtesting walk-forward
Critère : « hors-échantillon, déterministe ; métriques honnêtes (taux de réussite, Sharpe, drawdown max) ; rapport
reproductible ».

| Exigence | Preuve | Commande |
|---|---|---|
| Calibration sur TRAIN seulement, résultat sur TEST seulement | `test_calibration.py`, `test_continuite_fenetres.py` | `pytest tests\backtest --no-cov` |
| Aucune fuite du futur (décision au Close de t, entrée à l'Open de t+1) | `test_signaux_continus.py` | idem |
| Déterministe et reproductible sur le pack réel | `test_reference_pack_es.py` (valeurs exactes) | idem |
| Métriques définies et vérifiées à la main | `test_metrics.py` | idem |
| Rapport reproductible (version et SHA-256 du dataset) | `docs/rapport_backtest_ES_v1.0.md` | `python -m scripts.generer_rapport_backtest` |
| Protocole joint à chaque métrique | `test_contrat_signal_v1_1.py::test_le_walk_forward_joint_son_protocole` | `pytest tests\test_contrat_signal_v1_1.py --no-cov` |

Résultats de référence (capital 2 000 000 $, contrat ES standard, 1 % de risque, spread 0,5 point) :

| Train / Test | Trades | Taux de réussite | Sharpe (√252) | Drawdown max |
|---:|---:|---:|---:|---:|
| 60 / 20 | 103 | 42,7 % | 0,441 | 8,5 % |
| **250 / 60** | **90** | **44,4 %** | **0,533** | **6,0 %** |
| 500 / 120 | 85 | 44,7 % | 0,536 | 6,9 % |

Lecture : sur 14,5 ans, l'erreur-type du Sharpe annuel est d'environ 0,26 ; 0,53 en représente environ deux, pour une
seule règle et un seul instrument. Ces chiffres valident le protocole, pas une stratégie rentable.

### D4 — Gestion du risque
Critère : « dimensionnement selon risque paramétré ; stop-loss / take-profit via ATR ; exposition & perte max ; aucun
paramètre codé en dur ».

| Exigence | Preuve | Commande |
|---|---|---|
| Taille en contrats entiers, 1 % du capital courant | `risk/position_sizing.py` ; mesure D-021 : pire perte 1,02 % (coût inclus) | `pytest tests\risk --no-cov` |
| Stop / take-profit par ATR | `risk/stops.py` | idem |
| Exposition max et perte max | `risk/exposure.py`, `risk/perte_globale.py` — **désactivés en attente de V5 et V6** | idem |
| Paramètres dans `config/instruments.py` | risque, multiplicateur, grille, seuils, commission, plafonds | `pytest tests\test_config.py --no-cov` |
| Niveau de risque transmis à D6 | `risk/niveau_risque.py` | `pytest tests\test_contrat_signal_v1_1.py --no-cov` |

### Définition de « Terminé » (audit, annexe A.2)

| Condition | État au 2026-10-18 |
|---|---|
| Code versionné (Git) et exécutable par un tiers | commit de recette sur la branche `quant/recette-j3` (voir `git log`) — non poussé |
| Tests passés, couverture ≥ 75 % sur les moteurs | 465 tests réussis (passage complet du 2026-10-18 à 13:42) ; couverture 99 % |
| Tests de contrat en CI | `.github/workflows/ci.yml` présent ; exécution sur GitHub non encore vérifiée (nécessite un push) |
| Documentation minimale | `README.md`, `docs/decisions.md` (D-001 à D-032), `docs/methodology.md`, `docs/D3_processus.md`, `docs/contrat_signal_quantitatif.md`, `docs/journal_travail.md` |
| Revue par une autre étudiante | à faire (grille : `docs/demandes_coordination.md`, partie 3) |
| Reproductibilité walk-forward et métriques honnêtes | voir D3 ci-dessus |

### Vérification complète (CMD, racine du projet)

```
.venv\Scripts\python.exe -m pytest
.venv\Scripts\ruff.exe check .
.venv\Scripts\python.exe -m scripts.generer_rapport_backtest
```

---

## Partie 3 — Procès-verbal de recette J3

| Livrable | Décision | Réserves | Date | Signature encadreur |
|---|---|---|---|---|
| D2 — Indicateurs | ☐ accepté ☐ accepté avec réserves ☐ refusé | | | |
| D3 — Backtesting walk-forward | ☐ accepté ☐ accepté avec réserves ☐ refusé | | | |
| D4 — Gestion du risque | ☐ accepté ☐ accepté avec réserves ☐ refusé | | | |

Après la réunion, les valeurs retenues (V1 à V12) seront reportées dans `config/instruments.py` et `docs/decisions.md`,
le rapport D3 régénéré, et le procès-verbal consigné dans `docs/journal_travail.md`.
