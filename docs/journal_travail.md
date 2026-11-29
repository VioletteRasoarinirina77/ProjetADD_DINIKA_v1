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


## JT-029 — Commit 9be601f (traçabilité, panneau D7/D8, T1 à T4) ; push non effectué
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 12:08 (UTC+03:00) |
| Autorisation | M. V. RASOARINIRINA, 2026-10-21 : « Je confirme le commit », après vérification du diff ; push : confirmation séparée |
| Vérifications avant commit | recherche de secrets, mots de passe, jetons, chemins locaux et `.env` dans le diff : seules des valeurs fictives de test et un nom de variable ; `docs/references/` non suivi ; `ruff check .` OK ; **504 tests réussis** (1 min 57 s), couverture 99,65 % |
| Commande | `git add` des 20 fichiers nommés un par un ; `git commit` |
| Résultat | commit `9be601f`, 20 fichiers, 1 005 insertions, 84 suppressions ; branche `quant/recette-j3` sans dépôt distant |
| À signaler | le journal contient des liens vers des pages privées claude.ai (accès contrôlé, déjà présents dans `324c868`) ; un push publiera aussi l'adresse e-mail de l'auteur des commits, comme pour les commits précédents |
| Restant | push (confirmation) ; T5 en attente ; D-033 et décisions de l'encadreur inchangées ; cette entrée et la mise à jour du suivi ne sont pas encore commitées |


## JT-030 — Vérifications avant push : adresse e-mail des commits, liens privés, visibilité du dépôt
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-21 12:17 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : vérifier le masquage possible de l'adresse e-mail et la confidentialité des liens avant tout push ; aucune réécriture d'historique sans autorisation |
| Dépôt | `origin` sur GitHub : page accessible sans connexion (HTTP 200), donc **public** |
| Adresse e-mail | adresse personnelle (non reproduite ici) dans les 3 commits de `origin/main` (déjà publics) et dans les 3 commits non publiés (`49b2774`, `324c868`, `9be601f`) ; définie dans la configuration Git globale |
| Liens privés | 6 liens claude.ai dans le journal, présents dans `324c868` (4) et `9be601f` (2), absents de `origin/main` ; état lu le 2026-10-21 : les 6 pages sont « privées » (accès réservé aux personnes invitées) ; le texte du journal autour des liens ne contient que des titres de documents techniques |
| Constat annexe | le pack ES (CSV de 2,5 Mo, source Databento) est public sur `origin/main` depuis `ad8a174` ; son fichier `sources/SOURCES_AND_LICENSES.md` demande de vérifier les licences avant toute redistribution publique (point préexistant, Piste Data) |
| Commandes | `git log origin/main..HEAD` ; `git log origin/main` ; `git config --show-origin` ; `git grep` ; lecture de l'état des pages ; requêtes HTTP en lecture seule vers github.com et api.github.com |
| Modifications | aucune sur le code ni l'historique ; ce journal et `docs/suivi_ameliorations.md` (non commités) |

## JT-031 — Document des demandes aux Pistes Data et IA pour finaliser D2, D3, D4, D7 et D8
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-22 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : un fichier regroupant les demandes et attentes envers les Pistes IA et Data pour terminer D2, D3, D4, D7 et D8 |
| Version Word et PDF | `docs/references/demandes_finalisation_IA_DATA.docx` et `.pdf` (7 pages, A4 paysage ; hors Git comme tout `docs/references/`), générée depuis le Markdown par un script hors dépôt (bibliothèque npm `docx` installée dans le dossier temporaire de la session, pas dans le projet) ; rendu vérifié page par page via un export PDF de Word |
| Fichier créé | `docs/demandes_finalisation_IA_DATA.md` (complète `docs/demandes_coordination.md` : DA1-DA5 et IA1-IA6 repris, DA6-DA10, IA7-IA13 et C1-C11 nouveaux) |
| Sources lues | planning (feuilles Planning, RACI, Critères & Paramètres) ; offre technique §2.4, §2.5, §2.7 ; `docs/demandes_coordination.md`, `docs/contrat_signal_quantitatif.md`, `docs/dossier_recette_J3.md`, `docs/decisions.md`, `README.md`, `docker-compose.yml`, `main.py`, `dashboard/panel_quant.py` |
| Contenu | état par livrable ; demandes Data et IA (pourquoi, réponse attendue, échéance S10-S13) ; points communs D7/D8 ; ce que la Piste Quant fournit ; décisions encadreur concernées (inchangées) ; grille de réponse |
| Limites | échéances = propositions alignées sur le planning, non encore acceptées ; document non envoyé aux destinataires ; aucun lien privé ni donnée personnelle dans le fichier |
| Modifications | aucune sur le code, les paramètres ou les décisions ; fichier et ce journal non commités |

