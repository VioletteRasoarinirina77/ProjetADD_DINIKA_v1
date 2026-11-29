# Évaluation du filtre d'apprentissage automatique — ES (D-043)

- Généré le : 2026-10-27 08:45 UTC
- Pack : version 1.2, 4512 bougies, SHA-256 `70e3e5eeba7535ebfdee97d293a2c8f2716cafc8467a2e16f017114aeab07195`
- Caractéristiques (bougie du signal) : rsi_14, atr_pourcentage, ecart_sma_20, histogramme_macd, rendement_5j
- Étiquette : take-profit atteint avant le stop par le trade ouvert à l'Open d'après
- Apprentissage élargi avant chaque fenêtre TEST, sur les seuls signaux d'issue connue ; au moins 30 exemples, sinon règle seule ; seuil 0.5
- Protocole : walk-forward 250/60, 2 000 000 $, mêmes coûts et règles de risque que D3

| Variante | Signaux prédits | AUC | Gagnants parmi les signaux gardés | Gagnants parmi tous | Trades | Taux de réussite | Sharpe | Drawdown max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| regle_seule | — | — | — | — | 86 | 45.3% | 0.602 | 6.4% |
| regression_logistique | 221 | 0.458 | 37.0% | 44.7% | 40 | 45.0% | 0.364 | 5.3% |
| gradient_boosting | 221 | 0.470 | 44.0% | 44.7% | 55 | 50.9% | 0.670 | 4.3% |

## Lecture

- L'AUC mesure la capacité du modèle à classer les gagnants avant les perdants : 0,5 = hasard.
- Un filtre utile garde une part de gagnants supérieure à celle de l'ensemble des signaux.
- Un écart de Sharpe sans AUC supérieure à 0,5 ne traduit pas une capacité de prédiction : il vient du chemin différent des trades (moins de trades, capital différent).
- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
