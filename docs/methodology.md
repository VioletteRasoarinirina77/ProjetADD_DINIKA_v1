# Méthodologie — Piste Quantitatif DINIKA

## Données
Pack officiel `DINIKA_ES_QUANT_PACK_v1_0` (ES, Daily, 4453 lignes, gelé). Le SHA-256 est
vérifié avant tout chargement (`integration/pack_repository.py`) ; un écart interrompt le
pipeline (`ErreurIntegritePack`). `open_interest` / `settlement_price` manquants restent
`None` (jamais imputés). Les prix de la série continue sont ajustés par ratio
(`cumulative_adjustment_factor`, de 0,872 à 1,014) : les anciens prix ne sont pas des cotations
réelles (D-018).

## D2 — Indicateurs
SMA, EMA, RSI, MACD, ATR calculés indépendamment (batch `technical.py`, incrémental
`incremental.py`). Périodes centralisées dans `config/instruments.py`. La mise à jour
incrémentale est chronométrée sur le pack réel (`tests/indicators/test_latence_d2.py`).

## D3 — Walk-forward
Signal d'entrée : `Close(t) > SMA20(t)` et `Close(t-1) <= SMA20(t-1)`, calculé **une seule fois
sur la série continue** puis transporté dans chaque fenêtre (D-016).
Fenêtres [train][test] chronologiques : 250/60 pour le protocole de référence
(`ParametresSignalQuantitatif`) et pour le panneau D7 sur le pack réel (D-034), 60/20 par défaut ailleurs (`TAILLE_TRAIN_DEFAUT`, `TAILLE_TEST_DEFAUT`,
`config/instruments.py`). Le multiplicateur ATR est calibré sur train
(meilleur Sharpe parmi `CANDIDATS_MULTIPLICATEUR_ATR`) puis appliqué tel quel sur test ;
le résultat ne provient que des fenêtres test. Déterminisme par construction (règles
pures, aucun tirage aléatoire).

Simulation : entrée à l'Open de t+1 ; stop-loss et take-profit calculés une seule fois à
l'entrée (D4). La bougie d'entrée est testée comme les suivantes (D-020). Si SL et TP sont
touchés sur la même bougie, le SL est prioritaire. Si la bougie ouvre sous le stop (gap),
la sortie se fait à l'Open (D-017) ; le take-profit sort toujours à son prix. Coût =
`spread_points` de la configuration, appliqué une fois à la sortie, plus la commission par contrat (5 $ pour ES,
D-031 / D-034). Les fenêtres TEST, contiguës, sont simulées d'un seul tenant (D-023) : une position ouverte continue sur la fenêtre
suivante avec ses stop et take-profit d'entrée ; le multiplicateur recalibré ne vaut que pour les
nouvelles entrées. Seule une position encore ouverte à la fin de la zone TEST n'est pas comptée (D-007).

Métriques (`backtest/metrics.py`) : taux de réussite sur le PnL **en points** ; Sharpe =
moyenne / écart-type (ddof = 1) des rendements **journaliers** de l'equity **en dollars**,
annualisé par `racine(252)` ; drawdown = chute maximale de l'equity en dollars, en proportion
du sommet précédent (D-009).
Rapport reproductible : `python -m scripts.generer_rapport_backtest` (version + SHA-256 du dataset inclus), avec la
référence « acheter et conserver » sur la même zone TEST (T5, D-034).

## D4 — Risque
Taille entière (`math.floor`) selon 1 % du capital courant ; stop = entrée − k × ATR ;
take-profit = entrée + ratio × distance du stop ; paramètres dans `config/instruments.py`.
Le risque de 1 % est **nominal** : un gap à l'ouverture peut produire une perte plus forte
(D-021). Plafond d'exposition par trade (`risk/exposure.py`) : 100 % du capital pour ES, soit aucun levier sur un
seul trade (D-034). Plafond d'exposition par portefeuille : `paper_trading/portfolio.py`, 3,0 × capital.
Perte maximale globale (D-028) : coupe-circuit dans `risk/perte_globale.py` (aucune nouvelle entrée si la perte
depuis le plus haut du capital réalisé atteint la limite), 10 % pour ES (D-034). Ces règles sont des paramètres
par instrument : désactivées par défaut, activées pour ES seulement. Décisions raisonnées, à présenter à l'encadreur. Les stops ne sont pas arrondis au tick de 0,25 : la série du pack est ajustée
(D-021).

## D8 — Paper-trading hors-échantillon
Historique scindé en zone de validation (D3) et zone hors-échantillon (la plus récente).
Paramètre calibré sur la validation uniquement (D-004). Simulation en mémoire : aucun
ordre réel. Zone hors-échantillon par défaut : 250 bougies (`TAILLE_HORS_ECHANTILLON_DEFAUT`, ≈ 1 an, D-034). Le
portefeuille applique les mêmes coûts et le même coupe-circuit que D3.