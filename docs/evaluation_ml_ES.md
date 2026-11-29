# Évaluation du filtre d'apprentissage automatique — ES (D-043)

- Généré le : 2026-10-27 08:45 UTC
- Pack : version 1.0, 4453 bougies, SHA-256 `23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac`
- Caractéristiques (bougie du signal) : rsi_14, atr_pourcentage, ecart_sma_20, histogramme_macd, rendement_5j
- Étiquette : take-profit atteint avant le stop par le trade ouvert à l'Open d'après
- Apprentissage élargi avant chaque fenêtre TEST, sur les seuls signaux d'issue connue ; au moins 30 exemples, sinon règle seule ; seuil 0.5
- Protocole : walk-forward 250/60, 2 000 000 $, mêmes coûts et règles de risque que D3

| Variante | Signaux prédits | AUC | Gagnants parmi les signaux gardés | Gagnants parmi tous | Trades | Taux de réussite | Sharpe | Drawdown max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| regle_seule | — | — | — | — | 90 | 44.4% | 0.533 | 6.1% |
| regression_logistique | 215 | 0.474 | 38.2% | 43.8% | 45 | 35.6% | 0.070 | 6.1% |
| gradient_boosting | 215 | 0.405 | 32.9% | 43.8% | 49 | 44.9% | 0.453 | 5.0% |

## Lecture

- L'AUC mesure la capacité du modèle à classer les gagnants avant les perdants : 0,5 = hasard.
- Un filtre utile garde une part de gagnants supérieure à celle de l'ensemble des signaux.
- Un écart de Sharpe sans AUC supérieure à 0,5 ne traduit pas une capacité de prédiction : il vient du chemin différent des trades (moins de trades, capital différent).
- Aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
