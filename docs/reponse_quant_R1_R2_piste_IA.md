# Réponse de la Piste Quant aux demandes R1 et R2 de la Piste IA

*Émetteur : Piste 2 — Quantitatif (M. V. RASOARINIRINA). Destinataire : Piste 3 — IA & Décision. Copie : Piste Data,
encadreur professionnel. Date : 2026-10-27. Répond à : « Réponse de la Piste IA aux demandes de la Piste Quant » du
2026-10-27, demandes R1 et R2.*

## R1 — Deux champs ajoutés au Signal quantitatif (IA1, IA4) : fait

- `protocole_backtest` (texte) : résumé du protocole du taux de réussite, par exemple
  `walk-forward glissant 250/60, 71 fenêtres, TEST du 2012-12-17 au 2026-09-10`. Il est dérivé de
  `validation.protocole` par le schéma lui-même : il ne peut pas contredire le protocole détaillé.
- `date_calcul_taux_reussite` (date-heure UTC) : moment du calcul du taux, à la chauffe du service. Elle ne change pas
  quand le taux est réutilisé à chaque nouvelle bougie : D6 peut donc signaler un taux ancien.
- Les deux champs sont facultatifs et valent `null` quand il n'y a pas de taux.
- **Version : 1.2.0**, et non 1.1.1. Votre propre règle pour le Signal fusionné (« ajouter un champ facultatif =
  version mineure ») est aussi celle de SemVer. Un consommateur v1.1 continue de fonctionner (test automatisé).
  Merci de vérifier que votre test de contrat n'impose pas la valeur exacte `"1.1.0"` de `version_contrat`.

## R2 — Exemples réels et lecture de la taille et des stops

**Exemples.** Quatre messages réels v1.2.0, produits par le moteur sur le pack ES v1.2 et validés par
`SignalQuantitatif.model_validate`, vous sont transmis par voie privée (ils contiennent des prix Databento : licence
DA6, pas de dépôt Git) :

| Fichier | Cas |
|---|---|
| `signal_quantitatif_v1.2.0_1_signal_entree_true.json` | signal d'entrée vrai (historique arrêté au 06/09/2026) |
| `signal_quantitatif_v1.2.0_2_signal_entree_false.json` | signal d'entrée faux : réponse réelle de `GET /signal/ES` (13/09/2026) |
| `signal_quantitatif_v1.2.0_3_valeurs_null.json` | taux, protocole, date et niveau de risque `null` (120 séances) |
| `signal_quantitatif_v1.2.0_4_chauffe_indicateurs_null.json` | chauffe : indicateurs et signal d'entrée `null` (12 séances) |

Point d'attention, visible dans le 4e exemple : quand l'ATR vaut `null`, la taille vaut 0 et le stop-loss et le
take-profit sont égaux au prix de clôture. Ce ne sont pas des niveaux : à afficher « non disponible » (même principe que IA13).

**Taille et stops dans D8 — précision.** D8 n'appelle pas `GET /risque/{id}/position`. Il calcule la taille, le
stop-loss et le take-profit lui-même, avec la même fonction que cette route (`calculer_risque`), au moment de
l'exécution : à l'ouverture de la bougie qui suit la décision, sur le capital courant de la simulation et avec l'ATR
connu à la décision. Le résultat suit donc exactement les règles de D4, sans appel réseau. Nous confirmons que D6 ne
doit transmettre ni taille ni stops : D8 n'attend de D6 que `decision` (« entrer » ou « attendre »), la source
(« fusion ») et la justification, par `POST /simulation/decision`.

## Suite côté Quant, après le gel du Signal fusionné (30/10)

- Lecture de `GET /signaux/{id}` par D8 : `decision` seule ouvre une entrée ; HTTP 404 `aucun_signal` = « attendre » ;
  `mode_fusion = "technique_seule"` journalisé comme « IA indisponible » (IA9, IA10).
- Test de frontière D6 → D8 côté consommateur (C2).
