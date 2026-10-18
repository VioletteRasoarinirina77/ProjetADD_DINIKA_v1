# Journal de travail — Piste Quantitative DINIKA (D2 · D3 · D4)

Traces du travail de développement (distinctes du journal d'audit du logiciel `logs/audit.jsonl` et des
résultats de backtest). Fuseau horaire : **UTC+3 (heure d'Afrique de l'Est, Madagascar)**.

**Convention sur les heures.** Une heure suivie de « (mesurée) » provient d'une commande `date` exécutée au
moment de l'événement. Une heure précédée de « vers » est reconstituée à partir de la date de modification des
fichiers produits (`ls -la`) : elle situe l'événement, sans précision à la minute.

Réalisé avec l'assistance de Claude Code ; décisions prises par Marie Violette RASOARINIRINA (Piste Quant).
Aucun commit, push ni merge n'a été effectué pendant ces événements.

---

## JT-001 — Audit en lecture seule de la Piste Quant
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-17, 21:05 (mesurée, lancement de la suite de tests) |
| Phase / objectif | Phase 1-3 (inventaire, audit, comparaison aux exigences) : état, architecture et flux D2/D3/D4 |
| Fichiers / modules | lecture : `docs/references/*` (offre technique V2.0, rapport d'audit v3.0, planning, canevas M2), pack ES v1.0, `docs/`, tout le code D2/D3/D4, `main.py`, `dashboard/`, `paper_trading/` |
| Action | Extraction du texte des références dans un dossier temporaire hors dépôt ; lecture du code ; tests ; script de mesure en lecture seule (hors dépôt) |
| Motif | Demande d'analyse de l'état du code au regard des documents de référence |
| Décision / validation | Aucune modification (phase lecture seule) |
| Commandes | `.venv\Scripts\python.exe -m pytest` ; `.venv\Scripts\ruff.exe check .` ; `pytest scripts\test_source_unique.py --no-cov` ; script de mesure D-007 / cohérence D2 |
| Résultat et preuve | 376 tests réussis, couverture 99,17 % ; ruff sans erreur ; résultats de référence du README reproduits exactement ; D2 batch = incrémental sur la dernière bougie (écart ≤ 2·10⁻¹²) ; `scripts/test_source_unique.py` en erreur d'import (`VARIABLE_ENV_SYNTHETIQUE` inexistant) et hors `testpaths` |
| Tests | exécutés et réussis : 376 ; exécuté et échoué : `scripts/test_source_unique.py` (collecte) |
| Constats / suites | A1 biais D-007 (positions ignorées en fin de fenêtre : 42 pour 82 trades en 250/60) ; A2 contrat « Signal quantitatif » incomplet pour D6 ; A3 garde-fou source unique inactif ; A4 perte globale absente et paramètres hors `config/` ; A5 `POST /bougie` non chronologique ; A6-A10 points mineurs |

## JT-002 — Correction A1 : positions continues entre fenêtres TEST (D-023)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-17, vers 21:30 (fuseau vérifié à 21:36 (mesurée) pendant la rédaction de D-023) |
| Phase / objectif | Phase 6 (correction) : supprimer le biais de sélection de D-007 dans le walk-forward |
| Fichiers | `backtest/simulator.py` (nouvelle `simuler_trades_detaille`), `backtest/walk_forward.py`, `backtest/equity.py` (docstring), `scripts/generer_rapport_backtest.py`, `tests/backtest/test_continuite_fenetres.py` (nouveau), `tests/backtest/test_reference_pack_es.py`, `docs/decisions.md`, `docs/methodology.md`, `docs/D3_processus.md`, `README.md`, `docs/rapport_backtest_ES_v1.0.md` (régénéré) |
| Action | Zone TEST simulée d'un seul tenant ; recalibration du multiplicateur ATR au début de chaque fenêtre sur son seul TRAIN ; positions ouvertes conservées avec leurs stops d'entrée |
| Motif | Positions ignorées majoritairement gagnantes : taux de réussite et Sharpe biaisés (destinés à D6) |
| Décision / validation | Option « continuité » choisie par M. V. RASOARINIRINA parmi 3 ; **validation de l'encadreur : à obtenir** (les chiffres de référence changent) |
| Commandes | `pytest --no-cov` ; `pytest tests\backtest --no-cov` ; `python -m scripts.generer_rapport_backtest` ; script de statistiques 250/60 (hors dépôt) |
| Résultat et preuve | 250/60 : 82 → 90 trades, réussite 34,1 % → 44,4 %, Sharpe 0,022 → 0,533, drawdown 17,7 % → 6,0 % ; 36 trades franchissent une frontière ; rapport régénéré |
| Tests | exécutés et réussis : 381 (dont 6 nouveaux) ; non vérifié : échec des nouveaux tests sur l'ancien code (pas de `git stash`, pour préserver les modifications existantes) |
| Risques / suites | Sharpe ≈ 2 erreurs-types : pas une preuve de rentabilité future ; la calibration simule toujours chaque TRAIN isolément |

## JT-003 — Correction A5 : flux incrémental D2 chronologique (D-026)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-17, vers 21:50 (fichier de test modifié à 21:52) |
| Phase / objectif | Phase 6 : empêcher qu'une bougie en double, en retard ou d'un autre instrument fausse les indicateurs |
| Fichiers | `indicators/incremental.py`, `tests/indicators/test_integrite_flux_incremental.py` (nouveau) |
| Action | `EtatIndicateurs` mémorise `instrument_id` et `dernier_timestamp` ; `mettre_a_jour` lève `ValueError` (HTTP 422 côté API) sans modifier l'état |
| Motif | Défaut confirmé à la lecture du code (aucun contrôle) |
| Décision / validation | Correction de défaut, aucune règle quantitative modifiée |
| Commandes | `pytest tests\indicators tests\test_api_incremental.py tests\test_api_erreurs.py tests\test_api.py --no-cov` |
| Résultat et preuve | 85 réussis |
| Tests | 6 nouveaux tests, dont un via l'API |
| Suites | Une correction de bougie passée exige de rechauffer l'état depuis l'historique corrigé |

## JT-004 — Correction A3 : garde-fou « source unique » (D-024, D-025)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-17, vers 21:55 (fichiers modifiés à 21:57) |
| Phase / objectif | Phase 6 : rendre exécutable le test source unique et fermer la faille « CSV + manifest modifiés ensemble » |
| Fichiers | `config/instruments.py`, `integration/pack_repository.py`, `main.py`, `dashboard/panel_quant.py`, `scripts/generer_rapport_backtest.py`, `conftest.py` (nouveau), `.env.example`, `docker-compose.yml`, `docker-compose.tls.yml`, `README.md` ; `scripts/test_source_unique.py` **déplacé** vers `tests/test_source_unique.py` |
| Action | Empreinte SHA-256 officielle épinglée (D-024) ; GOLD synthétique refusé par l'API (HTTP 403) sauf `DINIKA_AUTORISER_SYNTHETIQUE=1` (D-025) ; entrée ES inutilisée retirée des fixtures de `main.py` ; chemin du pack défini une seule fois |
| Motif | Test jamais exécuté ; références du test non concordantes avec `decisions.md` |
| Décision / validation | Refus de GOLD par défaut et déplacement du test : choix de M. V. RASOARINIRINA ; **D-025 à valider par l'encadreur** |
| Commandes | `ruff check .` ; `pytest` ; `pytest tests\test_deploiement_tls.py --no-cov` |
| Résultat et preuve | 408 réussis puis 6 réussis (déploiement) ; couverture 99 % |
| Tests | `tests/test_source_unique.py` collecté et réussi ; `conftest.py` autorise explicitement le synthétique pour la suite |
| Risques / suites | Un déploiement Docker refuse désormais GOLD tant que la variable vaut 0 ; le panneau Streamlit et D8 ne sont pas concernés |

## JT-005 — Correction A4 (partie 1) : grille de calibration dans `config/` (D-027)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-17, vers 22:00 (fichiers de test modifiés à 22:00) |
| Phase / objectif | Phase 6 : critère D4 « aucun paramètre codé en dur » |
| Fichiers | `config/instruments.py`, `backtest/walk_forward.py`, `tests/backtest/test_grille_calibration_config.py` (nouveau), `tests/backtest/test_continuite_fenetres.py` |
| Action | `ParametresRisque.candidats_multiplicateur_atr` (valeurs inchangées, validées > 0) ; constante conservée en lecture seule |
| Motif | Grille écrite dans le code du backtest |
| Décision / validation | Valeurs inchangées ; valeurs de la grille toujours à valider par l'encadreur |
| Commandes | `ruff check .` ; `pytest` |
| Résultat et preuve | 413 réussis ; `test_reference_pack_es.py` inchangé, donc résultats identiques |
| Constats / suites | Contradiction relevée entre D-011 (capital D-012 dans le panneau) et le code (10 000 $) : soumise à décision (voir JT-007) |

## JT-006 — A4 (partie 2) : coupe-circuit de perte maximale globale (D-028)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, vers 10:25 (fichiers créés à 10:25 et 10:26) |
| Phase / objectif | Phase 6 : critère D4 « exposition & perte max » |
| Fichiers | `risk/perte_globale.py` (nouveau), `config/instruments.py`, `backtest/simulator.py`, `tests/risk/test_perte_globale.py` (nouveau), `docs/methodology.md`, `docs/D3_processus.md`, `README.md` |
| Action | Aucune nouvelle entrée si la perte depuis le plus haut du capital réalisé atteint X % ; positions ouvertes conservées ; reprise sous la limite |
| Motif | Seule la perte par trade (1 %) existait |
| Décision / validation | Option « prévue mais désactivée » choisie par M. V. RASOARINIRINA ; **valeur X à fixer par l'encadreur** |
| Commandes | `ruff check .` ; `pytest tests\risk tests\backtest --no-cov` ; `pytest` |
| Résultat et preuve | 109 puis 425 réussis ; résultats de référence inchangés (limite désactivée) |
| Risques / suites | `paper_trading/portfolio.py` (D8 commun) n'applique pas encore la règle : à aligner avec les autres pistes avant toute activation |

## JT-007 — Capital par défaut du panneau D7 (D-029)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, vers 10:30 |
| Phase / objectif | Phase 6 : résoudre la contradiction D-011 / code |
| Fichiers | `dashboard/panel_quant.py`, `dashboard/synthese.py`, `risk/position_sizing.py` (constante inutilisée supprimée), `tests/dashboard/test_synthese.py`, `tests/dashboard/test_panneau_streamlit.py`, `docs/decisions.md`, `README.md` |
| Action | Capital proposé = `resoudre_capital_virtuel(instrument)` (2 000 000 $ pour ES) ; les tests « 0 contrat » saisissent 10 000 $ explicitement |
| Motif | Ouvert sans réglage, le panneau affichait « 0 contrat » sur ES |
| Décision / validation | « Corriger le code » : choix de M. V. RASOARINIRINA |
| Commandes | `ruff check .` ; `pytest` |
| Résultat et preuve | 425 réussis ; `panel_quant.py` et `synthese.py` couverts à 100 % |
| Suites | Aucune |

## JT-008 — Rédaction du présent journal
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, 10:35 (mesurée) |
| Phase / objectif | Traçabilité exigée par CLAUDE.md §5 |
| Fichiers | `docs/journal_travail.md` (nouveau) |
| Action | Consignation des événements JT-001 à JT-007 à partir des résultats de commandes observés pendant la session |
| Décision / validation | Emplacement choisi par défaut (non précisé par l'utilisatrice) : déplaçable |
| Tests | non applicable |
| Suites | Passage au contrat « Signal quantitatif » (champs `taux_reussite_historique`, `niveau_risque`, signal d'entrée) : à présenter à la Piste IA (Oly Arimanana) avant gel |

## JT-009 — Contrat « Signal quantitatif » v1.1.0 (D-030, audit A2)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, de 10:40 environ à 12:22 (mesurée en fin d'événement) |
| Phase / objectif | Phase 6, puis préparation de la phase 8 (interfaces avec la Piste IA) : transmettre à D6 les valeurs que D3/D4 calculent déjà |
| Fichiers | `contracts/schemas.py`, `config/instruments.py` (`ParametresSignalQuantitatif`), `risk/niveau_risque.py` (nouveau), `strategy/rules.py`, `indicators/incremental.py`, `backtest/walk_forward.py`, `services/quant_engine.py`, `dashboard/synthese.py`, `main.py`, `tests/test_contrat_signal_v1_1.py` (nouveau), `tests/backtest/test_continuite_fenetres.py`, `docs/contrat_signal_quantitatif.md` (nouveau), `docs/decisions.md`, `README.md` |
| Action | Ajout des champs facultatifs `version_contrat`, `signal_entree`, `taux_reussite_historique`, `niveau_risque`, `evaluation_risque` et du protocole de validation ; règle d'achat partagée entre le backtest et le flux temps réel |
| Motif | Offre technique §2.4 (D3 → D6, D4 → D6) ; `/signal` renvoyait `validation = None` sans signal d'achat |
| Décision / validation | Niveau de risque par volatilité relative (fenêtre 250, seuils 0,33 / 0,66) et taux en 250/60 : choix de M. V. RASOARINIRINA ; **relecture par la Piste IA (Oly Arimanana) et validation des paramètres par l'encadreur : à faire** |
| Commandes | `ruff check .` ; `pytest tests\test_contrat_signal_v1_1.py --no-cov` ; `pytest tests\dashboard --no-cov` ; `pytest` ; script d'exemple `/signal/ES` (hors dépôt) |
| Résultat et preuve | 439 réussis, couverture 99 % ; `/signal/ES` : `version_contrat 1.1.0`, `signal_entree false`, taux 0,444 (protocole 250/60, 70 fenêtres), `niveau_risque faible` (percentile 0,116) ; signal incrémental = backtest sur 4 453 bougies (247 signaux) ; premier appel 3,16 s |
| Tests | exécutés et réussis : 14 nouveaux ; **exécuté et échoué une fois** : `test_le_panneau_es_reel_explique_pourquoi_la_taille_est_zero` lors d'un passage anormalement long (512 s), puis réussi seul (14 s) et dans deux passages complets : échec intermittent non reproduit, cause non établie (charge de la machine probable) ; un échec de `test_post_bougie…` venait du test lui-même (corps de requête mal envoyé), corrigé |
| Risques / suites | Durées de la suite variables (1 à 6 min) selon la charge de la machine ; le panneau D7 garde un walk-forward 60/20 (protocole joint) ; présenter `docs/contrat_signal_quantitatif.md` à la Piste IA |

## JT-010 — Plan d'achèvement : commission (D-031), routes de l'offre (D-032), dossiers de validation
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, de 12:50 environ à 13:42 (mesurée au dernier passage des tests) |
| Phase / objectif | Phases 6 à 9 : points 2 et 3 du plan (code), préparation des points 8 à 12 (validations par d'autres personnes) |
| Fichiers | `config/instruments.py`, `backtest/simulator.py`, `contracts/schemas.py` (`IndicateursHorodates`, `PositionRisque`), `main.py` (6 routes), `dashboard/synthese.py`, `dashboard/panel_quant.py`, `tests/test_api_routes_offre.py` (nouveau), `tests/backtest/test_commission.py` (nouveau), `docs/decisions.md`, `README.md`, `docs/dossier_recette_J3.md` (nouveau), `docs/demandes_coordination.md` (nouveau) |
| Action | Commission par contrat (0 par défaut) ; routes `/indicateurs/catalogue`, `/indicateurs/{id}`, `POST /backtest`, `/backtest/{id}/rapport`, `/risque/{id}/position`, `/risque/alertes` ; dossier de recette J3 (12 décisions à valider, preuves, PV) ; demandes aux Pistes Data et IA ; grille de revue croisée |
| Motif | Grille d'avancement : écarts avec l'offre §2.7 et coûts simplifiés ; DoD de l'audit (A.2) |
| Décision / validation | Points 1-3 et 8-12 demandés par M. V. RASOARINIRINA. Points 8-12 : **documents préparés uniquement**, les validations restent à obtenir (encadreur, Piste Data, Piste IA, relectrice) |
| Commandes | `ruff check .` ; `pytest tests\test_api_routes_offre.py tests\backtest\test_commission.py --no-cov` ; `pytest` |
| Résultat et preuve | 465 réussis, couverture 99 % ; résultats de référence inchangés (commission 0) |
| Tests | 27 nouveaux (24 routes, 3 commission) ; aucun échec |
| Risques / suites | Rapports `POST /backtest` en mémoire (100 au plus, perdus au redémarrage) ; D8 (`paper_trading/`) n'applique ni commission ni coupe-circuit : à aligner avant activation |

## JT-011 — Commit de recette (point 1)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, vers 13:45 |
| Phase / objectif | DoD « code versionné » : commit local, sans push |
| Action | Création de la branche `quant/recette-j3` depuis `main` (b7cd32e) et commit de l'ensemble des modifications, y compris celles présentes avant la session |
| Exclusion | `docs/references/` non commité : documents de référence externes, dont un mémoire d'un autre étudiant contenant des données personnelles (CV, téléphone) |
| Décision / validation | Commit demandé explicitement par M. V. RASOARINIRINA (point 1) ; **aucun push** |
| Résultat et preuve | voir `git log -1` |

---

### État récapitulatif au 2026-10-18 13:45

| Point | Statut |
|---|---|
| A1 / D-023 positions continues | Terminé (code) — **À valider** (encadreur) |
| A3 / D-024, D-025 | Terminé — D-025 **À valider** |
| A4 / D-027, D-028, D-029 | Terminé — valeur de D-028 **À valider** |
| A5 / D-026 | Terminé |
| A2 / D-030 contrat Signal quantitatif v1.1.0 | Terminé côté Quant — **À valider** (Piste IA, encadreur) |
| D-031 commission, D-032 routes de l'offre | Terminé — valeur de la commission **À valider** |
| Code versionné (commit local) | Terminé — push **À faire** (sur accord) |
| Recette J3, demandes Data / IA, revue croisée | Documents prêts — **À valider** par les personnes concernées |
| A6-A10 (mineurs) | À faire |
| Paramètres D8 dans `paper_trading/` | À faire (travail commun) |
