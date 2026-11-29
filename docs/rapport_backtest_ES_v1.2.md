# Rapport de backtest walk-forward — ES (D3)

- Généré le : 2026-10-27 08:45 UTC
- Dataset : version **1.2**, intégrité vérifiée : True
- SHA-256 : `70e3e5eeba7535ebfdee97d293a2c8f2716cafc8467a2e16f017114aeab07195`
- Bougies : 4512 (2012-02-29 → 2026-09-13), quotidiennes, dimanches conservés
- Capital virtuel (D-012) : **2,000,000 $**, contrat ES standard, 1 % de risque par trade, taille dimensionnée automatiquement en nombre entier de contrats (D4)
- Stratégie : achat au croisement haussier Close / SMA-20, entrée à l'Open de t+1, stop et take-profit par ATR, position longue unique, coût = `spread_points` de la config
- Protocole : fenêtres glissantes [train][test] ; multiplicateur ATR calibré sur train uniquement ; résultat issu des seules fenêtres test, simulées d'un seul tenant (D-023)

| Train | Test | Trades | Taux de réussite | Sharpe (annualisé √252) | Drawdown max (equity) |
|---:|---:|---:|---:|---:|---:|
| 60 | 20 | 96 | 41.7% | 0.397 | 8.4% |
| 250 | 60 | 86 | 45.3% | 0.602 | 6.4% |
| 500 | 120 | 81 | 42.0% | 0.385 | 7.6% |

## Référence « acheter et conserver » (T5)

Achat au Close de la première bougie de la zone TEST du protocole, conservation jusqu'au Close de la dernière, sans levier ; mêmes définitions de Sharpe et de drawdown que la stratégie (D-009). Règle décidée par la Piste Quant le 2026-10-23 (à présenter à l'encadreur).

| Train | Test | Zone TEST | Rendement total | Sharpe (annualisé √252) | Drawdown max |
|---:|---:|---|---:|---:|---:|
| 60 | 20 | 2012-05-09 → 2026-08-30 | 435.5% | 0.710 | 35.1% |
| 250 | 60 | 2012-12-17 → 2026-09-10 | 393.3% | 0.702 | 35.1% |
| 500 | 120 | 2013-10-13 → 2026-07-14 | 312.9% | 0.665 | 35.1% |

Lecture : la référence est entièrement investie en permanence, alors que la stratégie n'est en position qu'une partie du temps, avec 1 % de risque par trade. Le Sharpe compare le rendement par unité de risque ; le drawdown mesure la pire baisse subie. Une stratégie qui fait moins bien que la référence en Sharpe n'apporte pas de valeur ajoutée de rendement ajusté du risque sur cette période.

## Lecture honnête

- Sharpe : rendements **journaliers** de la courbe d'equity, annualisé par **√252** (D-009, tranché par l'encadreur).
- Drawdown max : chute maximale de la courbe d'**equity en dollars** (capital réel, taille en contrats entiers, coûts de transaction), en proportion du sommet précédent (D-009).
- Fenêtres TEST simulées d'un seul tenant : une position ouverte continue sur la fenêtre suivante avec ses stop et take-profit d'entrée ; seule une position encore ouverte en fin de données n'est pas comptée (D-023 et D-007, décisions raisonnées de la Piste Quant, à présenter à l'encadreur).
- Règles de risque (ES, lues dans la configuration) : commission de 5 $ par contrat aller-retour (D-031) ; exposition notionnelle d'un trade plafonnée à 100 % du capital ; aucune nouvelle entrée après 10 % de perte depuis le plus haut du capital réalisé (D-028).
- Signal d'entrée : calculé UNE fois sur la série continue puis transporté dans chaque fenêtre (D-016) ; aucun croisement fictif n'est créé à la première bougie d'une fenêtre train ou test.
- Sortie au stop : au prix du stop, ou à l'Open de la bougie si elle ouvre déjà sous le stop (gap, D-017) ; take-profit toujours au prix du take-profit (aucun gain de gap comptabilisé).
- Prix : série continue du PACK, ajustée par ratio (`cumulative_adjustment_factor`). Les écarts de prix, donc les P&L en dollars (points x 50), des années anciennes sont exprimés en points ajustés, sans reconversion en points bruts (D-018).
- Précision statistique : sur 14.5 ans, l'erreur-type approximative du Sharpe annuel est d'environ 0.26. Un Sharpe inférieur à ce niveau est indiscernable de zéro.
- Taux de réussite : calculé sur le PnL en points (indépendant du capital et de la taille).
- Ces chiffres valident le protocole et l'outillage. La stratégie de référence est volontairement simple ; aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
