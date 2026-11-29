# Contrat « Signal quantitatif » v1.2.0 — Piste Quant → Piste IA (D6) et tableau de bord (D7)

**Statut : v1.1.0 acceptée par la Piste IA (réponse du 2026-10-27, IA1 à IA6, IA13) ; v1.2.0 ajoute les deux champs demandés (IA1, IA4). Gel proposé le 28/10/2026.**
Producteur : Piste Quant (Marie Violette RASOARINIRINA), livrables D2/D3/D4. Consommateur : D6 (fusion et
explicabilité), D7. Référence : offre technique V2.0 §2.4, dépendances D2 → D6, D3 → D6, D4 → D6 (sens P2 → P3).
Définition exécutable : `contracts/schemas.py::SignalQuantitatif` (Pydantic v2). Décisions : `docs/decisions.md` D-030 (v1.1.0) et D-041 (v1.2.0).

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

*Valeurs obtenues le 2026-10-18, avant D-034. Depuis le 2026-10-23, la commission de 5 $ et le plafond d'exposition
d'ES donnent en 250/60 : `sharpe` 0.529, `drawdown_max` 0.0606 ; `taux_reussite` (0.444) et `nb_trades` (90) sont
inchangés. Depuis D-045 (stop arrondi au tick de 0,25) : `sharpe` 0.533, et `stop_loss` / `take_profit` tombent sur
un multiple de 0,25 dès que le Close l'est. Le format du message ne change pas.*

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

## 7. Points validés par la Piste IA (réponse du 2026-10-27)

1. Valeurs `"faible"`, `"modere"`, `"eleve"` sans accent : accord (IA2).
2. Aucune direction « vente » : stratégie longue seulement, dans D6 comme dans D8 (IA3).
3. Taux calculé à la chauffe puis réutilisé : accord, à condition d'en publier la date (IA4, champ v1.2.0).

## 8. Champs ajoutés en v1.2.0 (D-041, demandes IA1 et IA4)

| Champ | Type | Signification | Absent (`null`) quand |
|---|---|---|---|
| `protocole_backtest` | texte | résumé du protocole d'où vient `taux_reussite_historique`, par exemple `walk-forward glissant 250/60, 71 fenêtres, TEST du 2012-12-17 au 2026-09-10` ; **dérivé** de `validation.protocole` par le schéma, donc toujours cohérent avec lui | pas de validation |
| `date_calcul_taux_reussite` | date-heure UTC | moment du calcul du taux (chauffe du service) ; inchangée tant que le taux est réutilisé par `POST /bougie` | pas de taux |

Compatibilité : champs facultatifs, ajout = version mineure (règle SemVer, aussi retenue par la Piste IA pour le
Signal fusionné). Un message v1.0 ou v1.1 reste valide ; s'il porte `validation.protocole`, `protocole_backtest` en est dérivé.

**Convention à connaître (cas de chauffe).** Quand `indicateurs.atr_14` vaut `null`, `risque.taille_position_recommandee`
vaut 0 et `stop_loss` = `take_profit` = prix de clôture : ce ne sont pas des niveaux, mais l'absence de niveau. D6 et
D7 doivent afficher « non disponible » (même principe que IA13).

## 9. Exemples réels (R2)

Quatre messages produits par le moteur sur le pack ES v1.2 et validés par `SignalQuantitatif.model_validate`, conservés
hors de Git (données Databento, licence DA6) dans `docs/references/exemples_signal_quantitatif_v1.2.0/` et transmis
par voie privée : signal d'entrée vrai (historique arrêté au 06/09/2026), signal d'entrée faux (`GET /signal/ES`,
13/09/2026), valeurs `null` (historique de 120 séances), chauffe (12 séances, indicateurs et signal `null`).
Générateur : script hors dépôt `exemples_signal_r2.py` (journal JT-047).
