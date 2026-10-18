# Rapport de backtest walk-forward — ES (D3)

- Généré le : 2026-10-17 18:36 UTC
- Dataset : version **1.0**, intégrité vérifiée : True
- SHA-256 : `23af73a8a6160b45ead19c53503bf5ef56b1a010a63535297eecbc4b1dbb83ac`
- Bougies : 4453 (2012-02-29 → 2026-09-13), quotidiennes, dimanches conservés
- Capital virtuel (D-012) : **2,000,000 $**, contrat ES standard, 1 % de risque par trade, taille dimensionnée automatiquement en nombre entier de contrats (D4)
- Stratégie : achat au croisement haussier Close / SMA-20, entrée à l'Open de t+1, stop et take-profit par ATR, position longue unique, coût = `spread_points` de la config
- Protocole : fenêtres glissantes [train][test] ; multiplicateur ATR calibré sur train uniquement ; résultat issu des seules fenêtres test, simulées d'un seul tenant (D-023)

| Train | Test | Trades | Taux de réussite | Sharpe (annualisé √252) | Drawdown max (equity) |
|---:|---:|---:|---:|---:|---:|
| 60 | 20 | 103 | 42.7% | 0.441 | 8.5% |
| 250 | 60 | 90 | 44.4% | 0.533 | 6.0% |
| 500 | 120 | 85 | 44.7% | 0.536 | 6.9% |

## Lecture honnête

- Sharpe : rendements **journaliers** de la courbe d'equity, annualisé par **√252** (D-009, tranché par l'encadreur).
- Drawdown max : chute maximale de la courbe d'**equity en dollars** (capital réel, taille en contrats entiers, coûts de transaction), en proportion du sommet précédent (D-009).
- Fenêtres TEST simulées d'un seul tenant : une position ouverte continue sur la fenêtre suivante avec ses stop et take-profit d'entrée ; seule une position encore ouverte en fin de données n'est pas comptée (D-023 et D-007, à valider).
- Signal d'entrée : calculé UNE fois sur la série continue puis transporté dans chaque fenêtre (D-016) ; aucun croisement fictif n'est créé à la première bougie d'une fenêtre train ou test.
- Sortie au stop : au prix du stop, ou à l'Open de la bougie si elle ouvre déjà sous le stop (gap, D-017) ; take-profit toujours au prix du take-profit (aucun gain de gap comptabilisé).
- Prix : série continue du PACK, ajustée par ratio (`cumulative_adjustment_factor`). Les écarts de prix, donc les P&L en dollars (points x 50), des années anciennes sont exprimés en points ajustés, sans reconversion en points bruts (D-018).
- Précision statistique : sur 14.5 ans, l'erreur-type approximative du Sharpe annuel est d'environ 0.26. Un Sharpe inférieur à ce niveau est indiscernable de zéro.
- Taux de réussite : calculé sur le PnL en points (indépendant du capital et de la taille).
- Ces chiffres valident le protocole et l'outillage. La stratégie de référence est volontairement simple ; aucun de ces résultats n'est une promesse de gain (outil d'aide à la décision).