## JT-032 — Décisions en attente tranchées par raisonnement (D-034), T5, corrections et vérification finale
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-23, 09:15 à 15:30 environ (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : ne plus attendre l'encadreur, raisonner sur la logique, corriger le code en conséquence ; plan accepté (« tout appliquer ») et retrait de `backtesting==0.6.6` autorisé |
| Décision et responsable | décisions prises par raisonnement par la Piste Quant (D-034), autorisées par M. V. RASOARINIRINA ; **à présenter à l'encadreur**, qui peut modifier chacune ; aucune n'est présentée comme validée par lui |
| Mesures préalables (lecture seule) | ES 250/60, configuration remplacée en mémoire : commission 2 / 4 / 6 $ → Sharpe 0,531 / 0,530 / 0,529 ; perte globale 10-20 % : aucun effet ; exposition 100 % ou 200 % : aucun effet, 50 % : Sharpe 0,547 ; D-007 clôturée : 91 trades, 45,1 % ; acheter et conserver : Sharpe 0,770, drawdown 37,8 % |
| Modifications de code | `config/instruments.py` (ES : `perte_max_globale_pourcentage=10.0`, `exposition_max_pourcentage_capital=100.0`, `commission_par_contrat_dollars=5.0`) ; `dashboard/synthese.py` (`protocole_panneau` : 250/60 sur le pack réel, 60/20 sur les fixtures ; protocole dans `SynthesePanneauRisque` ; explication « 0 contrat » quand le plafond d'exposition bloque) ; `dashboard/panel_quant.py` (minimum de bougies selon le protocole, protocole affiché) ; `paper_trading/simulator.py` (`TAILLE_HORS_ECHANTILLON_DEFAUT` 30 → 250) ; `paper_trading/portfolio.py` (commission et coupe-circuit, comme D3) ; `backtest/metrics.py` (`metriques_acheter_et_conserver`) ; `scripts/generer_rapport_backtest.py` (section T5, règles de risque lues dans la configuration) ; `requirements-core.txt` (`backtesting==0.6.6` retiré, rien d'autre) |
| Défauts révélés et corrigés | (1) le portefeuille D8 ne déduisait pas la commission ni n'appliquait le coupe-circuit : écart de 65 $ (5 $ × 13 contrats) sur le premier trade ES ; (2) l'explication « 0 contrat » accusait le risque par trade quand le plafond d'exposition bloquait ; (3) un commentaire affirmait « sans effet sur ES » pour le plafond d'exposition : faux en 60/20 et 500/120 (Sharpe 0,441 → 0,448 avec ce seul plafond), corrigé |
| Tests | adaptés : valeurs de référence (Sharpe 0,529, drawdown 0,0606), copie de référence du simulateur (commission + coupe-circuit), PnL attendus (commission), capitaux des tests de portefeuille compatibles avec « pas de levier », seuils du panneau (370 bougies sur le pack) ; ajoutés : protocole du panneau (2), explication par le plafond d'exposition avec capital minimal vérifié (1), acheter et conserver (3), rapport T5 et règles (2), identité D3 = portefeuille avec coupe-circuit déclenché à 2 % (1), commission par défaut (1) |
| Commandes | `.venv\Scripts\ruff.exe check .` ; `.venv\Scripts\python.exe -m pytest` (couverture, comme la CI) ; `.venv\Scripts\python.exe -m scripts.generer_rapport_backtest` ; scripts de mesure hors dépôt |
| Résultats | `ruff` : aucune erreur. Suite complète du 2026-10-23 (2 h 07, mémoire libre ≈ 0,7 Go sur 7,5 Go) : **512 réussis, 1 échec, 0 erreur**, couverture **99,54 %** ; échec : `test_synthese_sur_le_pack_reel_es_sous_le_seuil_cdc_de_3_secondes` (3,322 s > 3 s). Relancé seul, deux fois : `tests/dashboard/test_synthese.py` 25 réussis. Mesure directe : synthèse 250/60 ≈ 0,06 s, 60/20 ≈ 0,10 s après compilation numba. Un passage précédent avait donné 12 erreurs de délai Streamlit dues à des scripts lancés en parallèle ; `test_panneau_streamlit.py` seul : 22 réussis |
| Résultats quantitatifs | ES 250/60 : 90 trades, 44,4 %, Sharpe 0,529, drawdown 6,06 %, commission totale 3 460 $ sur 692 contrats ; 60/20 : 0,446 / 8,4 % ; 500/120 : 0,537 / 6,9 % ; acheter et conserver (même zone 2012-12-20 → 2026-09-09, 4 200 bougies) : +498,9 %, Sharpe 0,770, drawdown 37,8 % ; D3 = portefeuille D8 (79 trades identiques, capital final 2 401 374,48 $) ; plafond d'exposition jamais dépassé (max 90,2 % du capital courant ; trade du 2019-07-24 : 15 contrats, 2 077 591 $ pour un plafond de 2 354 927 $) ; D8 par défaut : 3 trades sur 250 bougies |
| Documentation | `docs/decisions.md` (D-034, statuts de D-003, D-007, D-020, D-022, D-023, D-025, D-028, D-031, D-033), `README.md`, `docs/methodology.md`, `docs/D3_processus.md`, rapport D3 régénéré, notes datées dans `docs/contrat_signal_quantitatif.md` et `docs/dossier_recette_J3.md`, `docs/suivi_ameliorations.md` (T5, T6) |
| Limites et suites | source précise de la commission de 5 $ à citer ; présentation de D-034 à l'encadreur ; le critère des 3 s dépend de la mémoire disponible de la machine ; `backtesting` reste installé dans le `.venv` local (seule la liste des dépendances change) ; `docs/references/` non suivi par Git ; aucun commit ni push |

## JT-033 — Réponse de la Piste Data à DA1-DA10 : vérification de DA3 (jours de roll du pack ES v1.0)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-23 (UTC+03:00) |
| Source | message « Piste Data : réponse aux demandes DA1 à DA10 » du 2026-10-23 (PDF reçu par M. V. RASOARINIRINA) ; l'en-tête nomme « RAZAFINJATOVO Oly Arimanana (piste Data) », alors que le planning attribue la Piste Data à H. C. ANDRIAHASIMBOLA et la Piste IA à O. A. RAZAFINJATOVO : expéditeur à confirmer |
| Affirmation vérifiée | DA3 : facteurs d'ajustement de la version 1 mal calculés, rendement des jours de roll « à peu près élevé au carré » |
| Commande | script hors dépôt `verif_da3.py` (lecture du CSV du pack et du walk-forward 250/60) |
| Résultat | 59 contrats, 58 changements de contrat = 58 changements de facteur ; 13/03/2012 : rendement de la série ajustée +2,56 %, prix ajusté ÷ facteur +1,22 % (identique au message) ; rendement absolu moyen 1,84 % les jours de roll contre 0,61 % les autres jours ; 250/60 : **26 trades sur 90 sont en position pendant au moins un jour de roll, et portent 467 533 $ des 537 109 $ de PnL total** (17 gagnants sur 26) ; 8 signaux d'entrée sur 247 émis un jour de roll |
| Conclusion | le défaut signalé est confirmé sur le pack ; une grande partie du PnL de référence passe par des jours de roll, donc les résultats D3 sur le pack v1.0 sont **à considérer comme provisoires** jusqu'au pack corrigé (v1.1) ou à une analyse de sensibilité. Aucune règle ni aucun paramètre modifiés |
| Suites | réponse à la Piste Data (DA1, DA2, DA3, DA4, DA6, DA7, DA8, DA10, DA9) ; décision de M. V. RASOARINIRINA sur une analyse de sensibilité (hors jours de roll ou prix bruts) ; DA6 : le CSV du pack est déjà public sur `origin/main` |

## JT-034 — Analyse de sensibilité aux jours de roll (D-035)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-23 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « continuer » (analyse de sensibilité proposée en fin de JT-033), objectif : finir le projet et rédiger le mémoire |
| Fichiers | `scripts/analyse_sensibilite_roll.py` (nouveau), `tests/scripts/test_analyse_sensibilite_roll.py` (nouveau, 4 tests), `docs/analyse_sensibilite_roll_ES.md` (généré), `docs/decisions.md` (D-035), `README.md` |
| Commandes | `.venv\Scripts\ruff.exe check .` ; `.venv\Scripts\python.exe -m pytest tests/scripts --cov=scripts` ; `.venv\Scripts\python.exe -m scripts.analyse_sensibilite_roll` |
| Résultats | ruff : aucune erreur ; tests des scripts : 13 réussis, couverture 100 % des deux scripts ; 250/60 : Sharpe 0,529 (ajusté) / 0,635 (brut), 47,1 % de réussite et 85 trades sur prix bruts ; acheter et conserver : 0,770 / 0,737 |
| Conclusion | les conclusions du backtest ne reposent pas sur le défaut des facteurs ; la référence reste le pack v1.0 gelé jusqu'au v1.1 ; aucune règle modifiée |

## JT-035 — Rédaction du mémoire : chapitre 6, sections 8.4 et 8.5, chapitre 9 mis à jour
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-23 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : finir le projet et rédiger le mémoire |
| Fichier | `docs/references/Memoire_complements_ch6_ch8_ch9.docx` (hors Git, 9 pages, A4 portrait, Times New Roman 12, justifié), à recopier dans `RapportMemoire-M2_corrige_v3.docx` ; la v3 n'est pas modifiée |
| Contenu | chapitre 6 (6.1 à 6.4, tableaux 6.1 à 6.4) ; 8.4 (calibration, tableaux 8.2 et 8.3) ; 8.5 (réponse réelle de `GET /signal/ES`) ; chapitre 9 (tableaux 9.1 à 9.6 : tests, critères, validation fonctionnelle, résultats, référence « acheter et conserver », sensibilité aux rolls, D8) ; note de travail des corrections à reporter dans la v3 |
| Données mesurées pour le texte | 517 tests collectés (D2 60, D3 115, D4 23, contrat et API 115, D7/D8 106, transverses 98) ; k retenu sur 70 fenêtres : 1,5 ×16, 2 ×19, 2,5 ×16, 3 ×19 ; `GET /signal/ES` du 2026-10-23 (en-tête `X-Id-Execution` présent) ; D8 sur 250 bougies : 3 trades, capital final 1 994 432,92 $ |
| Vérifications | règles du canevas (pas de « je », « nous », « ci-dessus », « ci-dessous », « précédent », « suivant », « voici », « voilà » ; phrase d'introduction avant chaque tableau ; légende au-dessus) ; rendu contrôlé par export PDF de Word |
| Limites | l'adaptation du chapitre 6 à une piste sans modèle entraîné est à confirmer avec l'encadreur académique ; les chiffres dépendent du pack v1.0 (D-035) |

## JT-036 — Client de la Piste Data : nouvelle route et relais WebSocket (D-036)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-23 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « commencer par le point 8 » (adapter le client Data à `/marche/{id}/series` et écrire le client WebSocket) |
| Fichiers | `data/repository.py` (`series`, `vers_bougie`, `controler_serie`, `candles_validees` sur la nouvelle route, trace `chargement_series_data`) ; `data/flux_bougies.py` (nouveau : relais WebSocket → `POST /bougie/{id}`) ; `tests/test_data.py` (+4) ; `tests/test_api_data.py` (3 tests réécrits pour la nouvelle route) ; `tests/test_flux_bougies.py` (nouveau, 13 tests dont un vrai serveur WebSocket local) ; `README.md` ; `docs/decisions.md` (D-036) |
| Commandes | `.venv\Scripts\ruff.exe check .` ; `.venv\Scripts\python.exe -m pytest tests/test_flux_bougies.py tests/test_data.py tests/test_api_data.py --cov=data` |
| Résultats | ruff : aucune erreur ; 24 tests réussis ; couverture `data/repository.py` 100 %, `data/flux_bougies.py` 100 %. Suite complète (`.venv\Scripts\python.exe -m pytest`) : un premier passage a révélé un test du mode `prod` qui simulait encore les anciennes routes (`tests/test_api_erreurs.py`, 4 appels attendus) ; adapté (health puis `/marche/ES/series`, 2 appels). Passage final : **534 réussis, 0 échec**, couverture **99,58 %**, en 1 min 53 s |
| Constat annexe | la configuration de couverture (`exclude_lines`) remplace la liste par défaut : les commentaires `pragma: no cover` sont sans effet dans ce projet ; ceux ajoutés ont été retirés et `main()` est testé |
| Hypothèses et limites | formats JSON de la route et des messages WebSocket à confirmer par la Piste Data ; plus de verdict de qualité de la Piste Data sur la nouvelle route (question posée) ; aucun essai contre le vrai service ; aucune dépendance ajoutée (`websockets` vient de Streamlit) |

## JT-037 — Rédaction du chapitre 2 du mémoire : présentation d'E-PREST SOLUTIONS
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-25 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : reformuler la présentation d'E-PREST (PDF de 2 pages fourni) sur le modèle du chapitre 1 (ENI), en 7 à 10 pages |
| Sources | `Presentation_E-PREST_SOLUTIONS.pdf` (fourni le 2026-10-25) ; offre technique V2.0 §1.1 (trois pôles, partenaire ALTIORA, besoin à l'origine de DINIKA), §2.4-2.5, §3.1 (gouvernance) et profils de l'équipe ; planning (jalons, RACI) ; dépôt (Docker, CI, `/health`, journal d'audit) |
| Fichiers | `docs/references/Memoire_chapitre2_E-PREST.docx` (hors Git) ; `docs/references/figure_2_1_organigramme.png` et son script `figure_2_1_organigramme.py` |
| Contenu | 2.1 informations générales (tableau 2.1) ; 2.2 historique et missions (tableau 2.2) ; 2.3 organigramme (figure 2.1) ; 2.4 domaines d'activité (tableau 2.3) ; 2.5 spécialisation en mise en production (tableau 2.4) ; 2.6 relations externes ; 2.7 projet DINIKA (tableaux 2.5, 2.6) ; 2.8 ressources humaines ; 2 416 mots |
| Vérifications | aucune information inventée : téléphone, adresse électronique, site web et encadreur académique laissés « [à compléter] » ; civilités des stagiaires non indiquées ; mots proscrits par le canevas absents (recherche automatique) |
| Écart entre sources | la présentation cite quatre domaines (objet social, dont le matériel) ; l'offre technique décrit trois pôles (dont la digitalisation et la formation à l'IA) : les deux sont présentés ; le rapprochement du tableau 2.3 est une interprétation à faire valider par E-PREST |
| Non vérifié | rendu visuel du .docx : l'export PDF de contrôle n'a pas pu être lancé (contrôle de sécurité de l'outil indisponible) |

---

## JT-038 — D8 terminé côté code : paper-trading en direct, journal persistant, routes /simulation (D-037)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-25 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : finir le projet au plus tôt, sans suivre le planning ni attendre l'encadreur ; seules les réponses des pistes Data et IA restent attendues |
| Fichiers | `paper_trading/live.py` (nouveau) ; `paper_trading/simulator.py` (`simuler_hors_echantillon_instruments`) ; `main.py` (3 routes, exécution des ordres dans `POST /bougie`) ; `conftest.py` (journal temporaire pour chaque test) ; `paper_trading/test_live.py` (13 tests), `tests/test_api_simulation.py` (4 tests) ; `docs/decisions.md` (D-037) ; `README.md` |
| Commandes | `.venv\Scripts\ruff.exe check .` ; `.venv\Scripts\python.exe -m pytest` |
| Résultats | ruff : aucune erreur ; **551 tests réussis**, 0 échec, couverture **99,61 %** (2 min 50 s). Un test avait échoué au premier passage (format d'horodatage « Z » au lieu de « +00:00 », erreur du test) : corrigé |
| Limites | stockage partagé du journal (PostgreSQL) : décision commune ; signal fusionné de D6 : contrat attendu de la piste IA (la source « fusion » est déjà acceptée) ; second instrument réel : attendu de la piste Data |

## JT-039 — Mémoire v4 : mise à jour complète hors éléments dépendant des autres
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-25 (UTC+03:00) |
| Fichier | `docs/references/RapportMemoire-M2_corrige_v4.docx` (hors Git, 96 pages) produit depuis la v3 (non modifiée) par un script hors dépôt qui clone les paragraphes et tableaux modèles de la v3 |
| Contenu | page de garde (RASOARINIRINA, Intelligence Artificielle), titres sans notes de travail, chapitre 2 E-PREST, chapitre 5 (US09-US10, tableau 5.4, dictionnaire, RG11, RG15, RG19-RG23), chapitre 6, 7.1.3, 7.3, 8.1 à 8.5 (16 routes), chapitre 9 (551 tests, 99,61 %), conclusion, glossaire, abréviations, annexes 1 à 4 (D-033 à D-037), résumé et abstract ; sommaire, listes des figures (16) et des tableaux (45) et table des matières générés par Word |
| Vérifications | rendu contrôlé page par page (export PDF de Word) : chapitre 2, tableau 5.4, chapitre 6, chapitre 9, sommaire, listes, table des matières, résumé ; corrections apportées : cellules alignées à gauche, en-têtes de tableau répétés, légendes liées à leur tableau, résumé sur nouvelle page |
| Restant (dépend d'autres personnes ou de l'utilisatrice) | coordonnées d'E-PREST et encadreur académique ; fonction de M. RANAIVOSOA sur la page de garde ; dates de consultation de la webographie et pages des ouvrages ; nouvelle capture de la figure 8.1 ; diagrammes UML 5.3 à 5.6 sans `data/flux_bougies.py` ni `paper_trading/live.py` ; chiffres définitifs après le pack v1.1 et le second instrument |

## JT-040 — Mémoire v5 : rédaction rendue plus naturelle et enrichie (128 pages)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « humaniser la RapportMemoire-M2_corrige_v4.docx et mettre cela environ de 130 pages » |
| Fichier | `docs/references/RapportMemoire-M2_corrige_v5.docx` et `_v5_apercu.pdf` (hors Git), produits depuis la v4 du 2026-10-26 10:16 (non modifiée) par un script hors dépôt ; tableaux et figures de la v4 déplacés, jamais recopiés ; arrêt du script si l'un d'eux n'est pas repris |
| Contenu | introduction, chapitres 3 à 9, conclusion, résumé et abstract réécrits (style impersonnel, sans « ci-dessus », « ci-dessous », « suivant », « précédent », « voici », « voilà ») ; ajouts : figure 4.1 (traitement actuel), tableaux 5.7 à 5.9 (cas d'utilisation), figures 6.1 et 6.2, formules des indicateurs et métriques avec exemple chiffré D4 (bougie du 2026-09-13), figures 8.4 à 8.6 (séquences, activité), extraits réels du journal d'audit et du journal D8, figures 9.1 à 9.3 et tableau 9.7, annexes 5 à 9 ; figure 7.3 redessinée (16 routes) ; chapitres 1 et 2 : légendes renumérotées par chapitre (texte du chapitre 2 non modifié) ; glossaire (+6) et abréviations (+5) triés |
| Données nouvelles | calculées par le moteur du dépôt, sans modification du code : walk-forward 250/60 sur le pack v1.0 (Sharpe 0,529, drawdown 6,06 %, 90 trades : 40 take-profit, 49 stop, 1 stop après gap ; gain moyen 39 355 $, perte moyenne 20 742 $ ; 59,8 % du temps en position ; capital au 2025-10-20 : 2 572 000 $) ; rejeu de la décision du 2025-10-20 par `SimulationEnDirect` dans un journal temporaire hors dépôt (1 contrat, sortie au stop le 2025-11-20, −10 083,18 $) |
| Vérifications | Word : champs mis à jour, 128 pages, 31 411 mots ; rendu PDF contrôlé (listes des figures et tableaux, figures 6.2, 7.3, 8.5, tableau 9.7, CV) ; erreur du script corrigée en cours de travail (recherche des légendes dans les listes au lieu du corps du texte) |
| Limites | `pre-commit` déclaré mais non installé sur le poste (décrit ainsi au 7.1.4) ; remerciements laissés tels quels (mélange « nous » / « je ») ; mêmes éléments restants que JT-039 |

## JT-041 — Mémoire v6 : enrichissement à 147 pages par des contenus vérifiés
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « donner moi la version humaniser apres l'amelioration environ de 150 pages » |
| Fichier | `docs/references/RapportMemoire-M2_corrige_v6.docx` et `_v6_apercu.pdf` (hors Git), reconstruits depuis la v4 avec les textes de la v5 enrichis ; v4 et v5 non modifiées |
| Commandes | `.venv\Scripts\python.exe -m pytest` (journal hors dépôt) ; scripts hors dépôt `experiences_v6.py`, `courbes_k_v6.py` (configuration modifiée en mémoire seulement, restaurée), extraction de `simuler_paper_trading_hors_echantillon` |
| Résultats | **551 tests réussis**, 0 échec, couverture **99,61 %** (4 min 34 s) ; walk-forward 250/60 avec k fixe : 1,5 → 39 trades, Sharpe −0,065, DD 11,1 % (sans coupe-circuit : 136 trades, Sharpe 0,339, DD 15,1 %) ; 2 → 99 trades, Sharpe 0,735 ; 2,5 → 72 trades, Sharpe 0,563 ; 3 → 58 trades, Sharpe 0,591 ; k appris → 90 trades, Sharpe 0,529 ; latence D2 : moyenne 0,28 ms, 99e centile 0,73 ms, maximum 1,6 ms ; walk-forward complet 1,1 s ; niveau de risque sur 4 190 séances : 1 656 faible, 1 244 modéré, 1 290 élevé |
| Ajouts au mémoire | contrat ES (3.1) ; synthèses de fin de chapitre (3 à 9) ; tableaux 5.10 à 5.12 ; contrôle qualité du pack (6.2) ; figure 6.3 ; 8.2 (structure du panneau) ; extraits de code (Wilder, intégrité du flux, exécution D8) et tableau 8.4 ; tableaux 9.8 à 9.10 et figure 9.4 ; annexes 10 à 15 (guide d'utilisation, couverture par module, tests par fichier, justification de D-034, analyse de sensibilité, registre des décisions) |
| Constats nouveaux | l'apprentissage de k ne fait pas mieux qu'une valeur fixe entre 2 et 3 (k = 2 choisi a posteriori : non adoptable sans validation indépendante) ; le coupe-circuit, une fois déclenché sans position ouverte, bloque définitivement les entrées (aucune règle de reprise) : **point à présenter à l'encadreur** ; aucune règle ni aucun paramètre modifiés dans le dépôt |
| Vérifications (JT-041) | Word : 147 pages, 37 956 mots ; rendu PDF contrôlé (listes, figure 9.4, tableau 8.4) ; deux explications corrigées après vérification (exemples de niveau de risque, taille de 2 contrats en juin 2026 due au capital et non à la volatilité) |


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

## JT-042 — Réponse Data du 2026-10-26 : protection Git des données livrées
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « commence par ajouter Reponse_Data_2026-10-26/ et docs/references/ au .gitignore » |
| Motif | la réponse de la piste Data (DA6) demande de ne jamais committer le pack ES v1.2 (données Databento à usage interne) ; les deux dossiers étaient non suivis mais **non ignorés** |
| Fichier | `.gitignore` : ajout de `Reponse_Data_2026-10-26/` et `docs/references/` |
| Commande | `git check-ignore -v ...` ; `git ls-files docs/references Reponse_Data_2026-10-26` |
| Résultat | les deux dossiers sont ignorés (règles lignes 16 et 17) ; aucun de leurs fichiers n'était suivi par Git |
| Limite | le CSV du pack v1.0 (`fixtures/integration/pack_es_v1/`) reste suivi et présent dans l'historique de `origin/main` (constat JT-033) : décision à prendre avec la piste Data et l'encadreur |
| Suites | corrections du client Data pour l'API 2.4.0 (réponse `{"bars": [...]}`, `limit=5000`, messages `snapshot` / `bars` du flux), puis backtest sur le pack v1.2 |

## JT-043 — Client Data aligné sur l'API 2.4.0 (D-038)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « oui, continuer » (corrections du client Data après la réponse DA1-DA10 du 2026-10-26) |
| Constat | 4 incompatibilités entre `data/` et l'API Data 2.4.0 (`README_API.md`, `openapi.json`, `test_api_v240.py`) : réponse `{"bars": [...]}`, 500 bougies par défaut, messages `snapshot` / `bars` du flux, `timeframe = "1d"` |
| Fichiers | `data/repository.py` (`series`, `barres_de_la_reponse`, `vers_bougie`, `LIMITE_SERIES`) ; `data/flux_bougies.py` (`decoder_message`, `revision_du_message`, journalisation `bougie_flux_revision`) ; `tests/test_data.py` (+3), `tests/test_api_data.py` (adapté), `tests/test_flux_bougies.py` (+3) ; `docs/decisions.md` (D-038) |
| Commandes | `.venv\Scripts\ruff.exe check .` ; `.venv\Scripts\python.exe -m pytest` |
| Résultats | ruff : aucune erreur ; **557 tests réussis**, 0 échec, couverture **99,61 %** (2 min 49 s) |
| Limites | aucun essai contre le vrai service de la Piste Data (port 8000, clé `X-API-Key` à décider en revue d'interfaces) ; révisions journalisées mais non appliquées ; pack ES v1.2 pas encore intégré |
| Suites | backtest de référence et analyse de sensibilité sur le pack v1.2 ; NQ comme second instrument par l'API |

## JT-044 — Pack ES v1.2 branché (D-039) ; défaut « position de 0 contrat » découvert
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « continuer » (brancher le pack v1.2, relancer le backtest et l'analyse de sensibilité) |
| Fichiers | `config/instruments.py` (`sha256_autres_versions`) ; `integration/pack_repository.py` (empreinte par version, rapport qualité v1.2, contrôle d'ordre, trous calculés) ; `scripts/generer_rapport_backtest.py` et `scripts/analyse_sensibilite_roll.py` (`DINIKA_PACK_DIR`, sortie par version, libellés) ; `tests/integration/test_pack_versions.py` (5 tests) ; `tests/scripts/test_analyse_sensibilite_roll.py` (adapté) ; `docs/rapport_backtest_ES_v1.2.md`, `docs/analyse_sensibilite_roll_ES_v1.2.md` (générés) ; `docs/decisions.md` (D-039) |
| Commandes | `set DINIKA_PACK_DIR=Reponse_Data_2026-10-26\quant_pack_ES_v1.2` puis `python -m scripts.generer_rapport_backtest` et `python -m scripts.analyse_sensibilite_roll` ; `ruff check .` ; `pytest` |
| Résultats | ruff : aucune erreur ; **562 tests réussis**, couverture **99,62 %** ; v1.2 250/60 : 85 trades, 44,7 %, Sharpe 0,529, DD 6,7 % ; acheter et conserver : 0,702 / 35,1 % ; prix bruts : 0,617 ; k appris (reconstitution) : 1,5 ×12, 2 ×25, 2,5 ×17, 3 ×17 ; k fixe 2 / 2,5 / 3 : Sharpe 0,621 / 0,617 / 0,616 ; D8 hors échantillon : 2 trades, capital final 2 025 441,73 $ |
| Défaut | position de 0 contrat ouverte par le simulateur D3 (D-039) : **À valider** ; mesure faite sur une copie hors dépôt, aucune règle modifiée |
| Limites | chiffres v1.2 non reportés dans le mémoire en attendant la décision sur le défaut ; données v1.2 hors Git |

## JT-045 — Correction D-040 (position de 0 contrat) ; rapports v1.0 et v1.2 régénérés
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Décision | M. V. RASOARINIRINA : « Corriger » le défaut et prendre le **pack v1.2** comme référence du mémoire (question posée le 2026-10-26) |
| Fichiers | `backtest/simulator.py` ; `paper_trading/simulator.py` ; `tests/backtest/test_bougie_entree.py` (+2), `paper_trading/test_paper_trading.py` (+1), `tests/backtest/test_walk_forward.py` et `tests/risk/test_perte_globale.py` (capital suffisant) ; `docs/rapport_backtest_ES_v1.0.md`, `docs/rapport_backtest_ES_v1.2.md`, `docs/analyse_sensibilite_roll_ES.md`, `docs/analyse_sensibilite_roll_ES_v1.2.md` (régénérés) ; `docs/decisions.md` (D-040) |
| Commandes | scripts de rapport (pack v1.0 puis `DINIKA_PACK_DIR` = pack v1.2) ; `ruff check .` ; `pytest` |
| Résultats | ruff : aucune erreur ; **565 tests réussis**, couverture **99,62 %** ; v1.2 250/60 : 86 trades, 45,3 %, Sharpe **0,601**, DD 6,4 % ; acheter et conserver 0,702 / 35,1 % ; prix bruts 0,633 |
| Suites | mémoire v7 : chiffres, figures et tableaux recalculés sur le pack v1.2 |

## JT-046 — Mémoire v7 : chiffres, tableaux et figures recalculés sur le pack v1.2
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-26 (UTC+03:00) |
| Décision | M. V. RASOARINIRINA : pack v1.2 comme référence du mémoire (D-040) |
| Fichier | `docs/references/RapportMemoire-M2_corrige_v7.docx` et `_v7_apercu.pdf` (hors Git), reconstruits depuis la v4 avec les textes v6 mis à jour ; v4 à v6 non modifiées |
| Sources des chiffres | scripts hors dépôt exécutés avec `DINIKA_PACK_DIR` = pack v1.2 (`donnees_v5.py`, `experiences_v6.py`, `courbes_k_v6.py`, `faits_v12.py`, `exemple_journal_d8.py`) ; rapports `docs/*_v1.2.md` ; pytest du 2026-10-26 (565 tests, 99,62 %) |
| Contenu mis à jour | introduction ; 6.2, 6.3 (exemple D4, figures 6.2 et 6.3, niveaux de risque) ; 7.2 ; 8.1 (pack v1.2, audit), 8.4 (k : 1,5 ×12, 2 ×24, 2,5 ×17, 3 ×18), 8.5 (signal, journal D8) ; 9.1 à 9.3 (tableaux 9.1, 9.2, 9.4 à 9.10, figures 9.1 à 9.4, défaut D-040) ; conclusion ; annexes 5, 6, 10 à 15 ; tableaux 6.1, 6.2, 6.4, 7.2, 8.2, 8.3, A.1 ; résumé et abstract |
| Résultats de référence (v1.2, 250/60) | 86 trades, 45,3 %, Sharpe 0,601, DD 6,4 % ; acheter et conserver 0,702 / 35,1 % ; k fixe 3 : Sharpe 0,758 (choix a posteriori, signalé comme tel) ; D8 : 2 trades, +1,27 % |
| Vérifications | Word : 150 pages, 39 097 mots ; rendu PDF contrôlé (tableaux 8.3, 9.4) ; vocabulaire du canevas vérifié ; trois formulations corrigées après vérification |
| Limites | tests automatisés sur le pack v1.0 (seul versionné) ; tableau 9.3 et annexe 13 décrivent des mesures v1.0, signalées comme telles |

## JT-047 — Réponse de la Piste IA (2026-10-27) : R1 et R2 traités (D-041)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-27 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « faire les tâches R1 et R2 » (document `docs/Reponse_Piste_IA_demandes_Quant.docx`) |
| Fichiers | `contracts/schemas.py` (v1.2.0 : `protocole_backtest` dérivé, `date_calcul_taux_reussite`, `ProtocoleValidation.resume`) ; `main.py` (date au moment de la chauffe, conservée par `POST /bougie`) ; `tests/test_contrat_signal_v1_1.py` (+4, version 1.2.0), `tests/test_api_routes_offre.py` ; `docs/contrat_signal_quantitatif.md` (§7 à §9) ; `docs/reponse_quant_R1_R2_piste_IA.md` (nouveau) ; `docs/decisions.md` (D-041) |
| R2 | 4 exemples réels v1.2.0 (pack v1.2, validés par `model_validate`) dans `docs/references/exemples_signal_quantitatif_v1.2.0/` (hors Git, licence DA6), générés par le script hors dépôt `exemples_signal_r2.py` ; précision : D8 calcule taille et stops avec `calculer_risque` à l'exécution, sans appeler `GET /risque/{id}/position` |
| Commandes | `ruff check .` ; `pytest` ; `set DINIKA_PACK_DIR=…v1.2` puis `exemples_signal_r2.py` |
| Résultats | ruff : aucune erreur ; **569 tests réussis**, couverture **99,62 %** |
| À valider | version 1.2.0 (et non 1.1.1) avec la Piste IA au gel du 28/10 ; envoi des exemples par voie privée |
| Suites | après le gel du Signal fusionné (30/10) : lecture de `GET /signaux/{id}` par D8 (IA9, IA10) et test de frontière D6 → D8 (C2) |

## JT-048 — PostgreSQL, filtre d'apprentissage et interface React (D-042, D-043, D-044)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-27 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « utiliser postgres ou firebase et intégrer aussi l'IA sur ma piste, puis utiliser des interfaces comme React mais pas Streamlit, et donner les commandes de test et de lancement » ; choix : PostgreSQL, modèle d'apprentissage, panneau React, installation des dépendances autorisée |
| Fichiers | nouveaux : `stockage/` (schema, depot), `ml/` (filtre_signal, evaluation), `scripts/evaluation_ml.py`, `frontend/`, `docs/schema_stockage_postgresql.sql`, `docs/evaluation_ml_ES.md`, `docs/evaluation_ml_ES_v1.2.md`, `tests/test_stockage.py`, `tests/ml/test_filtre_signal.py`, `tests/scripts/test_evaluation_ml.py` ; modifiés : `main.py` (routes `/historique/*`, `/ml/evaluation/{id}`, `/bougies/{id}`, CORS, écriture en base), `backtest/walk_forward.py` (`filtre_signaux`), `paper_trading/live.py` (observateur), `conftest.py`, `requirements-core.txt`, `pyproject.toml`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `README.md` |
| Dépendances installées | sqlalchemy 2.0.55, psycopg[binary] 3.3.6, scikit-learn 1.8.0 ; côté interface (npm) : react 18.3.1, vite 5.4.11, recharts 2.15.0, vitest 2.1.8 ; image postgres:16 |
| Commandes | `ruff check .` ; `pytest` ; `npm test` et `npm run build` (dans `frontend/`) ; `docker compose up -d base-quant` ; API avec `DINIKA_DATABASE_URL` et le pack v1.2 ; `python -m scripts.evaluation_ml` |
| Résultats | ruff : aucune erreur ; **591 tests réussis**, couverture **99,55 %** ; interface : 6 tests réussis, build réussi ; PostgreSQL réel : 1 backtest, 86 trades, 1 signal, 1 événement, 3 évaluations ; ML (v1.2) : AUC 0,458 et 0,470, filtre non retenu |
| Limites | Streamlit gardé tant que les autres pistes n'ont pas validé React (C3) ; le conteneur `dinika-base-quant` contient des données d'essai ; mot de passe PostgreSQL réservé au développement local ; aucun commit ni push |

## JT-049 — Priorité 1 : tick ES (D-045), interface alignée sur la configuration (D-046), README v1.2
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-27 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « commencer par la Priorité 1 et mettre l'interface compatible et cohérente avec celle dans le code » |
| Contrôle préalable | script hors dépôt `verif_champs.py` : chaque champ lu par les 7 composants React existe dans la réponse réelle de l'API (pack v1.2) |
| Fichiers | `config/instruments.py` (`taille_tick`, `libelle`) ; `risk/stops.py`, `risk/position_sizing.py` ; `main.py` (`GET /instruments`) ; `frontend/src/api.js`, `App.jsx`, `composants/Backtest.jsx`, `composants/PanneauRisque.jsx`, `test/App.test.jsx` ; tests Python (`test_exposition_stops.py`, `test_api_routes_offre.py`, `test_reference_pack_es.py`, `test_filtre_signal.py`, `paper_trading/test_portfolio.py`) ; `README.md` (section 4 sur le pack v1.2) ; `docs/contrat_signal_quantitatif.md` ; rapports et évaluations v1.0 et v1.2 régénérés |
| Commandes | `ruff check .` ; `pytest` ; `npx vitest run` ; `npm run build` ; scripts de rapport (v1.0, puis `DINIKA_PACK_DIR` = v1.2) ; API relancée, puis `GET /instruments`, `GET /signal/ES` et capture de l'interface |
| Résultats | ruff : aucune erreur ; **597 tests réussis**, couverture **99,55 %** ; Vitest : 9 tests réussis ; build réussi ; signal en direct : stop 7461,25 et take-profit 7924,00, tous deux sur le tick ; v1.2 250/60 : Sharpe 0,602 |
| Limites | le mémoire v7 cite encore 0,601 (v1.2) et 0,529 (v1.0), à mettre à jour ; les documents datés (`D3_processus.md`, `dossier_recette_J3.md`) gardent les valeurs de leur date ; aucun commit ni push |

## JT-050 — Finalisation backend, PostgreSQL, API, D7 et D8 (D-047 à D-050)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-30 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « Finaliser ce code alors sans attendre personne [...] Backend, SGBD avec PostgreSQL, API, et surtout l'interface de mon piste sur D7 et D8 » |
| Fichiers | `main.py`, `stockage/`, `contracts/schemas.py`, `paper_trading/simulator.py`, `paper_trading/live.py`, `paper_trading/signal_fusionne.py` (nouveau), `dashboard/alertes.py`, `frontend/`, `docker-compose.yml`, `.github/workflows/ci.yml`, `lancer.cmd`, `scripts/sauvegarder_base.cmd`, `scripts/restaurer_base.cmd`, `tests/test_finalisation_d7_d8.py`, `tests/test_stockage_postgresql.py` |
| Défaut reproduit puis corrigé | base arrêtée : 500 sur `/signal/ES` et `/simulation/performance` avant, 200 après (D-049) |
| Résultats | PostgreSQL réel : 3 tests réussis ; sauvegarde et restauration à l'identique ; Docker : `/health` ok, `/dashboard/ES` 200 sur le pack v1.2, interface 200 sur le port 8080 |
| Limites | pipeline CI non exécuté (aucun push) ; service IA réel et flux Data réel non essayés ; second instrument absent ; premier `/dashboard/ES` lent à froid (2,6 s en local, 12,6 s dans le conteneur) ; aucun commit ni push |

## JT-051 — Interface de démonstration
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-30 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « Améliorer la frontend (react) pour être démontrable, présentable et pour voir les fonctionnalités, les fonctionnements de mon piste » |
| Fichiers | `frontend/src/composants/` : `Parcours.jsx`, `RejeuCampagne.jsx`, `CalculRisque.jsx`, `SchemaWalkForward.jsx`, `TableauDeBord.jsx` (nouveaux), `App.jsx`, `Backtest.jsx`, `Graphiques.jsx`, `Historique.jsx`, `PaperTrading.jsx`, `PanneauRisque.jsx`, `Etat.jsx` ; `frontend/src/rejeu.js`, `format.js`, `styles.css` |
| Commandes | `ruff check .` ; `pytest` avec `DINIKA_TEST_POSTGRES_URL` ; `npx vitest run` ; `npm run build` ; captures Edge sans interface des onglets sur l'API réelle |
| Résultats | ruff sans erreur ; **629 tests réussis**, couverture **99,59 %** ; Vitest **30 tests réussis** ; build réussi ; rendu contrôlé à 1280 et 600 px |
| Non vérifié | largeur de 390 px (Edge impose une largeur minimale) ; clics dans un vrai navigateur (couverts par Vitest, le port de pilotage du navigateur restant fermé) ; contraste du thème sombre (validateur de palette sans sortie exploitable) ; jeu de données de la base : quelques essais du 27/10 restent visibles dans l'Historique |
| Suites | correction des chapitres 6, 8 et 9 du mémoire toujours à faire ; aucun commit ni push |

## JT-052 — Essai d'interface sans textes explicatifs, annulé à la demande
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-30 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : retirer les textes explicatifs, puis, après essai : « rester à la version précédente » |
| Fichiers | `frontend/src/` : `App.jsx`, `format.js`, `styles.css`, composants et `test/App.test.jsx` |
| Action | essai réalisé puis annulé ; `frontend/` étant hors Git, fichiers rétablis depuis leurs contenus d'avant l'essai |
| Incident | page blanche pendant l'essai : Vite avait gardé en cache un module lu vide pendant une réécriture ; la restauration utilise une écriture atomique |
| Résultats | Vitest : 30 tests réussis ; build réussi ; aucun module vide servi ; rendu réel contrôlé (Tableau de bord, Paper-trading) |
| Limites | aucun commit ni push ; suite Python non relancée, aucun fichier Python modifié |

## JT-053 — Mémoire v9 : chapitres 5 à 9 alignés sur le code, 149 pages, annexes en 2 pages
| Champ | Contenu |
|---|---|
| Date et heure | 2026-10-30 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : améliorer les chapitres 5 à 9 de `RapportMemoire-M2_&&&&Fin.docx` selon le code, humaniser et harmoniser le mémoire, 150 pages au plus, 3 pages d'annexes au plus |
| Fichiers | `docs/references/RapportMemoire-M2_corrige_v9.docx` et `_v9_apercu.pdf` (hors Git) ; la version Fin n'est pas modifiée (empreinte vérifiée) |
| Sources des chiffres | scripts hors dépôt relancés le 30/10 sur le code actuel et le pack v1.2 ; `docs/rapport_backtest_ES_v1.2.md`, `docs/evaluation_ml_ES_v1.2.md`, `docs/analyse_sensibilite_roll_ES_v1.2.md` ; pytest (629) et Vitest (30) du 30/10 |
| Contenu | architecture, base PostgreSQL (MLD, 6 tables, dictionnaire), règles RG24 à RG27, interface React (8 onglets), API (29 routes), filtre évalué, Signal fusionné, chapitre 9 recalculé ; figures 5.1, 5.4 à 5.7, 6.2, 6.3, 7.3, 8.1 à 8.8, 9.1 à 9.4 refaites ; annexes réduites de 15 à 3 |
| Vérifications | Word : 149 pages, champs mis à jour ; validation de structure réussie ; recherche des valeurs périmées ; numérotation des figures et tableaux contrôlée ; rendu des pages du chapitre 8 et des annexes contrôlé |
| Limites | chapitres 1 et 2 harmonisés sur le vocabulaire seulement ; surlignages en attente de M. V. RASOARINIRINA conservés (dates de consultation, pages, Scrum Master, note du tableau 3.5) ; capture de l'interface avec l'ordre d'essai du 27/10 ; essais réels Data et IA non faits ; CI non exécutée ; aucun commit ni push |

## JT-054 — Intégration du paquet temps réel de la Piste Data (D-051)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-06 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : analyser `DocDonneesReels` (Piste Data) et améliorer le code, notamment l'interface |
| Analyse | 10 fichiers ; 9 empreintes du manifeste conformes ; 4 fichiers `exemples_messages/` absents ; fichiers reçus à plat (le manifeste cite des sous-dossiers) ; scripts lus avant exécution (WebSocket local uniquement) |
| Fichiers | `data/moniteur_flux.py` (nouveau), `main.py`, `data/flux_bougies.py`, `frontend/src/composants/FluxTempsReel.jsx` (nouveau), `frontend/src/App.jsx`, `frontend/src/api.js`, tests, `.gitignore`, `.env.example`, `docs/decisions.md` |
| Commandes | `.venv\Scripts\python.exe -m pytest -q` ; `cd frontend && npx vitest run` ; simulateur `DocDonneesReels\serveur_flux_local.py --fichier ... --vitesse 20 --boucle` ; API sur le port 8150 |
| Résultats | voir D-051 ; Vitest 33/33 |
| Limites | rejeu, pas de flux en direct ; révisions et alertes testées par injection ; API Data réelle non essayée ; aucun commit ni push |

## JT-055 — Renouvellement du document d'initiation à la piste Quant (version 2)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-08 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : renouveler et améliorer `docs/references/DINIKA_Piste_Quant_Fonctionnement.docx` (et PDF) ; Data = D1 et D9, Quant = D2, D3, D4 ; avantages chiffrés, scénario complet ES, cas de refus, lecture des résultats et des écrans |
| Vérifications dans le code | règle d'entrée unique (`strategy/rules.py`, croisement clôture / SMA 20, achat seul) ; sortie uniquement au SL ou au TP (`paper_trading/live.py`) ; formules SL/TP/taille (`risk/stops.py`, `risk/position_sizing.py`) ; motifs de refus ; niveau de risque (`risk/niveau_risque.py`) ; D1 et D9 lus dans l'offre technique |
| Commandes | scripts en lecture seule (dossier temporaire) sur le pack ES v1.2 : `walk_forward_backtest_detaille(…, 250, 60, 2 000 000)`, `calculer_risque`, `expliquer_taille_nulle`, `evaluer_niveau_risque` ; génération docx (docx 9.0.2) ; PDF par Word |
| Résultats réels utilisés | 86 trades (39 gagnants, 47 perdants ; gains +1 632 925 $, pertes −973 572 $ ; ratio 2,02 ; 39 TP, 46 stops, 1 gap) ; trades réels du 05/08/2025 (TP, +46 350,89 $), du 03/04/2026 (TP, +48 939,86 $) et du 15/06/2026 (stop, −19 885,19 $) ; refus à 500 000 $ (minimum 771 250 $) |
| Livrable | document de 32 pages, 55 tableaux, 10 images ; ancienne version sauvegardée dans le dossier temporaire de la session |
| Limites | RSI/MACD présentés comme lecture de contexte, non comme règle testée ; documents de `docs/references/` hors Git ; aucun commit ni push |

## JT-056 — Version simple du document d'initiation (version 3)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-08 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : « c'est un peu trop compliqué » ; choix validé : version courte de 10-12 pages |
| Action | `docs/references/DINIKA_Piste_Quant_Fonctionnement.docx/.pdf` réécrit en version simple (11 pages, 15 tableaux, 5 images) : DINIKA en bref, D2/D3/D4 sans formules, 8 avantages en un tableau, deux exemples de décision, 4 écrans, conclusion, glossaire. La version 2 (32 pages) est conservée sous `DINIKA_Piste_Quant_Fonctionnement_detaille.docx/.pdf` |
| Chiffres | identiques à JT-055 (aucun nouveau calcul) |
| Limites | documents hors Git ; aucun commit ni push |

## JT-057 — Figure d'architecture : React + API (Streamlit retiré)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-08 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : la figure d'architecture montrait « Panneau Streamlit » ; utiliser la nouvelle version React + API |
| Constat | Streamlit existe encore comme panneau de secours (`dashboard/panel_quant.py`, D-044), mais n'est plus l'interface principale ; la figure indiquait aussi 29 routes et 8 onglets (réel : 32 routes, 9 onglets) |
| Action | figure redessinée (couche Présentation : Interface React → HTTP → API FastAPI, 32 routes, 9 onglets) ; image remplacée dans `Soutenance_DINIKA_Quant_v3.pptx` (diapositive 17) et `DINIKA_Piste_Quant_Fonctionnement_detaille.docx` ; PDF régénérés ; anciennes versions sauvegardées dans le dossier temporaire de la session |
| Vérification | diapositive 17 exportée et contrôlée visuellement ; document détaillé : 32 pages, 10 images |
| Limites | le code Streamlit n'est pas modifié ; documents hors Git ; aucun commit ni push |

## JT-058 — Démarrage du projet : Docker Desktop fermé, script `lancer.cmd` complété
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-09 (UTC+03:00) |
| Constat | `docker compose up -d base-quant` échouait (« failed to connect to the docker API … dockerDesktopLinuxEngine ») : Docker Desktop n'était pas lancé |
| Action | Docker Desktop démarré, base démarrée (`dinika-base-quant` healthy, PostgreSQL 16.15, 6 tables) ; `lancer.cmd` complété : démarrage et attente de Docker Desktop (3 min au plus), `docker compose up -d --wait`, simulateur du flux (8765), `PISTE_DATA_WS_URL`, API (8002), interface (5173), sans double lancement si un port est déjà occupé |
| Vérification | `cmd /c lancer.cmd` exécuté : base healthy, les trois services déjà lancés détectés ; `GET /health` : `"stockage":"ok"` ; interface : HTTP 200 |
| Remarque | un service Windows `postgresql-x64-16` écoute sur le port 5433 : pas de conflit avec la base Docker (5432) |
| Limites | lancement à froid complet (Docker fermé, aucun service lancé) non rejoué ; aucun commit ni push |

## JT-059 — Interface « plateforme DINIKA » : barre latérale de l'espace Trader
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-09 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : transformer l'interface React en plateforme DINIKA moderne, adaptée téléphone et ordinateur, avec une barre latérale : Tableau de bord (D7), Paper Trading (D8), Flux temps réel, Piste quantitative (D2, D3, D4), Historique (PostgreSQL), Profil |
| Fichiers | nouveaux : `frontend/src/navigation.js`, `preferences.js`, `composants/BarreLaterale.jsx`, `PisteQuant.jsx`, `Profil.jsx` ; modifiés : `frontend/src/App.jsx`, `styles.css`, `test/App.test.jsx`. Écrans existants (D2, D3, D4, D7, D8, flux, historique) inchangés |
| Choix | adresses inchangées (#tableau, #risque…) : liens et étapes du parcours conservés ; page d'accueil par défaut : tableau de bord ; « Piste quantitative » = sous-onglets Vue d'ensemble, D2, D3 (backtest, filtre d'apprentissage), D4, avec une présentation de chaque dimension dont les nombres viennent de `GET /instruments` ; Profil = préférences locales (nom, instrument, page d'accueil, thème) + règles de risque en lecture seule + état des services. Aucune authentification inventée : c'est écrit sur la page |
| Commandes | `cd frontend && npx vitest run` ; `npx vite build` (dossier temporaire) ; captures Edge sans fenêtre à 1440 px et 500 px |
| Résultats | Vitest : 37/37 réussis (33 existants adaptés + 4 nouveaux) ; compilation réussie ; captures : tableau de bord, D4, profil (ordinateur) et D4 (500 px) lisibles |
| Limites | rendu à 390 px non mesuré exactement (largeur minimale de l'outil de capture) ; aucune nouvelle dépendance ; aucun commit ni push |

## JT-060 — Couleurs de la barre latérale
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : fond de la barre #171D24, fond des rubriques sélectionnées #6CB0EE, bordure extérieure #313B46 |
| Action | `frontend/src/styles.css` : variables `--barre-fond`, `--barre-selection`, `--barre-bord` ; texte des rubriques sélectionnées en #0F1419 ; séparateurs internes en #313B46 |
| Vérification | contrastes calculés : texte sélectionné 8,0:1, texte normal 13,6:1, texte secondaire 7,0:1 (minimum 4,5:1) ; capture Edge contrôlée ; Vitest 37/37 |
| Limites | aucun commit ni push |

## JT-061 — Interface : bandeau discret, sans pastilles de services, sans « Vue d'ensemble », design « Pro »
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : retirer « Aide à la décision — simulation uniquement… », « API v1.0.0 », « PostgreSQL : connecté » ; retirer la « Vue d'ensemble » de la piste quantitative ; design professionnel respectant les principes d'IHM |
| Décision | le bandeau est un critère d'acceptation D7 (« bandeau d'avertissement permanent ») : choix validé par M. V. RASOARINIRINA de le garder en **version discrète** en bas de la barre latérale (« Simulation uniquement · aucun ordre réel · aucune promesse de gain ») |
| Action | grand bandeau supprimé ; pastilles API/PostgreSQL supprimées (affichées seulement en cas de panne ; état complet dans Profil) ; « Vue d'ensemble » retirée de la navigation (`Parcours.jsx` conservé et toujours testé seul) ; sous chaque titre, une phrase d'aide en langage simple ; design : en-tête collant, cartes arrondies avec ombre légère, sélecteur segmenté D2/D3/D4, fonctionnalités en étiquettes, tableaux aérés, focus visibles |
| Fichiers | `frontend/src/App.jsx`, `navigation.js`, `composants/BarreLaterale.jsx`, `composants/PisteQuant.jsx`, `styles.css`, `test/App.test.jsx` |
| Vérification | Vitest 38/38 ; compilation réussie ; captures Edge (1440 px et 500 px) contrôlées |
| Limites | rendu à 390 px non mesuré exactement ; aucun commit ni push |

## JT-062 — Filtre d'apprentissage déplacé dans la page D3
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : mettre le bouton « Filtre d'apprentissage » dans le contenu de D3, et non plus en onglet après D3 |
| Action | nouveau `frontend/src/composants/ValidationD3.jsx` (backtest puis bloc « Filtre d'apprentissage » avec bouton ouvrir / masquer, évaluation lancée seulement au clic) ; onglet et lien latéral « Filtre d'apprentissage » retirés (`navigation.js`, `PisteQuant.jsx`, `BarreLaterale.jsx`, `App.jsx`) ; ancienne adresse `#ml` = page D3 avec le filtre ouvert ; `ModeleML.jsx` inchangé |
| Vérification | Vitest 40/40 (2 nouveaux tests : pas d'onglet, bouton, appel `/ml/evaluation` uniquement après le clic ; adresse `#ml`) ; capture Edge de la page D3 contrôlée |
| Limites | aucun commit ni push |

## JT-063 — Sous-rubrique D2/D3/D4 sélectionnée : police dorée, sans fond ni cadre
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : police des sous-rubriques D2, D3, D4 sélectionnées dans la même couleur dorée que « IA indisponible : technique seule », sans cadre ni contour |
| Action | `frontend/src/styles.css` : `.sous-liens a.actif` en #E3B341, gras, fond transparent (le fond bleu #6CB0EE est retiré pour ces sous-rubriques : doré sur bleu = contraste 1,2:1, illisible) ; rubrique principale « Piste quantitative » inchangée |
| Vérification | contraste #E3B341 sur #171D24 : 8,7:1 ; capture Edge contrôlée ; Vitest 40/40 |
| Limites | aucun commit ni push |

## JT-064 — D2, D3, D4 retirés de la barre latérale ; dimension ouverte en doré dans la page
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : ne plus montrer D2, D3, D4 comme éléments distincts de la barre latérale ; les garder dans la rubrique Piste quantitative, la dimension sélectionnée en doré (couleur de « IA indisponible : technique seule »), sans cadre ni bouton |
| Action | `BarreLaterale.jsx` : sous-liens supprimés (6 liens au total) ; `styles.css` : sélecteur D2/D3/D4 de la page réduit à des libellés texte, sans fond, cadre ni ombre, la dimension ouverte en `var(--avertissement)` (#E3B341 thème sombre, #7D5600 thème clair) et en gras ; tests : navigation D2/D3/D4 via « Piste quantitative » puis l'onglet |
| Incident | une première suppression des sous-liens avait laissé des balises orphelines (fichier de tests non chargé, 6 tests exécutés au lieu de 40) ; corrigé puis vérifié |
| Vérification | Vitest 40/40 (assertion ajoutée : aucun lien D2/D3/D4 dans la barre) ; capture Edge contrôlée |
| Limites | aucun commit ni push |

## JT-065 — Retour au design précédent ; « Piste QUANT » avec la dimension ouverte en doré
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : revenir au design précédent sans autre changement visuel ; dans la barre latérale, garder seulement « Piste QUANT » et afficher dessous D2, D3 ou D4 en doré selon la dimension ouverte ; navigation D2/D3/D4 conservée dans le contenu |
| Action | `styles.css` : bloc JT-064 (onglets en texte doré) retiré, retour au sélecteur segmenté de JT-061 ; styles des anciens sous-liens dorés (JT-063) retirés ; `navigation.js` : libellé « Piste QUANT » ; `BarreLaterale.jsx` : sous « Piste QUANT », code de la dimension ouverte en #E3B341 sur une petite pastille #171D24 (doré direct sur le fond bleu #6CB0EE = 1,19:1, illisible ; avec la pastille = 8,7:1) |
| Vérification | Vitest 40/40 (assertion ajoutée : « D4 » affiché sous « Piste QUANT » sur la page D4) ; capture Edge contrôlée |
| Limites | aucun commit ni push |

## JT-066 — « Piste QUANT » : ligne « D2 · D3 · D4 » conservée, seul le code ouvert en doré
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : sous « Piste QUANT », colorer en doré D2, D3 ou D4 selon la sélection, le reste sans changement de couleur ni de place |
| Action | `BarreLaterale.jsx` : la ligne « D2 · D3 · D4 » est toujours affichée ; seul le code de la dimension ouverte reçoit la classe `code-dore` ; `styles.css` : pastille compensée (marge négative) et sans gras, pour ne déplacer aucun caractère |
| Vérification | Vitest 40/40 (texte de la ligne inchangé « D2 · D3 · D4 », seul « D4 » doré sur la page D4) ; captures Edge comparées (page D3 et tableau de bord) |
| Limites | aucun commit ni push |

## JT-067 — Séparation du dépôt en `backend/` et `frontend/`
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : séparer clairement le frontend (React) et le backend (API, logique métier, base de données), chacun avec sa propre organisation, en gardant la communication par les API existantes |
| Décision | plan présenté puis validé par M. V. RASOARINIRINA (option « appliquer le plan ») : backend dans `backend/`, frontend inchangé dans `frontend/`, `.venv` et données sous licence à la racine, aucune installation, aucun commit |
| Action | `git mv` de 129 éléments suivis vers `backend/` (main.py, audit, backtest, config, contracts, dashboard, data, fixtures, indicators, integration, logs, paper_trading, risk, scripts, services, strategy, tests, conftest.py, pyproject.toml, requirements, Dockerfile, .dockerignore) ; `mv` des dossiers non suivis `ml/` et `stockage/`. Adaptations : `docker-compose.yml` et `docker-compose.tls.yml` (build `./backend`, journal `./backend/logs`), CI (tâche Python dans `backend/`), `.pre-commit-config.yaml` (pytest dans `backend/`), `.gitignore` (`backend/logs`), `lancer.cmd` (API lancée depuis `backend\`, pack en chemin absolu), scripts de rapports (sortie dans `docs/` de la racine), scripts de sauvegarde (dossier `sauvegardes\` de la racine), test TLS (fichiers de déploiement à la racine), un test qui modifiait une variable supprimée (`RACINE`). Nouveaux : `backend/README.md`, `frontend/README.md`, `frontend/.env.example` ; section « Organisation du dépôt » dans `README.md` |
| Commandes | `docker compose stop piste-quant interface-quant` ; `git mv …` ; `cd backend && ..\.venv\Scripts\python.exe -m ruff check .` et `-m pytest` ; API de test sur le port 8150 depuis `backend/` ; `docker compose up -d --build piste-quant interface-quant` ; `cd frontend && npx vitest run` |
| Résultats | ruff : aucune erreur ; pytest : 641 réussis, 1 échec (variable `RACINE` supprimée, test corrigé, `tests/scripts` 17/17 ensuite), 3 ignorés, couverture 99,13 % ; API depuis `backend/` : `/health` stockage ok, `/dashboard/ES` pack v1.2 intègre, CORS 5173 autorisé ; Docker : 3 conteneurs healthy, interface 8080 → HTTP 200, l'interface appelle `http://localhost:8002` ; Vitest 40/40 |
| Limites | suite pytest complète non relancée après la correction du seul test en échec (le dossier `tests/scripts` l'a été) ; renommages indexés par `git mv` mais **aucun commit** ; à signaler aux pistes Data et IA avant fusion |

## JT-068 — D2, D3, D4 de retour sous « Piste QUANT », sélection en doré #D4AF37 synchronisée
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : garder D2, D3, D4 sous « Piste QUANT » dans la barre latérale, sans fond ni cadre ; texte de la rubrique sélectionnée en doré #D4AF37 ; sélection synchronisée avec le contenu ; autres rubriques inchangées |
| Action | `frontend/src/composants/BarreLaterale.jsx` : sous-liens D2/D3/D4 rétablis, classe `actif` calculée sur la même page que le sélecteur du contenu ; ligne « D2 · D3 · D4 » sous « Piste QUANT » redevenue un texte simple (la pastille dorée de JT-066 est retirée : le doré est désormais porté par le lien sélectionné) ; `styles.css` : `.sous-liens a.actif` en #D4AF37, fond transparent |
| Vérification | contraste #D4AF37 sur #171D24 : 8,1:1 ; Vitest 40/40 (synchronisation testée dans les deux sens : contenu → barre latérale, barre latérale → contenu) ; capture Edge contrôlée |
| Limites | aucun commit ni push |

## JT-069 — « Piste QUANTITATIF D2, D3, D4 » : seul le code ouvert en doré, sans lien séparé
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : supprimer les liens D2, D3, D4 de la barre latérale ; afficher « Piste QUANTITATIF » et le texte « D2, D3, D4 », seul le code sélectionné en doré, synchronisé avec le contenu ; ni fond, ni bouton, ni cadre, ni contour |
| Action | `navigation.js` : libellé « Piste QUANTITATIF », code « D2, D3, D4 » ; `BarreLaterale.jsx` : sous-liens retirés, code ouvert marqué `code-dore` ; `styles.css` : `.code-dore` = couleur #D4AF37 seulement (pastille de JT-066 retirée) |
| Vérification | Vitest 40/40 (6 liens dans la barre ; texte « D2, D3, D4 » ; doré synchronisé D4 → D2 → D3 depuis le contenu) ; capture Edge contrôlée |
| Point ouvert | quand la rubrique est sélectionnée, son fond bleu #6CB0EE (JT-060) fait passer le contraste du doré à **1,10:1** (minimum d'accessibilité : 4,5:1) : le code doré est peu visible. Choix à faire par M. V. RASOARINIRINA |
| Limites | aucun commit ni push |

## JT-070 — Code D2/D3/D4 sélectionné rendu lisible (pastille et contour)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : ajouter fond, bouton ou contour au code D2, D3 ou D4 sélectionné si nécessaire pour la lisibilité (suite au point ouvert de JT-069) |
| Action | `frontend/src/styles.css` : `.code-dore` = texte #D4AF37 sur pastille #171D24 (couleur de la barre) avec contour doré fin ; sans marge négative (une première version masquait la virgule voisine) |
| Vérification | contraste 8,1:1 (au lieu de 1,10:1) ; captures Edge des pages D2, D3, D4 contrôlées, virgules visibles ; Vitest 40/40 |
| Limites | aucun commit ni push |

## JT-071 — Speech (15 min) et diaporama de soutenance v4
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : speech de 15 min et diaporama pédagogique tirés de `RapportMemoire-M2_corrige_v9.docx` et du projet, plan en 6 parties ; diapositives 1 à 3 imposées (téléphones en silencieux, page de garde, remerciements nominatifs) |
| Sources | rapport v9 (introduction, chap. 1 à 4, 5.1, 9, conclusion) ; captures réelles de l'interface actuelle (10/11/2026) ; diagrammes et figures existants (cas d'utilisation, walk-forward, architecture React + API) |
| Livrables | `docs/references/Soutenance_DINIKA_Quant_v4.pptx` (23 diapositives, notes = speech) et `_apercu.pdf` ; `docs/references/Speech_Soutenance_DINIKA.docx` et `.pdf` (9 pages : minutage, texte par diapositive, « À retenir », conseils) |
| Chiffres | ceux du rapport v9 : 86 trades, 45 % gagnants, Sharpe 0,602 / 0,702, drawdown 6,4 % / 35,1 %, +33 % / +393 %, D8 2 trades +1,27 %, 659 tests, couverture 99,59 % ; API « une trentaine de routes » (29 dans le rapport, 32 dans le code actuel) |
| Vérification | rendu des 23 diapositives contrôlé (PowerPoint) ; rendu du document Word contrôlé |
| Limites | durée prévue 16 min (2 086 mots, environ 15 min 30 s à 135 mots/min) ; date de soutenance, président et examinateur « à compléter » ; documents de `docs/references/` hors Git ; aucun commit ni push |

## JT-072 — Vérification du speech et du diaporama v4 contre le code et le projet
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-10 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : le speech et les diapositives correspondent-ils au code et au projet ? |
| Vérifié conforme | règle d'entrée (croisement clôture / SMA 20, `strategy/rules.py`) ; risque 1 %, k = 2,5, ratio 2, capital 2 000 000 $ (`config/instruments.py`) ; valeurs du 13/09/2026 et calcul D4 (2 contrats, SL 7 461,25, TP 7 924) recalculés par `calculer_risque` ; walk-forward 250/60, 71 fenêtres, 86 trades, 45,3 %, Sharpe 0,602, drawdown 6,4 % (`walk_forward_backtest_detaille`) ; « acheter et garder » +393,3 %, Sharpe 0,702, drawdown 35,1 % (`docs/rapport_backtest_ES_v1.2.md`) ; 32 routes (« une trentaine ») ; 6 rubriques et mention « simulation uniquement » dans l'interface ; 3 conteneurs Docker ; frontend séparé du backend |
| Corrigé | diapositive UML : figure 7 réelle du mémoire (Visual Paradigm) au lieu d'un dessin refait ; figure d'architecture : « 6 rubriques » au lieu de « 9 onglets » ; speech Scrum : sprint 4 encore en cours (fin le 20/11) |
| Écart signalé | tests : diaporama = rapport v9 (629 + 30 = 659, couverture 99,59 %) ; code actuel = 645 tests Python collectés + 40 tests d'interface = 685, couverture 99,13 % (exécution du 10/11/2026) |
| Non vérifié | API Docker arrêtée au moment du contrôle : écran non recapturé ; valeurs vérifiées par appel direct du code |
| Limites | aucun commit ni push |

## JT-073 — PresentationMemoire.pptx : images réelles à la place des images factices, textes superposés corrigés
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-11 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : améliorer `PresentationMemoire.pptx` (sa propre maquette, 23 diapositives) et remplacer les images factices « 600 × 400 » : logo ENI (7), logo E-PREST (8), cas d'utilisation UML (13), puis les images correspondantes |
| Action | nouvelle image haute définition par diapositive, au format et aux coins arrondis du cadre d'origine : 7 logo ENI ; 8 logo E-PREST ; 13 figure 7 du mémoire (cas d'utilisation, Visual Paradigm) ; 14 schéma walk-forward ; 15 architecture React + API ; 16 tableau de bord ; 17 D2 indicateurs ; 18 D4 risque ; 20 Paper Trading (captures réelles du 10/11/2026). Textes superposés supprimés et fusionnés : diapositive 11 (« Piste Data » sur « Flux Entrant »), diapositive 16 (« 13/09/2026 » sur « Marché », « Stop: 7 461,25 » sur « Risque ») |
| Fichiers | `docs/references/PresentationMemoire_v2.pptx` et `_apercu.pdf` ; l'original `PresentationMemoire.pptx` est inchangé |
| Vérification | rendu PowerPoint des 23 diapositives contrôlé ; recherche automatique des zones de texte superposées sur toutes les diapositives (seules 11 et 16 en avaient ; la 15 a des étiquettes empilées volontairement, sans défaut visible) |
| Limites | notes du présentateur non modifiées ; aucun commit ni push |

## JT-074 — Discours de soutenance corrigé, aligné sur PresentationMemoire_v2.pptx
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-11 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : corriger le discours (`SpeetcMemoire.docx`) pour qu'il corresponde aux diapositives de `PresentationMemoire_v2.pptx` ; simple, naturel, termes techniques expliqués ; problématique, objectifs et démonstration soignés ; 15 minutes |
| Sources | `docs/references/SpeetcMemoire.docx` (le fichier « -V1 » n'existe pas ; deux copies identiques) ; `docs/references/PresentationMemoire_v2.pptx` modifiée le 11/11/2026 à 16:34 (version la plus récente, 25 diapositives) |
| Écarts corrigés dans le discours | numérotation décalée (diapositives de transition, « Résultats attendus » et « Moyens » inexistantes) ; parties manquantes (ENI, solution, UML, D2, D3) ; « bandeau permanent » remplacé par la mention discrète actuelle ; « 0,18 seconde » retiré (absent du mémoire et des diapositives) ; « graphique du bas » retiré (absent de la diapositive 20) |
| Livrable | `docs/references/SpeetcMemoire-V2.docx` et `.pdf` (9 pages) : minutage, texte par diapositive avec gestes de démonstration [entre crochets], « À retenir », points à corriger, conseils ; 2 133 mots, environ 15 min 30 s à 135 mots/min |
| Points signalés sur les diapositives | 2 : date et jury absents ; 3 : « Rchard » ; 7 : noms des parcours (ASRS sur la diapositive, ISRI dans le mémoire) ; 10 : espaces et accords de la problématique ; 13 : fin du projet le 13/11 (diapositive) contre le 20/11 (mémoire) ; 22 et 23 : doublon |
| Limites | l'original `SpeetcMemoire.docx` et la présentation ne sont pas modifiés ; aucun commit ni push |

## JT-075 — Mémoire : corrections de l'encadreur appliquées à RapportMemoire-M2_corrige_v1.docx
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-12 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : appliquer les consignes de l'encadreur (introduction, chapitres 4, 5, 6 et 8) en s'inspirant de la présentation de `Memoire_Mandrindra_2700_GB_V3.pdf`, style académique naturel |
| Livrables | `docs/references/RapportMemoire-M2_corrige_v1_revise.docx` et `.pdf` (162 pages) ; `docs/references/figures_uml_v1_revise/` (modèle du domaine et diagramme de classes global) ; l'original `RapportMemoire-M2_corrige_v1.docx` est inchangé (empreinte MD5 identique à la copie de travail) |
| Corrections | introduction sans noms de méthode, langage, outil, SGBD ni langages ; 4.1.2 séparé en tableau matériel et tableau logiciel ; 4.3.1 solutions 1 à 4 énumérées avec exemples puis tableau comparatif par critères ; 4.3.2 onze blocs (tableau comparatif, choix retenu et justification, présentation) : gestion de projet, langage de modélisation (BPMN/UML, plus aucune comparaison Merise/UML), outil de modélisation, validation, langage, framework backend, indicateurs, SGBD, frontend, conteneurisation, environnement de développement ; 5.4 sans texte ; 5.5 dictionnaire à 5 colonnes (Nom, Description, Type, Taille, Commentaire), 95 entrées alignées sur `contracts/schemas.py`, `config/instruments.py`, `stockage/schema.py` et `ml/filtre_signal.py` ; 5.8 et 5.10 redessinés depuis une même description (5.8 sans méthodes, 5.10 avec types et méthodes réelles du code) ; 6.2 trois emplacements de captures (CSV, manifeste et rapport de qualité, échantillon du filtre) ; 6.3 cinq paragraphes appuyés sur 12 références ; 8.2 six emplacements de captures ; 12 références web [37]-[48] et 12 références [49]-[60] |
| Renvois | 97 renvois écrits à la main renumérotés (67 tableaux, 40 figures) ; six renvois faux ou à l'ancien format corrigés (« figure 14 » pour le déploiement → figure 13 d'origine, « tableau 6.4 », « tableau 4.6 », « tableau 4.7 », « figures 5.1 à 5.7 », « figure 8.1 ») |
| Vérification | renvois contrôlés automatiquement (aucun écart) ; largeur des 80 tableaux mesurée dans Word (aucun dépassement de marge) ; PDF exporté par Word : aucune erreur de champ, numérotation et listes à jour |
| À compléter par M. V. RASOARINIRINA | caractéristiques du matériel de l'entreprise et exigences logicielles marquées [À COMPLÉTER] ; captures d'écran des 9 emplacements ; diagrammes 5.8 et 5.10 à reproduire dans Visual Paradigm si le mémoire affirme qu'ils y ont été réalisés ; modèle logique (figure 23) à corriger dans Visual Paradigm (table `evenements_simulation` nommée par erreur `campagnes_simulation`, types JSON de `details` et `journal`, `trades.taille` entier, majuscules) ; vérifier les références bibliographiques ajoutées |
| Limites | aucun commit ni push |

## JT-076 — Mémoire, révision 2 : diagrammes nets, captures réelles, introduction et section 6.3
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-12 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : corriger `RapportMemoire-M2_corrige_v1_revise.docx` selon les recommandations de l'encadreur : moins de « DINIKA », vraies captures et données issues du code, mêmes noms de champs dans le dictionnaire, les diagrammes et le chapitre 8 ; introduction (3e paragraphe) sans noms d'outils ; chapitre 5 sans descriptions textuelles après le cas d'utilisation global, images nettes pour tous les diagrammes et le Gantt ; référence bibliographique en 6.3 |
| Livrables | `docs/references/RapportMemoire-M2_corrige_v1_revise2.docx` et `.pdf` (162 pages, 61 tableaux, 41 figures) ; `docs/references/figures_v1_revise2/` (22 images) ; `RapportMemoire-M2_corrige_v1_revise.docx` inchangé (MD5 454f7945…) |
| Diagrammes | Gantt, cas d'utilisation, classes Sprint 2 et sprints 3-4, paquetages, déploiement, modèle logique, deux diagrammes de séquence redessinés par script (environ 3 300 à 3 700 px de large) ; noms de classes, fonctions, tables et conteneurs vérifiés dans le code et dans docker-compose ; dépendances des paquetages calculées à partir des imports ; modèle logique aligné sur `stockage/schema.py` (`evenements_simulation`, colonnes JSON, `trades.taille` entier) |
| Captures et données réelles | 11 captures de l'interface React (Edge headless, protocole DevTools, échelle 2) prises le 12/11/2026 sur la base PostgreSQL et le pack ES v1.2 ; flux temps réel capturé avec une API locale temporaire (port 8012) reliée au simulateur local, arrêtée ensuite ; 3 images de données lues dans le pack ou calculées par `ml/filtre_signal.py` (extrait CSV, manifeste et rapport de qualité, 8 des 251 signaux étiquetés, valeur de chauffe laissée vide) |
| Texte | introduction réécrite sans nom d'outil ; « DINIKA » de 36 à 19 occurrences dans le PDF (restent : première mention, résumés, variables comme DINIKA_PACK_DIR et noms de conteneurs) ; descriptions textuelles et tableaux 31 à 36 supprimés ; 5.9, 8.2 (six rubriques, tableau des rubriques), rejeu de la campagne alignés sur les captures ; 6.3 : citations [3], [6], [49]-[59] dans le texte et le tableau de comparaison ; dictionnaire complété de 19 attributs des diagrammes de conception |
| Commandes | `python diagrammes_v2.py diag` ; `python captures.py <port> captures` ; `images_donnees.py` (calcul avec `.venv`, rendu avec le Python système) ; `python corriger_memoire_v3.py original_v1.docx brouillon_v3.docx modele_domaine.png classes_global.png` ; `python maj_word.py …` (dossier de travail temporaire de la session) |
| Vérification | assertions du script toutes vérifiées ; PDF (pdftotext) : 0 erreur de champ, 0 jeton de renvoi, 0 emplacement réservé, 0 « Description textuelle » ; rendu de 8 pages contrôlé |
| Écarts signalés, non corrigés | « 29 routes » (texte, tableau 47, conclusion, annexe) alors que le code en expose 32 ; « 30 tests Vitest … huit onglets » (chapitre 9) alors que l'interface a six rubriques et 40 tests ; cellules [À COMPLÉTER] du tableau 17 et du tableau 18 (matériel de l'entreprise) ; références [49]-[60] placées après [7] dans la bibliographie |
| Limites | diagrammes produits par script et non par Visual Paradigm ; aucun commit ni push |

## JT-077 — Mémoire, révision 3 : bordure de couverture et dictionnaire des données (tableau 36)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-15 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : garder la bordure sur la seule page de couverture, sans page vide bordée avant le CV ; tableau 36 : tailles précises au lieu de « Variable », colonne Commentaire = exemple au format de la rubrique |
| Source | `RapportMemoire-M2_corrige_v1_revise2.docx` dans la version modifiée par l'étudiante le 15/11/2026 à 19:41 (MD5 1beade23…), conservée intacte ; tableau 36 vérifié identique à la version générée |
| Cause de la page vide | paragraphe contenant seulement un saut de page juste avant le saut de section de la couverture : il créait une page vide appartenant encore à la section bordée |
| Corrections | saut de page supprimé ; bordure limitée à la première page de la section (`display="firstPage"`) ; tableau 36 reconstruit (111 rubriques) : tailles « Variable » remplacées par les longueurs mesurées sur les données réelles (candidats_multiplicateur_atr 20, courbe_capital 34, derniers_closes 169, details 161, journal 587), tailles trop courtes pour leur exemple réel corrigées (auc 6, pourcentage_risque_engage 8) ; colonne « Commentaire (exemple) » : valeur réelle avec unité, tirée de la configuration ES, du pack v1.2, des calculs du moteur (signal, backtest 250/60, campagne, filtre ML), des captures du 12/11/2026 et du journal D8 ; phrase d'explication ajoutée sous les types |
| Commandes | `exemples_dico.py` (Python du projet, depuis backend/) ; `python corriger_r3.py source_utilisatrice.docx brouillon_r3.docx` ; Word : mise à jour des seuls numéros de page du sommaire et des listes, export PDF |
| Vérification | Word : section 1 = page 1 (bordure active), CV en page 2 sans bordure ; 167 pages ; 111 lignes contrôlées dans le XML ; contrôle automatique taille ≥ longueur de chaque exemple ; aucune erreur de champ dans le PDF |
| Livrables | `docs/references/RapportMemoire-M2_corrige_v1_revise3.docx` et `.pdf` ; revise2 inchangé |
| Limites | la page de couverture reste au format Lettre US (12240 × 15840) alors que le reste est en A4 : non modifié, à valider ; aucun commit ni push |

## JT-078 — Mémoire, révision 4 : modèle du domaine et diagramme de classes de conception global redessinés
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-15 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : refaire les figures 8 (modèle du domaine) et 11 (classes de conception global) sur la même base (mêmes classes et attributs), sans aucune méthode dans le modèle du domaine, avec les méthodes dans le diagramme global ; images très lisibles ; éviter les associations 1–1 |
| Action | nouveau générateur `domaine_classes_v3.py` : une seule description (9 classes, attributs typés, 9 associations) pour les deux figures ; compartiment des méthodes uniquement dans la figure 11 (22 méthodes, toutes vérifiées dans le code) ; police Calibri 11,5 pt (environ 7 pt une fois l'image à 17 cm), 300 ppp, 3 660 px de large |
| Multiplicités | plus aucune association 1–1 : concerne 1 / 0..* ; est validé par 1..* / 0..1 ; cote 1 / 0..* ; produit 1 / 0..1 ; dimensionné par 0..1 / 1 ; justifié par 1..* / 0..1 ; décrite par 0..* / 1 ; regroupe 0..1 / 1 ; agrège 1 / 0..* (contrôle automatique dans le script) |
| Document | source : `RapportMemoire-M2_corrige_v1_revise3.docx` (MD5 7a96fac9…, inchangé) ; figures 8 et 11 remplacées à leur place ; figure 11, ancrée en flottant au milieu du paragraphe de 5.10, replacée en ligne après ce paragraphe ; « leurs types et leurs méthodes » → « leurs méthodes » (les types figurent désormais dans les deux diagrammes) ; numéros de page du sommaire et des listes mis à jour |
| Vérification | même nombre d'images avant et après (55 références d'image) ; PDF sans erreur de champ ; rendu des pages 79 et 82 contrôlé ; 166 pages |
| Livrables | `docs/references/RapportMemoire-M2_corrige_v1_revise4.docx` et `.pdf` ; images dans `docs/references/figures_v1_revise2/` (`fig_modele_domaine_v4.png`, `fig_classes_global_v4.png`) |
| Limites | figures produites par script, non par Visual Paradigm ; aucun commit ni push |

## JT-079 — Mémoire, révision 5 : colonne Commentaire du tableau 36 = format de la rubrique
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-15 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : dans le tableau 36, la colonne Commentaire donne le format de la rubrique (ex. date : AAAA-MM-JJ HH:MM:SS) quand c'est utile ou important ; sinon, cellule vide |
| Source | `RapportMemoire-M2_corrige_v1_revise4.docx` (MD5 ae1fe60d…, inchangé) ; Nom, Description, Type et Taille relus dans le tableau et conservés |
| Action | `corriger_r5.py` : 81 rubriques avec un format (dates AAAA-MM-JJ HH:MM:SS (UTC), booléens 0 ou 1, valeurs autorisées lues dans le code — niveau, decision, conviction, mode_fusion, motif_sortie, type, origine_donnees —, identifiants hexadécimaux, versions, ratios de 0 à 1, pourcentages, prix en points, montants en dollars, listes et objets JSON) ; 30 cellules vides ; en-tête redevenu « Commentaire » ; phrase d'explication sous les types adaptée |
| Vérification | contrôle automatique : format date uniquement sur les rubriques de type D, « 0 ou 1 » uniquement sur le type B ; PDF sans erreur de champ ; 166 pages ; rendu contrôlé |
| Livrables | `docs/references/RapportMemoire-M2_corrige_v1_revise5.docx` et `.pdf` |
| Limites | aucun commit ni push |

## JT-080 — Questions-réponses sur la piste Quantitative (document Word)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-15 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : mettre en document Word les réponses aux cinq questions (capital de 2 000 000 $, argent réel, achat seul, prédiction avec les données passées, fonctionnement des trois pistes) et la synthèse du rôle de la piste et de D2, D3, D4 |
| Sources des réponses | `backend/config/instruments.py` (D-012, D-031, D-034), README (décisions), mémoire et résultats réels du pack ES v1.2 (86 trades, 45,3 %, Sharpe 0,60, drawdown 6,4 % ; campagne +1,27 % ; AUC 0,46 et 0,47) |
| Livrables | `docs/references/Questions_Reponses_Piste_Quant.docx` et `.pdf` (4 pages, A4, Times New Roman) ; script `qr_docx.js` (dossier de travail de la session) |
| Vérification | ouverture et export PDF par Word ; rendu des pages contrôlé |
| Limites | aucun commit ni push |

## JT-081 — Mémoire final : réparation de revise5 et mise en forme selon le canevas ENI (IA Dev)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-16 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : version propre de `MemoireVF-Violette.pdf`, ajustée, mise en forme et mise en page (alignement, espacements) selon le canevas ENI « IA Dev » ; livrer en Word et en PDF |
| Constat | `RapportMemoire-M2_corrige_v1_revise5.docx` (enregistré le 16/11 à 01:13) endommagé : tout le corps enfermé dans un champ Word (texte devenu code de champ), Word n'affichait qu'une page vide ; `MemoireVF-Violette.pdf` (00:46) antérieur à l'incident |
| Réparation | `reparer_champ.py` : texte du champ englobant rendu en texte normal, 408 vrais champs imbriqués conservés ; texte identique au PDF (42 431 mots, 0 passage différent) |
| Mise en forme (canevas) | `mise_en_forme.py`, `finaliser.py`, `numeros_titres.py` : A4 partout ; page vide n° 2 supprimée (section vide après la couverture) ; puces uniformisées (• puis –) ; texte courant justifié, interligne 1,5, 8 pt après, sans retrait de 1re ligne ; 166 paragraphes vides en trop supprimés ; titres « PARTIE I. … », « CHAPITRE N. … », numéros « 3.1. » et « 4.1.1. » ; « LISTE DES ABRÉVIATIONS » ; phrase parasite « Voici le tableau 17 réécrit dans le style de ton exemple… » remplacée ; « ci-dessous », « suivant(e)s » de renvoi et « mon arrivée » retirés (règles 12 et 7) ; sommaire, table des matières et listes mis à jour |
| Vérification | texte Word comparé à l'original réparé : seules les corrections voulues diffèrent ; PDF : 166 pages, 0 erreur de champ ; numérotation conforme (couverture sans numéro, I à XIII, 1 à 139 de l'introduction à la conclusion, XIV à XXVI) ; rendu de pages contrôlé |
| Livrables | `docs/references/MemoireVF-Violette_final.docx` et `.pdf` ; `revise5.docx` et `MemoireVF-Violette.pdf` inchangés |
| Limites | instance Word cachée de l'audit interrompu (PID 11848) non fermée (arrêt refusé par le contrôle de sécurité) : à fermer par le Gestionnaire des tâches ; aucun commit ni push |

## JT-082 — Interface : sélecteur clair / sombre en haut à droite, mode clair professionnel, nouvel ordre de la barre latérale
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-17 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : design professionnel et premium selon l'IHM ; mode clair / sombre en haut à droite ; mode clair épuré, barre latérale comprise ; ordre : piste Quantitative, D7, D8, Flux Data, Historique, Profil ; ni logique métier ni appels API modifiés |
| Fichiers | `frontend/src/navigation.js` (ordre des rubriques) ; `frontend/src/preferences.js` (`useThemeEffectif`) ; `frontend/src/App.jsx` (`BasculeTheme`, contrôle segmenté Clair / Sombre, aria-pressed) ; `frontend/src/styles.css` (barre latérale claire en mode clair, couleurs validées #171D24 / #6CB0EE / #313B46 conservées en mode sombre, pastille dorée sur fond sombre dans les deux modes, en-tête compact ancré à droite) ; `frontend/src/test/App.test.jsx` (2 tests) |
| Vérification | Vitest : 42 réussis sur 42 ; `vite build` réussi ; captures d'écran mode clair, mode sombre, téléphone (API temporaire sur le port 9002, interface sur 5183, arrêtées ensuite) |
| Limites | le port 8002 reste réservé par Windows tant que la correction en administrateur (JT précédent, `netsh … dynamic tcp start=49152`) n'est pas faite ; aucun commit ni push |

## JT-083 — Interface : mode clair premium (luminosité atténuée, touches de couleur)
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-17 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : quelques touches de couleur pour atténuer la luminosité du mode clair, en gardant une bonne lisibilité ; rendu plus premium, professionnel, moderne et soigné |
| Fichier | `frontend/src/styles.css` uniquement (bloc « Mode clair premium », variables) : fond bleu-gris #EEF2F7, cartes blanc cassé #FBFCFE en léger dégradé, barre latérale teintée, halo bleu et or en haut de page, barre du haut translucide floutée, ombres en couches, élévation des cartes au survol, liseré bleu → or en tête des panneaux et de la présentation D2/D3/D4, en-têtes de tableau teintés, boutons actifs en dégradé, logo en dégradé avec liseré or ; mode sombre inchangé (valeurs neutres des nouvelles variables) |
| Lisibilité | contrastes calculés (WCAG) : texte 14,5:1 et 15,8:1, texte discret ≥ 5,6:1, accent 7,9:1, sélection 8,9:1, or foncé 4,9:1 |
| Vérification | Vitest 42/42 ; `vite build` réussi ; captures mode clair, mode sombre et téléphone (API temporaire port 9002, interface 5183) |
| Limites | logique métier et appels API non modifiés ; aucun commit ni push |

## JT-084 — Démonstration : discours réordonné (D2, D3, D4, D7, D8, flux Data) et document d'explication des interfaces
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-17 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : réorganiser les diapositives de démonstration dans l'ordre D2, D3, D4, D7, D8, flux de rejeu Data ; résumer et interpréter les résultats de chaque interface ; document Word |
| Sources | captures réelles du 17/11/2026 (interface en mode clair, API temporaire port 9002 reliée au simulateur de flux 8765, arrêtée ensuite) ; tableau 55 du mémoire (acheter et conserver : +393,3 %, Sharpe 0,702, drawdown 35,1 % ; stratégie : +33,0 %, 0,602, 6,4 %) |
| Livrables | `docs/references/Explication_Interfaces_Demonstration.docx` et `.pdf` (10 pages : pour chaque interface, ce qu'elle montre, capture, interprétation, texte à dire d'environ 45 s, à retenir ; tableau de synthèse ; points de vigilance) ; `docs/references/captures_demonstration/` (7 captures) |
| Points signalés | Sharpe de la référence supérieur à celui de la stratégie ; deux trades D8 sans valeur statistique ; compteurs du flux variables d'un lancement à l'autre ; piste IA non connectée |
| Limites | document construit par Word (aucune bibliothèque installée) ; aucun commit ni push |

## JT-085 — Barre latérale : mention « PostgreSQL » retirée sous « Historique »
| Champ | Contenu |
|---|---|
| Date et heure | 2026-11-17 (UTC+03:00) |
| Demande | M. V. RASOARINIRINA : annuler le mot « PostgreSQL » sous la rubrique Historique de la barre latérale |
| Action | `frontend/src/navigation.js` : code de la rubrique Historique vidé (même traitement que Profil) ; titre de la page inchangé (« Historique ») ; les messages d'état sur la base (ex. « Historique PostgreSQL injoignable ») sont conservés |
| Vérification | Vitest : 42 réussis sur 42 ; aucun commit ni push |
