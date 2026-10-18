# Contrat « Signal quantitatif » v1.1.0 — Piste Quant → Piste IA (D6) et tableau de bord (D7)

**Statut : proposition de la Piste Quant, à relire avec la Piste IA (Oly Arimanana) avant gel.**
Producteur : Piste Quant (Marie Violette RASOARINIRINA), livrables D2/D3/D4. Consommateur : D6 (fusion et
explicabilité), D7. Référence : offre technique V2.0 §2.4, dépendances D2 → D6, D3 → D6, D4 → D6 (sens P2 → P3).
Définition exécutable : `contracts/schemas.py::SignalQuantitatif` (Pydantic v2). Décision : `docs/decisions.md` D-030.

## 1. Accès

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/signal/{instrument_id}` | dernier signal (ES : pack réel gelé v1.0) |
| POST | `/bougie/{instrument_id}` | ajoute une bougie (strictement postérieure) et renvoie le signal mis à jour |

## 2. Compatibilité

v1.1.0 **ajoute** des champs, tous facultatifs ; aucun champ de v1.0 n'est retiré ni renommé. Un consommateur
v1.0 continue de fonctionner (test `test_un_signal_v1_0_reste_valide`). Le champ `version_contrat` permet de
détecter la version reçue.

## 3. Champs ajoutés en v1.1.0

| Champ | Type | Livrable | Signification | Absent (`null`) quand |
|---|---|---|---|---|
| `version_contrat` | texte | — | version du contrat, ici `"1.1.0"` | jamais |
| `signal_entree` | booléen | D3 | `true` = croisement haussier Close / SMA-20 sur CETTE bougie : achat envisagé à l'Open de la bougie suivante. Même règle que le backtest (test sur les 4 453 bougies du pack) | SMA-20 pas encore calculable (moins de 20 bougies) |
| `taux_reussite_historique` | nombre dans [0, 1] | D3 | part des trades gagnants (PnL en points > 0) du walk-forward de référence ; protocole dans `validation.protocole` | historique trop court pour une fenêtre (< 250 + 60 bougies) |
| `niveau_risque` | `"faible"` / `"modere"` / `"eleve"` | D4 | volatilité du jour comparée à celle de l'année écoulée (voir §4) | ATR indisponible ou moins de 250 séances publiées |
| `evaluation_risque` | objet | D4 | justification chiffrée du niveau (voir §4) | idem `niveau_risque` |
| `validation.protocole` | objet | D3 | méthode, `taille_train`, `taille_test`, `nb_fenetres`, `debut_test`, `fin_test` | pas de validation |

Le champ `validation` (v1.0) est désormais rempli : `sharpe`, `drawdown_max`, `taux_reussite`, `nb_trades`.

## 4. Calcul du niveau de risque (D4)

1. `atr_pourcentage` = ATR-14 / Close × 100 de la bougie évaluée.
2. `percentile_volatilite` = part des 250 dernières séances (séance du jour comprise) dont l'ATR / Close est
   inférieur ou égal à celui du jour. Seul le passé est utilisé.
3. Catégorie : percentile < 0,33 → `faible` ; 0,33 à 0,66 → `modere` ; > 0,66 → `eleve`.

Paramètres : `config/instruments.py`, `ParametresSignalQuantitatif` (fenêtre 250, seuils 0,33 / 0,66) —
**valeurs de travail à valider par l'encadreur**. Le niveau décrit la volatilité du marché ; il ne remplace pas
la taille recommandée (`risque.taille_position_recommandee`, 1 % du capital par trade).

## 5. Exemple réel (ES, pack v1.0, bougie du 2026-09-13)

Obtenu par `GET /signal/ES` le 2026-10-18 (valeurs brutes, non arrondies par la Piste Quant) :

```json
{
  "version_contrat": "1.1.0",
  "instrument_id": "ES", "source": "databento", "timeframe": "1D",
  "timestamp": "2026-09-13T00:00:00Z",
  "indicateurs": {"sma_20": 7687.5125, "ema_20": 7678.649387899333, "rsi_14": 43.44809095792334,
                  "macd": -10.68175109015283, "macd_signal": 2.6458700044560657, "atr_14": 61.65291412428574},
  "risque": {"taille_position_recommandee": 2, "stop_loss": 7461.37, "take_profit": 7923.76,
             "capital_virtuel": 2000000.0, "risque_max_dollars": 20000.0, "risque_par_contrat": 7706.61,
             "exposition_notionnelle": 761550.0, "pourcentage_risque_engage": 0.007707,
             "exposition_max_dollars": null, "exposition_limitee": false},
  "validation": {"sharpe": 0.533, "drawdown_max": 0.0604, "taux_reussite": 0.444, "nb_trades": 90,
                 "protocole": {"methode": "walk-forward glissant, calibration sur TRAIN, zone TEST continue (D-023)",
                               "taille_train": 250, "taille_test": 60, "nb_fenetres": 70,
                               "debut_test": "2012-12-20T00:00:00Z", "fin_test": "2026-09-09T00:00:00Z"}},
  "signal_entree": false,
  "taux_reussite_historique": 0.444,
  "niveau_risque": "faible",
  "evaluation_risque": {"niveau": "faible", "atr_pourcentage": 0.8096, "percentile_volatilite": 0.116,
                        "fenetre_seances": 250}
}
```

## 6. Règles d'usage pour D6 (explicabilité)

- Citer le taux de réussite **avec son protocole** (`validation.protocole`) : c'est un résultat historique
  hors-échantillon, pas une probabilité de gain futur.
- `signal_entree = false` signifie « pas de nouveau croisement sur cette bougie », pas « vendre ».
- Le taux est calculé une fois à la chauffe du service et réutilisé à chaque nouvelle bougie (`POST /bougie`) ;
  il change au redémarrage si l'historique a changé.
- Les valeurs `null` signifient « non calculable » : ne jamais les remplacer par 0.

## 7. Points à valider avec la Piste IA

1. Noms et valeurs des champs (`"modere"` et `"eleve"` sans accent, pour l'interopérabilité).
2. Besoin éventuel d'une direction « vente » : la stratégie actuelle est longue seulement.
3. Fréquence de recalcul du taux de réussite (aujourd'hui : à la chauffe du service).
