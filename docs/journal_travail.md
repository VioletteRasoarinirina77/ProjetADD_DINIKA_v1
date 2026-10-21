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
| Tests | exécutés et réussis : 381 (dont 5 nouveaux) ; non vérifié : échec des nouveaux tests sur l'ancien code (pas de `git stash`, pour préserver les modifications existantes) |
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
| Tests | 26 nouveaux (23 routes, 3 commission) ; aucun échec |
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

## JT-012 — Documents de validation publiés pour l'encadreur et les deux pistes
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, après JT-011 |
| Phase / objectif | Phases 8-9 : remettre le dossier de recette J3 à l'encadreur et les demandes aux Pistes Data et IA |
| Action | Trois documents partageables (Claude Docs, privés tant que non partagés) reprenant `docs/dossier_recette_J3.md` et `docs/demandes_coordination.md` (parties 1 et 2), avec listes déroulantes de décision ou de statut et colonnes de réponse |
| Liens | Dossier de recette J3 : https://claude.ai/artifact/Tm1hN2D6czk7rXm8eXrn27 · Demandes à la Piste Data : https://claude.ai/artifact/WP2RzafXc3Xy9TcEz47zYv · Relecture du contrat par la Piste IA : https://claude.ai/artifact/6L9j5T6MxjXLy4oCGvjXDG |
| Décision / validation | Remise demandée par M. V. RASOARINIRINA ; **partage et envoi des liens : à faire par elle** (aucun message envoyé par l'assistant) |
| Suites | Reporter les réponses (V1-V12, DA1-DA5, IA1-IA6) dans le code et `docs/decisions.md` |

## JT-013 — Proposition de stockage du journal de paper-trading D8
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, vers 15:00 |
| Phase / objectif | Phase 8 (interfaces avec Data et IA) : préparer la décision de stockage du journal D8 (travail commun) |
| Faits vérifiés | D8 ne conserve son journal qu'en mémoire (`paper_trading/simulator.py::JournalTrade`, `portfolio.py::TradeRejete`) ; offre §2.6 : PostgreSQL + TimescaleDB opéré par la Piste Data, « Piste 2 et Piste 3 y accèdent uniquement via l'API de Piste 1 » ; §2.7 : routes `/simulation/*`, séries en ajout seulement ; §8.2 et planning S12 : sauvegarde et restauration testées |
| Action | Document partageable : https://claude.ai/artifact/GuQ5df5MxA6FERoNyEgnAd — 6 questions (Q1-Q6), 4 options comparées, schéma d'architecture, modèle de 5 tables (`simulation.campagne`, `decision`, `trade`, `capital`, `correction`), règles (ajout seulement, secrets, sauvegarde), rôles et calendrier S9-S13 |
| Recommandation | Option A (schéma `simulation` sur le serveur PostgreSQL du projet), conditionnée à l'interprétation de la règle §2.6 (Q2) ; option C (fichier) pour le développement et la CI ; MongoDB non recommandé |
| Décision / validation | Proposition seulement : **à valider** par l'encadreur et les Pistes Data et IA ; aucun code écrit, aucune dépendance installée |

## JT-014 — Rédaction du mémoire (canevas IA DEV) : 4.3.2, chapitres 5, 7, 8, 9 et parties finales
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18, de 15:00 environ à 16:32 (mesurée) |
| Phase / objectif | Phase 10 (documentation et mémoire) |
| Fichiers | entrée : `docs/references/RapportMemoire-M2_corrige&&.docx` (**non modifié**) ; sortie : `docs/references/RapportMemoire-M2_corrige_v2.docx` et son aperçu PDF (dossier non versionné) ; correction de comptes de tests dans `docs/decisions.md`, `docs/D3_processus.md` et ce journal (5 tests de continuité au lieu de 6, 23 tests de routes au lieu de 24) |
| Action | 4.3.2 réécrit (comparaisons méthodes et outils, références [1]-[19]) ; chapitre 5 (rôles Scrum, backlog, dictionnaire de 40 données, 18 règles de gestion, 7 diagrammes UML) ; chapitre 7, 8.1-8.5, 9.1 ; contenu d'un autre projet (feux tricolores, Firebase, React) retiré des chapitres 7 à 9 ; conclusion, bibliographie, webographie, glossaire, annexes, résumé, abstract ; remarques en jaune traitées (abréviations triées, introduction, CV) |
| Preuves | diagrammes tirés du code ; captures réelles du panneau Streamlit et de /docs (serveurs lancés en local puis arrêtés) ; comptes de tests issus de `pytest --co` et d'exécutions (465 réussis) ; document validé (schémas OOXML) et ouvert par Word 16 (68 pages) |
| Décision / validation | Rédaction demandée par M. V. RASOARINIRINA ; **relecture par elle et validation par l'encadreur académique à faire** ; passages surlignés en jaune = informations à vérifier ou sections en attente (chapitre 6, 8.4, 8.5, 9.2, 9.3, dates de consultation, nombres de pages) |
| Limites | Légendes en texte simple (comme aux chapitres 3 et 4) : elles n'alimentent pas les listes automatiques des figures et tableaux ; sommaire et listes à mettre à jour dans Word (F9) |


## JT-015 — Mémoire : figure 3.1 (diagramme de Gantt) refaite en image imprimable
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18 17:01 (UTC+03:00) |
| Phase / objectif | Phase 10 (mémoire) — section 3 « Chronogramme de travail » |
| Fichiers | sortie : `docs/references/RapportMemoire-M2_corrige_v3.docx` et `..._v3_apercu.pdf`, figure `docs/references/figure_3_1_gantt.png` et son script `figure_3_1_gantt.py` (dossier non versionné) ; v2 et original **non modifiés** (v2 ouverte dans Word, donc verrouillée) |
| Action | Ancienne figure 3.1 (capture sombre de 736 px de large, sans numéros de semaine) remplacée par un Gantt matplotlib sur fond blanc (300 dpi, 17 cm) : semaines S0 à S16 avec la date du lundi, bandes de sprint, 18 tâches (piste Quantitative, travail commun, phase académique) et 8 jalons datés (T0 24/08 à J6 11/12) ; phrase d'introduction de la figure réécrite et « lignes solidaires » activé |
| Motif | Demande de M. V. RASOARINIRINA : figure illisible à l'impression |
| Sources des données | Planning_DINIKA_3mois.xlsx (colonne Quant) et tableau 3.5 du mémoire ; jalons de l'offre technique |
| Vérification | document validé (schémas OOXML, « All validations PASSED ») ; export PDF par Word 16 : 68 pages ; page 30 contrôlée visuellement (texte, figure, légende et note sur la même page) |
| Décision / validation | Relecture par l'autrice ; dates prévisionnelles à confirmer par l'encadreur (note sous la figure conservée) |
| Limites | Sommaire et listes à mettre à jour dans Word (F9) |


## JT-016 — Panneau D7 : performance, champs du contrat v1.1, lisibilité
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18 23:37 (UTC+03:00) |
| Phase / objectif | Phase 6 (corrections progressives) — amélioration du panneau D7, points 1 à 7 validés par M. V. RASOARINIRINA (« commencer par les points 1 à 4 et puis continuer ») |
| Fichiers | `dashboard/panel_quant.py` (affichage seulement) ; `tests/dashboard/test_panneau_streamlit.py` (+4 tests) ; `docs/references/figure_3_1_gantt.py` mis en forme pour le lint (non versionné) |
| Constat de départ | capture du panneau : « Synthèse calculée en 5,39 s (critère CDC : < 3 s) » au premier affichage ; mesure hors Streamlit : imports 4,62 s, 1re synthèse 1,70 s, suivantes 0,18 s ; champs v1.1 non affichés ; bulle du drawdown contraire à D-009 (A6) ; D8 vide affiché comme une courbe plate ; axes partant de 0 ; titre « Quantitatif » |
| Action | 1) synthèse mise en cache (`st.cache_data`, clé = empreinte de la série) et légende distinguant temps d'affichage et calcul initial ; 2) indicateurs « Signal d'entrée » et « Niveau de risque » (justification chiffrée en bulle, seuils lus dans la config) ; 3) bulle du drawdown corrigée (A6) ; 4) message explicite quand D8 n'a aucun trade ; 5) graphiques Altair à axe ajusté, palette validée, bulles au survol ; 6) courbes de capital datées ; 7) titre corrigé |
| Non modifié | calculs D2, D3, D4, D8, paramètres financiers, contrats d'interface |
| Commandes | `.venv\Scripts\python -m ruff check .` ; `.venv\Scripts\python -m pytest -q` ; lancement `streamlit run dashboard/panel_quant.py` et captures CDP |
| Résultats | ruff : aucune erreur ; pytest : **469 réussis** (465 + 4), couverture 99,57 % ; capture : premier affichage 0,87 s, rechargement 0,00 s (cache) ; ES : signal d'entrée « Non », niveau de risque « Faible » (ATR 0,81 % du prix, percentile 0,116 sur 250 séances) |
| Limites | le temps du tout premier affichage dépend de la machine (imports ≈ 4,6 s hors synthèse, non comptés dans le critère) ; le cache vaut pour la durée de vie du serveur Streamlit ; graphique RSI laissé en échelle 0-100 (échelle naturelle de l'indicateur) |
| Décision / validation | Relecture du diff par M. V. RASOARINIRINA ; aucun commit |


## JT-017 — Exécution de D8 (paper-trading hors-échantillon) sur le pack réel ES
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-18 23:41 (UTC+03:00) |
| Phase / objectif | Démonstration de D8 demandée par M. V. RASOARINIRINA ; exécution seule, aucun fichier du projet modifié |
| Commande | script hors dépôt appelant `paper_trading.simulator.simuler_paper_trading_hors_echantillon` (pack ES v1.0, SHA-256 vérifié, capital 2 000 000 $) |
| Résultats observés | 1000 bougies / 60 hors-échantillon (réglage du panneau) : 0 trade ; pack complet / 30 (défaut) : 1 trade, -0,99 % ; 250 : 3 trades (1 gagnant), -0,28 % ; 500 : 9 trades (3 gagnants), +0,34 %, chute max 2,18 % ; k ATR calibré sur la zone de validation = 2,0 dans tous les cas |
| Lecture | pertes proches de 1 % du capital par trade perdant (règle D4) ; gains proches de 2 fois le risque (take-profit) ; trop peu de trades pour conclure statistiquement ; résultat historique, aucune garantie de rentabilité future |
| Limites | D8 n'a ni route API ni journal persistant (stockage en attente de la proposition commune) ; la campagne officielle sur au moins 2 instruments est prévue en S12-S13 |


## JT-018 — A9 (identifiant d'exécution), D-033 (moteur interne), réglage D8 dans le panneau
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:08 (UTC+03:00) |
| Phase / objectif | Phase 6 — étapes validées par M. V. RASOARINIRINA le 2026-10-20 (« A9, puis D-033, puis le réglage D8 ») ; commit 324c868 confirmé par elle |
| Fichiers | `audit/logger.py`, `main.py` (middleware), `audit/test_audit.py` (+6 tests) ; `docs/decisions.md` (D-033) ; `dashboard/panel_quant.py`, `tests/dashboard/test_panneau_streamlit.py` (+3 tests) |
| A9 | chaque ligne du journal d'audit porte `id_execution` ; une requête HTTP = une exécution (la requête et ses décisions partagent l'identifiant, renvoyé dans l'en-tête `X-Id-Execution`) ; un identifiant fourni par l'appelant n'est repris que s'il respecte `^[A-Za-z0-9_-]{1,64}$` (pas d'injection dans le journal) ; hors requête : identifiant du processus. Champ ajouté, aucun champ existant modifié |
| D-033 | arbitrage « backtesting.py / vectorbt (arbitré en Sprint 0) » de l'offre §2.6 tracé : moteur interne pandas/NumPy ; aucune importation de `backtesting` ni `vectorbt` dans le dépôt ; retrait de `backtesting==0.6.6` **proposé, non appliqué** (autorisation requise) |
| Réglage D8 | curseur 60 / 250 / 500 bougies hors-échantillon sur l'historique chargé complet (une durée n'est proposée que si elle laisse au moins la moitié de la série pour calibrer : 60 seulement sur les fixtures de 300 bougies) ; légende datée avec k ATR ; signale quand la période recouvre celle du backtest D7 (sans effet sur D8) ; temps mesuré : 0,04 à 0,31 s |
| Commandes | `.venv\Scripts\python -m ruff check .` ; `.venv\Scripts\python -m pytest -q` ; panneau lancé et capture CDP avec le curseur sur 500 |
| Résultats | ruff : aucune erreur ; pytest : **478 réussis** (469 + 9), couverture 99,57 % ; panneau à 500 bougies : 9 trades, capital final 2 006 847,78 $, identique à JT-017 |
| Limites | l'identifiant d'exécution n'est pas encore transmis par le panneau Streamlit (qui n'appelle pas l'API) ; signaler le nouvel en-tête aux pistes IA et Data |
| Décision / validation | Relecture du diff par M. V. RASOARINIRINA ; D-033 à valider par l'encadreur ; aucun commit pour ce groupe |


## JT-019 — D-033 marquée « en attente » ; analyse du retrait de `backtesting==0.6.6` (lecture seule)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:15 (UTC+03:00) |
| Phase / objectif | Consignes de M. V. RASOARINIRINA du 2026-10-20 : aucun nouveau commit sans accord ; ne pas retirer la dépendance avant l'avis de l'encadreur ; D-033 en attente |
| Fichiers | `docs/decisions.md` (D-033 : titre, statut « en attente de validation par l'encadreur », « Décision proposée ») ; aucun fichier de dépendances modifié |
| Constats | `backtesting==0.6.6` n'est déclaré que dans `requirements-core.txt`, installé par la CI (`ci.yml`) et l'image Docker ; aucune importation dans le code ni les tests ; il entraîne `bokeh` 3.10.0 (32 Mo), qui seul entraîne `tornado` et `xyzservices` ; Streamlit 1.64 dépend de starlette/uvicorn et n'importe pas tornado (0 fichier) ; `jinja2`, `pillow`, `packaging`, `narwhals`, `pyyaml` restent requis par d'autres paquets |
| Commandes | `pip show backtesting bokeh tornado …` ; recherche des importations dans `.venv/Lib/site-packages/streamlit` ; `python -X importtime -c "import main, dashboard.synthese"` ; suite complète lancée avec un bloqueur d'importation de `backtesting`, `bokeh`, `tornado`, `xyzservices` (script hors dépôt) |
| Résultats | importtime : aucun de ces modules chargé ; suite avec bloqueur : **478 réussis**, aucune tentative d'importation des paquets bloqués |
| Non exécuté | installation propre sans `backtesting` (nouvel environnement, build Docker, CI) : demande d'installer des paquets, non autorisé à ce stade |
| Lien mémoire | tableau des versions du mémoire (ligne « backtesting 0.6.6 », surlignée) à mettre à jour selon la décision finale |
| Décision / validation | Retrait **à valider par l'encadreur** puis par M. V. RASOARINIRINA |


## JT-020 — Note de coordination sur l'en-tête `X-Id-Execution` (pistes IA et Data)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:17 (UTC+03:00) |
| Phase / objectif | Phase 8 (interfaces DATA et IA) — synthèse demandée par M. V. RASOARINIRINA pour la prochaine coordination |
| Livrable | page privée https://claude.ai/artifact/Twwe6J1TEQB8TGVmrrjNXR (partage par M. V. RASOARINIRINA elle-même ; aucun message envoyé) |
| Contenu | rôle, règles du service Quant (reprise si `^[A-Za-z0-9_-]{1,64}$`, sinon nouvel identifiant, erreurs comprises), exemple réel, changements recommandés par piste (aucun obligatoire, rétrocompatible), exemples httpx et FastAPI, règles (pas d'authentification, pas de donnée personnelle), 4 questions de coordination |
| Preuve de l'exemple | appels `TestClient` le 2026-10-20 sur `/signal/ES` : identifiant `ia-fusion-0001` repris dans la réponse et sur les 3 lignes de journal ; sans en-tête → `2e99ff8727bd4abb` ; valeur invalide remplacée par `78e6da76fd7b45ea` ; 404 avec identifiant renvoyé |
| Constat ajouté | l'API Quant n'a pas de configuration CORS : à prévoir seulement pour un tableau de bord navigateur (React) qui lirait l'en-tête |
| Statut | Proposition **à valider** en coordination ; transmission de l'identifiant vers l'API Data : **à faire** côté Quant |


## JT-021 — Note `X-Id-Execution` finale, synthèse des décisions en attente, revue des changements non commités
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:26 (UTC+03:00) |
| Phase / objectif | Consignes de M. V. RASOARINIRINA du 2026-10-20 : sécuriser et comprendre les changements avant tout commit ; aucune modification de code, de dépendance ni de document de référence |
| Livrables | note `X-Id-Execution` version 1.0 (https://claude.ai/artifact/Twwe6J1TEQB8TGVmrrjNXR, résumé ajouté) ; synthèse des 16 décisions en attente pour l'encadreur (https://claude.ai/artifact/R54T84sNjDQdPu5FDmP6fF), qui complète V1-V12 par D-020, l'arrondi au tick et D-033 ; pages privées, transmission par M. V. RASOARINIRINA |
| Vérifications (lecture seule) | D8 à 60 bougies avant/après le passage au pack complet : k = 2,0, 0 trade, capital 2 000 000 $, début de zone 2026-07-06 dans les deux cas ; fixtures GOLD et ES : 300 bougies, seule la durée 60 proposée |
| Erreur corrigée | première version de la synthèse : valeurs avant/après de D-020 inversées ; corrigé (version 2) d'après `docs/decisions.md` |
| Tests | aucun code modifié depuis la dernière exécution complète (478 réussis) : pas de nouvelle exécution |
| Décision / validation | Commit du groupe A9 + D8 + documentation : **en attente de l'accord explicite** de M. V. RASOARINIRINA |


## JT-022 — Revue des changements non commités : série courte, clé de cache, journal d'audit (lecture seule)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:44 (UTC+03:00) |
| Phase / objectif | Consignes de M. V. RASOARINIRINA du 2026-10-20 : vérifier, proposer, ne rien appliquer |
| Série courte | panneau lancé (AppTest, pack remplacé en mémoire par ses N dernières bougies) : plantage `ValueError` de `walk_forward_backtest` dans la synthèse D7 pour N = 100, 119, 120, 130, 139 ; aucune erreur à partir de N = 140 (curseur D8 = [60]). Le cas « curseur D8 vide » (N < 120) est donc inatteignable. Défaut **antérieur** : `dashboard/synthese.py` et `backtest/walk_forward.py` identiques depuis 49b2774 ; `construire_synthese_panneau_risque` échoue à 139 et réussit à 140 |
| Clé de cache | clé actuelle (nombre, premières et dernières dates, dernier Close) inchangée après +10 % sur le Close de la bougie 150 d'une fixture : défaut confirmé ; empreinte de contenu (tous les champs de `Bougie`, fenêtre utilisée) : 5,5 ms sur 1 000 bougies, 25,5 ms sur 4 453 |
| Journal d'audit | ancien et nouveau `FormateurJSON` sur 3 enregistrements : champs existants identiques, seul ajout `id_execution` ; 10 routes (200, 201, 403, 404, 422) : en-tête renvoyé et toutes les lignes portent l'identifiant envoyé ; 16 requêtes simultanées sur 8 fils : aucun mélange |
| HTTP 500 | route temporaire ajoutée en mémoire : statut 500, aucune ligne de journal, pas d'en-tête ; même structure qu'avant A9 (`await call_next` sans `try`) : défaut **antérieur** |
| Fichiers modifiés | aucun fichier de code ; ce journal seulement |
| Suites | corrections proposées (série courte, clé de cache, erreurs 500) **en attente d'accord** |


## JT-023 — Panneau : message explicite au lieu d'un plantage sur un historique court
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 07:52 (UTC+03:00) |
| Autorisation | M. V. RASOARINIRINA, 2026-10-20 : « Vous êtes autorisé à corriger ce problème » (série courte, message au lieu d'un plantage, test, comportement normal inchangé) |
| Fichiers | `dashboard/panel_quant.py` ; `tests/dashboard/test_panneau_streamlit.py` (+3 tests) |
| Action | (1) sous `NB_MIN_BOUGIES_SYNTHESE` = 140 bougies (60 pour D8 + 60 train + 20 test), la synthèse D7 n'est plus appelée : message d'erreur explicite et bandeau d'avertissement permanent conservé ; (2) bloc D8 regroupé dans `afficher_demo_paper_trading`, qui affiche « Paper-trading D8 indisponible » quand aucune durée n'est valide (moins de 120 bougies) ; la vue portefeuille reste affichée. Aucune règle quantitative ni valeur de référence modifiée |
| Pourquoi deux contrôles | le cas « curseur D8 vide » (< 120) n'était pas atteignable : la synthèse D7 plantait avant, sous 140 (JT-022) |
| Commandes | `.venv\Scripts\python -m ruff check .` ; `.venv\Scripts\python -m pytest tests/dashboard -q --no-cov` ; `.venv\Scripts\python -m pytest -q` ; script de reproduction (pack réduit en mémoire) |
| Résultats | ruff : aucune erreur ; tests du tableau de bord : 59 réussis ; suite complète : **481 réussis** (478 + 3), couverture 99,58 % ; reproduction : 100 et 119 bougies → deux messages, 120 et 139 → message D7 et D8 disponible (60), 140 et 1 000 → affichage normal, aucune exception |
| Limite | entre 120 et 139 bougies, la légende D8 mentionne « le backtest affiché plus haut » alors qu'il est remplacé par le message |
| Validation | aucun commit ; propositions « clé de cache » et « erreurs 500 » présentées, en attente d'accord |


## JT-024 — Clé de cache par empreinte SHA-256, journalisation des erreurs 500, légende D8
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-20 08:01 (UTC+03:00) |
| Autorisation | M. V. RASOARINIRINA, 2026-10-20 : clé de cache, erreurs 500, légende D8 entre 120 et 139 bougies ; aucun commit |
| Fichiers | `dashboard/synthese.py` (`empreinte_bougies`), `dashboard/panel_quant.py`, `audit/logger.py` (`type_erreur` facultatif), `main.py` (middleware) ; tests : `tests/dashboard/test_synthese.py` (+4), `tests/dashboard/test_panneau_streamlit.py` (+1, 2 complétés), `audit/test_audit.py` (+5) |
| Clé de cache | SHA-256 de tous les champs de chaque bougie de la fenêtre que la synthèse utilise (`bougies[-fenetre:]`) ; coût mesuré 5,5 ms pour 1 000 bougies. Tests : mêmes données → même clé ; bougie utilisée modifiée → clé différente ; bougie hors fenêtre → clé inchangée ; panneau relancé : calcul refait seulement quand une bougie utilisée change. Contre-épreuve (ancienne clé remise en mémoire) : ce dernier test échoue, comme attendu |
| Erreurs 500 | exception non gérée : une ligne `requete_http` (statut 500, `type_erreur` = nom de la classe, chemin sans paramètres, durée, `id_execution`), puis l'exception est relancée. Ni message, ni trace, ni paramètres, ni corps de requête. La réponse 500 est produite hors du middleware : pas d'en-tête `X-Id-Execution` sur cette réponse |
| Légende D8 | sans panneau risque affiché (120 à 139 bougies), la légende ne mentionne plus le backtest |
| Commandes | `.venv\Scripts\python -m ruff check .` ; `.venv\Scripts\python -m pytest tests/dashboard audit -q --no-cov` ; `.venv\Scripts\python -m pytest -q` |
| Résultats | ruff : aucune erreur ; tests ciblés : 81 réussis ; suite complète : **491 réussis** (481 + 10), couverture 99,64 % ; valeurs de référence du pack ES inchangées (tests de référence réussis) |
| Non modifié | règles de trading, paramètres quantitatifs, dépendances, décisions en attente |
| Validation | aucun commit ; diff présenté à M. V. RASOARINIRINA |


## JT-025 — Analyse de conformité D2, D3, D4 aux critères du rapport d'audit (§5.2) et de l'offre technique
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 10:27 (UTC+03:00) |
| Phase / objectif | Demande de M. V. RASOARINIRINA : état réalisé, incomplet, restant, améliorations ; lecture seule |
| Sources | rapport d'audit §5.2 (critères D2, D3, D4), §2 (pile et patterns imposés) ; offre technique §2.4, §2.6, §2.7 ; `docs/decisions.md` |
| Mesures | D2 incrémental sur le pack ES : 4 453 mises à jour, médiane 186 µs, maximum 1,47 ms (seuil 5 s) ; rapport D3 régénéré en mémoire : identique au fichier versionné hors date ; aucune source d'aléa dans les moteurs ; suite complète : 491 réussis, couverture 99,64 %, moteurs D2/D3/D4 à 99-100 % |
| Écarts relevés | fenêtre 60/20 par défaut écrite dans `walk_forward_backtest` et `GET /backtest/{id}` (pas dans la configuration) ; panneau D7 en 60/20 et signal en 250/60 (deux taux de réussite affichés) ; perte globale et plafond d'exposition codés mais désactivés (D-028, V6) ; pas de dépôt de données branché sur l'API Data (seul le pack gelé) ; pas de paquet `dinika_contracts` partagé ; pandas-ta en version bêta (0.4.71b0) ; aucune trace par trade simulé ; branche sans dépôt distant (jamais poussée) ; 9 fichiers non commités |
| Fichiers modifiés | ce journal seulement |
| Statut | Analyse présentée ; aucune correction engagée |


## JT-026 — Plan d'amélioration D2/D3/D4 sans décision de l'encadreur (proposé, non commencé)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 11:04 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : améliorer progressivement D2/D3/D4, d'abord ce qui ne demande aucune décision de l'encadreur ; plan d'abord, puis étape par étape |
| Constats préalables (lecture seule) | tests de déterminisme et de reproductibilité du rapport déjà présents (`test_walk_forward_backtest_est_deterministe`, `test_le_rapport_est_reproductible_hors_date_de_generation`) ; API : période trop courte → 422 avec message clair ; rejet d'intégrité du pack levé mais non journalisé |
| Étapes proposées | 0 sécuriser (commit + push, accord requis) ; 1 fenêtre 60/20 par défaut déplacée dans la configuration, valeur inchangée ; 2 journaliser les rejets d'intégrité ; 3 résumé des trades simulés en fin de backtest (format à choisir) ; 4 documentation des changements validés ; 5 (facultatif) référence « achat et conservation » dans le rapport D3, convention à choisir |
| Exclu (décision ou autre piste) | D-023, D-003, D-020, D-007, grille, prix ajustés, D-028, D-031, plafonds, contrat v1.1, D-033 et dépendance `backtesting`, protocole du panneau (60/20 ou 250/60), `dinika_contracts`, API Data, stockage D8, version de pandas-ta |
| Statut | **À valider** par M. V. RASOARINIRINA |


## JT-027 — Plan d'amélioration : T1 à T4 réalisés (sans commit)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 11:56 (UTC+03:00) |
| Autorisation | M. V. RASOARINIRINA, 2026-10-21 : plan validé ; T0 (commit, push) bloqué jusqu'à confirmation ; T3 en option (b), une ligne par trade |
| Suivi | `docs/suivi_ameliorations.md` (nouveau) : tâche, priorité, état, fichiers, vérifications, dépendances |
| T1 | fenêtre 60/20 par défaut dans `config/instruments.py` (`TAILLE_TRAIN_DEFAUT`, `TAILLE_TEST_DEFAUT`), valeurs inchangées ; rapport D3 identique |
| T2 | `rejet_integrite_pack` journalisé avant chaque refus du pack (3 motifs), sans chemin local ; +4 tests sur copies du pack |
| T3 | `motif_sortie` dans chaque trade (lu par aucun calcul) ; `walk_forward_backtest_detaille` ; une ligne `trade_simule` par trade dans `GET` et `POST /backtest`. ES 250/60 : 90 lignes (40 take_profit, 49 stop, 1 stop_gap) + 1 position non clôturée ; 40/90 = 44,4 % = taux publié. Régression intermédiaire (décorateur de route déplacé par erreur, 4 tests en échec) détectée par les tests et corrigée |
| T4 | README, `D3_processus.md`, `methodology.md` complétés |
| Commandes | `.venv\Scripts\python -m ruff check .` ; `.venv\Scripts\python -m pytest -q` (avec `--durations=8` pour la dernière) |
| Résultats | ruff : aucune erreur ; **504 tests réussis** en 2 min 01 s, couverture 99,65 % ; rapport D3 identique hors date ; paramètres de référence, règles de trading, dépendances et décisions en attente inchangés |
| Restant | T0 (commit et push, confirmation requise) ; T5 (convention à choisir) |


## JT-028 — Validation de T1 à T4 ; revue des fichiers avant commit ; T5 mis en attente
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 12:01 (UTC+03:00) |
| Décisions de M. V. RASOARINIRINA | T1 à T4 validés ; T5 en attente d'une règle de comparaison définie et validée ; aucun commit ni push avant confirmation explicite |
| Vérifications (lecture seule) | 19 fichiers modifiés + 1 nouveau depuis `324c868` ; `config/instruments.py` et `backtest/simulator.py` : lignes ajoutées seulement ; aucun changement dans `indicators/`, `risk/`, `strategy/`, `services/`, `paper_trading/`, `fixtures/`, ni dans les fichiers de dépendances |
| Fichiers modifiés | `docs/suivi_ameliorations.md` (bilan, T0 et T5) ; ce journal |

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
