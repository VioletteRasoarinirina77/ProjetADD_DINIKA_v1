# Analyse de sensibilité aux jours de roll — ES (DA3)

- Généré le : 2026-10-27 08:45 UTC
- Pack : version 1.2 ; changements de contrat : 58
- Série brute : prix ajusté ÷ `cumulative_adjustment_factor` (formule de la Piste Data, 2026-10-23)
- Mêmes règles, mêmes paramètres et même capital que le rapport de référence ; rien n'est modifié

| Série | Train/Test | Trades | Taux de réussite | Sharpe (√252) | Drawdown max | Trades à cheval sur un roll | Acheter et conserver : Sharpe | Acheter et conserver : drawdown |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| ajustée v1.2 | 60/20 | 96 | 41.7% | 0.397 | 8.4% | 31 | 0.710 | 35.1% |
| brute | 60/20 | 95 | 42.1% | 0.427 | 8.2% | 32 | 0.733 | 35.4% |
| ajustée v1.2 | 250/60 | 86 | 45.3% | 0.602 | 6.4% | 29 | 0.702 | 35.1% |
| brute | 250/60 | 82 | 46.3% | 0.638 | 7.3% | 26 | 0.731 | 35.4% |
| ajustée v1.2 | 500/120 | 81 | 42.0% | 0.385 | 7.6% | 29 | 0.665 | 35.1% |
| brute | 500/120 | 73 | 46.6% | 0.588 | 6.1% | 27 | 0.700 | 35.4% |

## Lecture

- Pack v1.2 : facteurs de roll corrigés par la Piste Data (règlements des deux contrats le même jour). La série brute contient l'écart réel entre deux contrats le jour du roll.
- Si les deux séries donnent des conclusions proches, celles-ci ne dépendent pas de l'ajustement.
- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
