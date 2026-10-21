# Suivi des améliorations D2 / D3 / D4

Plan validé par M. V. RASOARINIRINA le 2026-10-21 (journal : JT-026 et suivants). Règles : aucun paramètre de
référence, aucune décision de l'encadreur et aucun élément d'une autre piste modifiés sans accord ; aucune dépendance
supprimée ; aucun commit ni push sans confirmation explicite.

États : À faire · En cours · Terminé · Bloqué.

## Tâches autorisées

| ID | Tâche | Priorité | État | Fichiers | Vérifications | Dépendances / validations |
|---|---|---|---|---|---|---|
| T0 | Sécuriser le travail : commit, puis push de la branche | P1 | Bloqué | 19 fichiers modifiés + `docs/suivi_ameliorations.md` depuis `324c868` (détail présenté le 2026-10-21) | aucun module de calcul D2/D4, fixture ni fichier de dépendances modifié ; configuration et simulateur : ajouts seulement | confirmation explicite de M. V. RASOARINIRINA (commit, puis push séparément) |
| T1 | Fenêtre walk-forward 60/20 par défaut déplacée dans la configuration, valeurs inchangées | P1 | Terminé | `config/instruments.py` (`TAILLE_TRAIN_DEFAUT`, `TAILLE_TEST_DEFAUT`), `backtest/walk_forward.py`, `main.py`, `dashboard/panel_quant.py` | aucun 60/20 restant hors configuration et tests ; valeurs par défaut lues : 60 / 20 ; rapport D3 régénéré identique hors date ; ruff OK ; 491 tests réussis | aucune |
| T2 | Journaliser les rejets d'intégrité du pack avant l'erreur | P1 | Terminé | `integration/pack_repository.py` (`_journaliser_rejet`, 3 motifs), `tests/integration/test_pack_repository.py` (+4) | événement `rejet_integrite_pack` avant chaque erreur (CSV modifié, empreinte officielle, CSV absent), identifiant d'exécution présent, aucun chemin local ; pack intact : aucun rejet ; fixtures non modifiées ; ruff OK ; 495 tests réussis | aucune |
| T3 | Une ligne de journal par trade simulé du backtest (entrée, sortie, motif) — option (b) | P2 | Terminé | `backtest/simulator.py` (champ `motif_sortie`, lu par aucun calcul), `backtest/walk_forward.py` (`walk_forward_backtest_detaille`), `main.py` (`_journaliser_trades_backtest`, routes GET et POST `/backtest`) ; tests : `test_bougie_entree.py` (+6 cas), `test_simulateur_perf.py` (copie de référence complétée), `audit/test_audit.py` (+3) | POST /backtest 250/60 sur ES : 90 trades = 90 lignes (40 take_profit, 49 stop, 1 stop_gap) + 1 position ouverte (entrée 2026-08-03, 2 contrats, cf. D-023) ; 40/90 = 44,4 % = taux de référence ; rapport D3 identique ; régression du décorateur de route détectée par les tests puis corrigée ; ruff OK ; 504 tests réussis | `paper_trading/` (D8 commun) non modifié ; route `/signal` et panneau non journalisés trade par trade (calculs internes) |
| T4 | Documenter les changements validés (dont le déterminisme sans graine) | P2 | Terminé | `README.md` (§2, §3 : journal d'audit), `docs/D3_processus.md` (étape 8, §5), `docs/methodology.md` (fenêtres) | déterminisme déjà documenté (`D3_processus.md` §5), non dupliqué ; chaque ajout correspond à un changement testé ; ruff OK ; 504 tests réussis en 2 min 01 s (une exécution précédente de 30 min venait d'un ralentissement ponctuel de la machine : les tests les plus lents durent 4,6 s) | aucune |
| T5 | Référence « achat et conservation » dans le rapport D3 | P3 | Bloqué | `scripts/generer_rapport_backtest.py`, rapport, test | — | en attente jusqu'à ce que la règle de comparaison soit définie et validée (décision de M. V. RASOARINIRINA du 2026-10-21) |

## Bilan au 2026-10-21

- T1 à T4 : **terminés et validés** par M. V. RASOARINIRINA le 2026-10-21.
- Dernière vérification complète : `ruff check .` sans erreur ; **504 tests réussis** en 2 min 01 s, couverture 99,65 % ;
  rapport D3 régénéré identique hors date.
- Restant : T0 (commit puis push, confirmation explicite requise) ; T5 (règle de comparaison à définir et valider).

## Hors périmètre (décision ou autre piste requise)

| Élément | Bloqué par |
|---|---|
| D-023, D-003, D-020, D-007, grille de calibration, prix ajustés | encadreur |
| Valeurs D-028 (perte globale), D-031 (commission), plafonds d'exposition | encadreur |
| Protocole du panneau D7 (60/20 ou 250/60) : change les chiffres affichés | M. V. RASOARINIRINA / encadreur |
| D-033 et retrait de `backtesting==0.6.6` | encadreur |
| Contrat « Signal quantitatif » v1.1 | Piste IA |
| `dinika_contracts`, dépôt branché sur l'API Data, tests de contrat inter-pistes, stockage du journal D8 | travail commun (Data, IA) |
| Montée de version de pandas-ta (bêta 0.4.71b0) | autorisation (dépendance) |
