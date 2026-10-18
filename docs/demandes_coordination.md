# Demandes de coordination de la Piste Quant (D2 · D3 · D4)

**Émetteur :** RASOARINIRINA Marie Violette, Piste 2 — Quantitatif. **Date :** 2026-10-18 (UTC+3).
Ces points relèvent d'autres pistes : la Piste Quant ne les tranche pas seule (offre technique §2.4-2.5 :
dépendances inter-pistes gérées par un contrat écrit et versionné, revue croisée hebdomadaire des interfaces).

---

## Partie 1 — Piste Data (Harimamy Claudia ANDRIAHASIMBOLA) — point 9

| N° | Demande | Contexte | Réponse attendue |
|---|---|---|---|
| DA1 | **Convention ATR-14 / RSI-14 (D-003)** | D2 utilise le lissage de Wilder (pandas-ta) ; les colonnes `atr_14` / `rsi_14` du CSV du pack utilisent une moyenne simple. SMA-20 identique (écart < 1e-9) ; corrélation ATR 0,98, RSI 0,87 | Quelle convention fait référence pour DINIKA ? (à arbitrer avec l'encadreur) |
| DA2 | **API REST de la Piste Data (mode `prod`)** | `data/repository.py` attend : `GET /health`, `GET /api/v1/instruments/{id}/quality` (`valid`, `errors`), `GET /api/v1/instruments/{id}/gaps`, `GET /api/v1/instruments/{id}/candles` au format du contrat « Bougie » (`contracts/schemas.py`) | Date de disponibilité, URL, et confirmation de ces routes et formats |
| DA3 | **Série ajustée par ratio (D-018)** | Le pack est une série continue ajustée (`cumulative_adjustment_factor` de 0,872 à 1,014) : les PnL en dollars des années anciennes sont sous-estimés jusqu'à ~13 % | Confirmer la méthode ; une série non ajustée par contrat est-elle disponible ? |
| DA4 | **Second instrument réel** | Le critère D8 exige une validation hors-échantillon sur ≥ 2 instruments ; seul ES dispose d'un pack réel (GOLD est synthétique) | Un second pack gelé (manifest + SHA-256) est-il prévu, et lequel ? |
| DA5 | **Empreinte du rapport qualité** | Le SHA-256 du pack couvre le CSV, pas `QUALITY_REPORT.json` ; la Piste Quant épingle désormais l'empreinte officielle du CSV (D-024) | Le manifest peut-il inclure aussi l'empreinte des fichiers de qualité ? |

---

## Partie 2 — Piste IA (Oly Arimanana RAZAFINJATOVO) — point 10

**Objet :** relecture du contrat « Signal quantitatif » v1.1.0, produit par la Piste Quant et consommé par D6.
Fiche complète, avec exemple réel : `docs/contrat_signal_quantitatif.md`. Définition exécutable :
`contracts/schemas.py::SignalQuantitatif`.

Rappel : v1.1.0 ajoute des champs **facultatifs** (`version_contrat`, `signal_entree`, `taux_reussite_historique`,
`validation.protocole`, `niveau_risque`, `evaluation_risque`) ; un consommateur v1.0 continue de fonctionner.

| N° | Question | Proposition de la Piste Quant |
|---|---|---|
| IA1 | Les noms des champs conviennent-ils à D6 ? | noms de l'offre §2.4 (`taux_reussite_historique`, `niveau_risque`) |
| IA2 | Valeurs de `niveau_risque` | `"faible"`, `"modere"`, `"eleve"` (sans accent) |
| IA3 | Faut-il une direction « vente » ? | non : la stratégie de référence est longue seulement ; `signal_entree = false` signifie « pas de nouveau croisement » |
| IA4 | Fréquence de recalcul du taux de réussite | à la chauffe du service, puis réutilisé à chaque nouvelle bougie |
| IA5 | Routes consommées par D6 / D7 | `GET /signal/{id}`, `GET /risque/{id}/position`, `GET /risque/alertes`, `POST /backtest` + `GET /backtest/{id}/rapport` (D-032) |
| IA6 | Test de contrat côté IA | proposer un test qui valide les messages reçus avec `SignalQuantitatif.model_validate` |

Après accord : gel de la version 1.1.0 (mention « gelé le … » dans la fiche) et test de contrat ajouté à la CI des
deux pistes.

---

## Partie 3 — Grille de revue croisée (une autre étudiante) — point 11

Exigence de l'offre (§6.2) et de la Définition de « Terminé » de l'audit (A.2) : « le résultat a été revu par une autre
étudiante ». Durée indicative : 1 h 30.

**Préparation :** cloner la branche `quant/recette-j3`, puis :
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-core.txt
pytest
```

| N° | Point à vérifier | Fichiers | OK / remarque |
|---|---|---|---|
| R1 | La suite de tests passe chez la relectrice (exécution par un tiers) | — | |
| R2 | Aucune fuite du futur : le signal en t n'utilise que des données ≤ t, entrée à l'Open de t+1 | `strategy/rules.py`, `backtest/simulator.py` | |
| R3 | La calibration ne voit que le TRAIN de sa fenêtre | `backtest/walk_forward.py` | |
| R4 | Les valeurs manquantes restent `None` / `NaN`, jamais 0 | `integration/charger_donnees_pack.py`, `indicators/` | |
| R5 | Le SHA-256 du pack est vérifié avant tout calcul | `integration/pack_repository.py` | |
| R6 | Aucun paramètre de risque écrit hors de `config/instruments.py` | `risk/`, `backtest/` | |
| R7 | Taille en contrats entiers, stop et take-profit par ATR | `risk/position_sizing.py`, `risk/stops.py` | |
| R8 | Lisibilité : docstrings, noms, commentaires utiles | modules ci-dessus | |
| R9 | Cohérence entre la documentation et le code (au moins 3 décisions tirées au hasard dans `docs/decisions.md`) | `docs/` | |
| R10 | Le contrat « Signal quantitatif » correspond à la fiche | `contracts/schemas.py`, `docs/contrat_signal_quantitatif.md` | |

| Relectrice | Date | Conclusion | Signature |
|---|---|---|---|
| | | ☐ sans remarque ☐ remarques mineures ☐ corrections nécessaires | |

Les remarques seront traitées puis consignées dans `docs/journal_travail.md`.
