# Suivi des améliorations D2 / D3 / D4

Plan validé par M. V. RASOARINIRINA le 2026-10-21 (journal : JT-026 et suivants). Règles : aucun paramètre de
référence, aucune décision de l'encadreur et aucun élément d'une autre piste modifiés sans accord ; aucune dépendance
supprimée ; aucun commit ni push sans confirmation explicite.

États : À faire · En cours · Terminé · Bloqué.

## Tâches autorisées

| ID | Tâche | Priorité | État | Fichiers | Vérifications | Dépendances / validations |
|---|---|---|---|---|---|---|
| T0 | Sécuriser le travail : commit, puis push de la branche | P1 | En cours (commit fait, push bloqué) | 20 fichiers (19 modifiés + `docs/suivi_ameliorations.md`) | commit `9be601f` sur `quant/recette-j3` le 2026-10-21 ; avant le commit : ruff OK, 504 tests réussis, aucune donnée sensible ni chemin local dans le diff, `docs/references/` exclu | push : confirmation séparée de M. V. RASOARINIRINA ; vérification préalable faite (JT-030) : dépôt GitHub public, adresse e-mail déjà présente dans les 3 commits de `origin/main`, 6 liens claude.ai tous privés ; masquage de l'adresse dans les 3 commits non publiés = réécriture de l'historique local, non faite sans autorisation |
| T1 | Fenêtre walk-forward 60/20 par défaut déplacée dans la configuration, valeurs inchangées | P1 | Terminé | `config/instruments.py` (`TAILLE_TRAIN_DEFAUT`, `TAILLE_TEST_DEFAUT`), `backtest/walk_forward.py`, `main.py`, `dashboard/panel_quant.py` | aucun 60/20 restant hors configuration et tests ; valeurs par défaut lues : 60 / 20 ; rapport D3 régénéré identique hors date ; ruff OK ; 491 tests réussis | aucune |
| T2 | Journaliser les rejets d'intégrité du pack avant l'erreur | P1 | Terminé | `integration/pack_repository.py` (`_journaliser_rejet`, 3 motifs), `tests/integration/test_pack_repository.py` (+4) | événement `rejet_integrite_pack` avant chaque erreur (CSV modifié, empreinte officielle, CSV absent), identifiant d'exécution présent, aucun chemin local ; pack intact : aucun rejet ; fixtures non modifiées ; ruff OK ; 495 tests réussis | aucune |
| T3 | Une ligne de journal par trade simulé du backtest (entrée, sortie, motif) — option (b) | P2 | Terminé | `backtest/simulator.py` (champ `motif_sortie`, lu par aucun calcul), `backtest/walk_forward.py` (`walk_forward_backtest_detaille`), `main.py` (`_journaliser_trades_backtest`, routes GET et POST `/backtest`) ; tests : `test_bougie_entree.py` (+6 cas), `test_simulateur_perf.py` (copie de référence complétée), `audit/test_audit.py` (+3) | POST /backtest 250/60 sur ES : 90 trades = 90 lignes (40 take_profit, 49 stop, 1 stop_gap) + 1 position ouverte (entrée 2026-08-03, 2 contrats, cf. D-023) ; 40/90 = 44,4 % = taux de référence ; rapport D3 identique ; régression du décorateur de route détectée par les tests puis corrigée ; ruff OK ; 504 tests réussis | `paper_trading/` (D8 commun) non modifié ; route `/signal` et panneau non journalisés trade par trade (calculs internes) |
| T4 | Documenter les changements validés (dont le déterminisme sans graine) | P2 | Terminé | `README.md` (§2, §3 : journal d'audit), `docs/D3_processus.md` (étape 8, §5), `docs/methodology.md` (fenêtres) | déterminisme déjà documenté (`D3_processus.md` §5), non dupliqué ; chaque ajout correspond à un changement testé ; ruff OK ; 504 tests réussis en 2 min 01 s (une exécution précédente de 30 min venait d'un ralentissement ponctuel de la machine : les tests les plus lents durent 4,6 s) | aucune |
| T5 | Référence « achat et conservation » dans le rapport D3 | P3 | Terminé (règle décidée par raisonnement, à présenter à l'encadreur) | `backtest/metrics.py` (`metriques_acheter_et_conserver`), `scripts/generer_rapport_backtest.py`, rapport ; tests : `test_metrics.py` (+3), `test_generer_rapport_backtest.py` (+2) | règle : même zone TEST, achat au premier Close, sans levier, mêmes Sharpe √252 et drawdown (D-009) ; 250/60 : +498,9 %, Sharpe 0,770, drawdown 37,8 % (stratégie : 0,529 et 6,1 %) ; indépendante de l'échelle des prix (D-018, testé) | règle fixée le 2026-10-23 (D-034, JT-032) |
| T6 | Trancher par raisonnement les décisions en attente de l'encadreur (D-034) | P1 | Terminé (à présenter à l'encadreur) | `config/instruments.py`, `dashboard/synthese.py`, `dashboard/panel_quant.py`, `paper_trading/simulator.py`, `paper_trading/portfolio.py`, `requirements-core.txt`, tests et documentation (JT-032) | ES : commission 5 $, exposition ≤ 100 % du capital, coupe-circuit 10 % ; panneau D7 en 250/60 sur le pack ; D8 sur 250 bougies ; `backtesting==0.6.6` retiré ; 250/60 : 90 trades, 44,4 %, Sharpe 0,529, drawdown 6,06 % ; D3 = portefeuille D8 (79 trades identiques) ; aucun trade au-dessus du plafond (max 90,2 % du capital courant) ; ruff OK ; suite complète : 512 réussis, 1 échec de temps (3,32 s > 3 s) sous saturation mémoire, puis réussi seul ; couverture 99,54 % | plan et retrait de dépendance autorisés par M. V. RASOARINIRINA le 2026-10-23 ; chaque choix reste modifiable par l'encadreur |

## Bilan au 2026-10-21

- T1 à T4 : **terminés et validés** par M. V. RASOARINIRINA le 2026-10-21.
- Dernière vérification complète : `ruff check .` sans erreur ; **504 tests réussis** en 2 min 01 s, couverture 99,65 % ;
  rapport D3 régénéré identique hors date.
- Commit `9be601f` créé le 2026-10-21 (20 fichiers). Branche toujours sans dépôt distant.
- Restant : push de T0 (confirmation séparée) ; T5 (règle de comparaison à définir et valider).

## Bilan au 2026-10-23

- T5 et T6 : **terminés**, décisions prises par raisonnement (D-034), **à présenter à l'encadreur** (aucune n'est
  présentée comme validée par lui).
- Non commités : tout le travail du 2026-10-21 après `9be601f` et celui du 2026-10-23 (JT-029 à JT-032).

## Hors périmètre (décision ou autre piste requise)

| Élément | Bloqué par |
|---|---|
| Présentation des décisions D-034 (D-003, D-007, D-020, D-022, D-023, D-025, D-027, D-028, D-030, D-031, D-033, protocole D7, zone D8, règle T5) | encadreur (peut modifier chaque choix) |
| Source précise de la commission de 5 $ (D-031) à citer dans le mémoire | M. V. RASOARINIRINA |
| Contrat « Signal quantitatif » v1.1 | Piste IA |
| `dinika_contracts`, dépôt branché sur l'API Data, tests de contrat inter-pistes, stockage du journal D8 | travail commun (Data, IA) |
| Montée de version de pandas-ta (bêta 0.4.71b0) | autorisation (dépendance) |
