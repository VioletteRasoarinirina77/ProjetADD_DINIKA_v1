# Analyse de sensibilité aux jours de roll — ES (DA3)

- Généré le : 2026-10-27 08:45 UTC
- Pack : version 1.0 ; changements de contrat : 58
- Série brute : prix ajusté ÷ `cumulative_adjustment_factor` (formule de la Piste Data, 2026-10-23)
- Mêmes règles, mêmes paramètres et même capital que le rapport de référence ; rien n'est modifié

| Série | Train/Test | Trades | Taux de réussite | Sharpe (√252) | Drawdown max | Trades à cheval sur un roll | Acheter et conserver : Sharpe | Acheter et conserver : drawdown |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| ajustée v1.0 | 60/20 | 103 | 42.7% | 0.446 | 8.4% | 31 | 0.773 | 37.8% |
| brute | 60/20 | 99 | 44.4% | 0.545 | 7.6% | 32 | 0.741 | 35.4% |
| ajustée v1.0 | 250/60 | 90 | 44.4% | 0.533 | 6.1% | 26 | 0.770 | 37.8% |
| brute | 250/60 | 84 | 46.4% | 0.662 | 6.8% | 28 | 0.737 | 35.4% |
| ajustée v1.0 | 500/120 | 84 | 44.0% | 0.541 | 7.0% | 26 | 0.717 | 37.8% |
| brute | 500/120 | 75 | 46.7% | 0.666 | 6.0% | 28 | 0.683 | 35.4% |

## Lecture

- La série ajustée v1.0 double à peu près le rendement des jours de roll (défaut signalé par la Piste Data). La série brute n'a pas ce défaut, mais contient l'écart réel entre deux contrats ce jour-là.
- Si les deux séries donnent des conclusions proches, celles-ci ne reposent pas sur le défaut.
- Les chiffres de référence restent ceux du pack gelé v1.0, en attendant le pack corrigé.
- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
