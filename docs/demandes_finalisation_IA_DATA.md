# Demandes de la Piste Quant aux Pistes Data et IA pour finaliser D2, D3, D4, D7 et D8

**Émetteur :** RASOARINIRINA Marie Violette, Piste 2 — Quantitatif.
**Destinataires :** Piste Data — Harimamy Claudia ANDRIAHASIMBOLA ; Piste IA — Oly Arimanana RAZAFINJATOVO.
**Copie :** M. RANAIVOSOA Sandamampianina, encadreur professionnel (approuve D2 à D8, matrice RACI du planning).
**Date :** 2026-10-22 (UTC+3), semaine S9 du planning (Sprint 3 — Convergence).
**Remplace et complète :** `docs/demandes_coordination.md` du 2026-10-18 (les numéros DA1 à DA5 et IA1 à IA6 sont
repris tels quels ; les demandes suivantes sont nouvelles).

**Sources utilisées :** planning `Planning_DINIKA_3mois.xlsx` (feuilles « Planning 3 mois », « Affectation & RACI »,
« Critères & Paramètres ») ; offre technique V2.0, §2.4 (dépendances), §2.5 (gestion des dépendances), §2.7 (routes) ;
code de la branche `quant/recette-j3` (commit `9be601f`).

> Rappel : DINIKA est un outil d'aide à la décision. Aucun ordre réel n'est exécuté, aucun gain n'est promis.

---

## 1. Où en est chaque livrable, et ce qui manque

Statuts : Terminé · En cours · À faire · À valider · Non vérifié.

| Livrable | Critère d'acceptation (planning) | Côté Piste Quant | Ce qui manque pour finir | Qui |
|---|---|---|---|---|
| **D2** Indicateurs | mise à jour < 5 s ; incrémental ; reproductible et testé | **Terminé** sur le pack ES gelé (incrémental testé, < 5 s mesuré) | flux réel de bougies depuis D1 (mode `prod`) ; convention ATR/RSI (D-003) | Data, encadreur |
| **D3** Walk-forward | hors-échantillon, déterministe ; métriques honnêtes ; rapport reproductible | **Terminé** sur ES (rapport régénérable, SHA-256 du dataset joint) ; D-023 et D-020 **à valider** | méthode d'ajustement de la série (D-018) ; second instrument réel | Data, encadreur |
| **D4** Risque | taille selon risque paramétré ; stop / take-profit par ATR ; exposition et perte max ; aucun paramètre en dur | **Terminé** ; valeurs D-028, D-031 et plafonds **à valider** | relecture du champ `niveau_risque` par D6 (contrat v1.1) | IA, encadreur |
| **D7** Tableau de bord (commun) | synthèse < 3 s ; alertes < 5 s ; bandeau permanent ; un panneau par piste | panneau risque **Terminé** (`afficher_panneau_risque_quant`, < 3 s mesuré) ; tableau assemblé **À faire** | panneau marché (Data) ; panneau sentiment (IA) ; contrat « Signal fusionné » ; assemblage, passerelle, `GET /dashboard/{id}`, WebSocket | les 3 pistes |
| **D8** Paper-trading (commun) | journal horodaté ; courbe de capital ; aucun ordre réel ; hors-échantillon sur **≥ 2 instruments** | simulation hors-échantillon ES **En cours** (en mémoire, journal et courbe de capital, aucun ordre réel) | signal fusionné de D6 (dépendance D6 → D8) ; second instrument réel ; stockage du journal ; routes `/simulation/*` ; campagne S12-S13 | les 3 pistes |

Ce que montrent les preuves aujourd'hui : 504 tests réussis, couverture 99,65 %, `ruff` sans erreur (2026-10-21).
Le flux réel de la Piste Data, le service de la Piste IA et l'assemblage commun n'ont **jamais été testés** : statut
**Non vérifié** pour toute la chaîne de bout en bout.

---

## 2. Demandes à la Piste Data (Harimamy Claudia)

Rôle de la Piste Data selon la matrice RACI : **R** pour D1, D9 et « sources et données licenciées » ; **R** à parts
égales pour D7, D8, Docker et sauvegarde.

| N° | Demande | Pourquoi la Piste Quant en a besoin | Réponse ou livraison attendue | Échéance proposée |
|---|---|---|---|---|
| DA1 | **Convention ATR-14 / RSI-14 (D-003)** | D2 utilise le lissage de Wilder ; le CSV du pack utilise une moyenne simple (corrélation ATR 0,98, RSI 0,87 ; SMA-20 identique) | convention retenue pour DINIKA, arbitrée avec l'encadreur | S10 |
| DA2 | **API REST de la Piste Data (mode `prod`)** | `data/repository.py` est prêt mais n'a jamais appelé un vrai service. Routes attendues : `GET /health`, `GET /api/v1/instruments/{id}/quality` (`valid`, `errors`), `GET /api/v1/instruments/{id}/gaps`, `GET /api/v1/instruments/{id}/candles` au format « Bougie » | URL, date de disponibilité, confirmation des routes et des formats (ou liste des écarts) | S10 |
| DA3 | **Série ajustée par ratio (D-018)** | les PnL en dollars des années anciennes sont sous-estimés jusqu'à ~13 % | confirmer la méthode ; dire si une série non ajustée par contrat existe | S10 |
| DA4 | **Second instrument réel** | D8 exige une validation hors-échantillon sur ≥ 2 instruments ; seul ES a un pack réel (GOLD est synthétique) | un second pack gelé (CSV + manifest + SHA-256 + rapport qualité), avec le nom de l'instrument, son tick et son multiplicateur | **S11 au plus tard** (campagne D8 en S12-S13) |
| DA5 | **Empreinte du rapport qualité** | le SHA-256 du manifest couvre le CSV, pas `QUALITY_REPORT.json` | le manifest peut-il inclure l'empreinte des fichiers de qualité ? | S11 |
| DA6 | **Licence Databento** *(nouvelle)* | le CSV du pack ES (source Databento) est public sur la branche `main` du dépôt GitHub depuis le commit `ad8a174` ; `sources/SOURCES_AND_LICENSES.md` demande de vérifier la licence avant toute redistribution publique | la redistribution est-elle autorisée ? Sinon : dépôt privé ou retrait du CSV (décision avec l'encadreur, la Piste Quant ne réécrit pas l'historique seule) | **S10, prioritaire** |
| DA7 | **Arrivée des nouvelles bougies** *(nouvelle)* | D2 accepte une bougie à la fois par `POST /bougie/{instrument_id}` (refuse doublon, retard, autre instrument : D-026). L'offre prévoit aussi `WebSocket /stream/{id}` | choisir : (a) D1 pousse chaque bougie vers `POST /bougie/{id}`, ou (b) la Piste Quant lit `GET /candles` ou le WebSocket. Préciser la fréquence et le fuseau horaire des horodatages | S10 |
| DA8 | **Service Docker `piste-data`** *(nouvelle)* | `docker-compose.yml` contient un emplacement commenté `piste-data` (port 8001, variable `PISTE_DATA_API_URL`) | un `Dockerfile` et un `HEALTHCHECK` ; garder le nom de service `piste-data` | S11 |
| DA9 | **Panneau marché D7** *(nouvelle)* | l'offre prévoit un panneau par piste ; le panneau risque Quant est une fonction appelable telle quelle | une fonction de même forme (`afficher_panneau_marche(instrument_id, bougies, ...)`, ou autre nom convenu), sans calcul d'indicateur dupliqué | S10 |
| DA10 | **Test de contrat « Bougie »** *(nouvelle)* | §2.5 de l'offre : la CI vérifie que la sortie de D1 reste conforme au contrat consommé par D2 | un test côté Data qui valide la sortie réelle de D1 avec `Bougie.model_validate` (`contracts/schemas.py`, ou `dinika_contracts` une fois créé : voir C1) | S11 |

---

## 3. Demandes à la Piste IA (Oly Arimanana)

Rôle de la Piste IA selon la matrice RACI : **R** pour D5, D6 et le suivi du budget API ; **R** à parts égales pour
D7, D8 et Docker. Dépendances de l'offre §2.4 : D2, D3, D4 → D6 par le contrat « Signal quantitatif » ;
D6 → D7 et D6 → D8 par le contrat « Signal fusionné ».

### 3.1 Relecture et gel du contrat « Signal quantitatif » v1.1.0 (déjà envoyée le 2026-10-18)

Fiche complète avec un exemple réel : `docs/contrat_signal_quantitatif.md`. Définition exécutable :
`contracts/schemas.py::SignalQuantitatif`. Les champs ajoutés sont facultatifs : un consommateur v1.0 continue de
fonctionner.

| N° | Question | Proposition de la Piste Quant |
|---|---|---|
| IA1 | Les noms des champs conviennent-ils à D6 ? | noms de l'offre §2.4 (`taux_reussite_historique`, `niveau_risque`) |
| IA2 | Valeurs de `niveau_risque` | `"faible"`, `"modere"`, `"eleve"` (sans accent) |
| IA3 | Faut-il une direction « vente » ? | non : stratégie longue seulement ; `signal_entree = false` veut dire « pas de nouveau croisement » |
| IA4 | Fréquence de recalcul du taux de réussite | au démarrage du service, puis réutilisé à chaque nouvelle bougie |
| IA5 | Routes consommées par D6 / D7 | `GET /signal/{id}`, `GET /risque/{id}/position`, `GET /risque/alertes`, `POST /backtest` + `GET /backtest/{id}/rapport` |
| IA6 | Test de contrat côté IA | un test qui valide les messages reçus avec `SignalQuantitatif.model_validate` |

**Réponse attendue :** accord ou liste de modifications, puis gel de la version 1.1.0 (date écrite dans la fiche).
**Échéance proposée :** S10.

### 3.2 Nouvelles demandes pour D7 et D8

| N° | Demande | Pourquoi la Piste Quant en a besoin | Réponse ou livraison attendue | Échéance proposée |
|---|---|---|---|---|
| IA7 | **Contrat « Signal fusionné »** | c'est l'entrée de D7 (assemblage) et de D8 (journal de simulation) ; il n'existe encore ni fiche ni schéma Pydantic | schéma proposé par la Piste IA, au minimum : instrument, horodatage, décision proposée (ex. « entrer » / « attendre »), justification (facteurs, sources, taux de réussite cité **avec son protocole**), version du « Signal quantitatif » reçu, version du contrat | **S10, bloquant pour D7 et D8** |
| IA8 | **Règle de fusion explicite** | D8 doit savoir quand une décision devient un trade simulé ; le critère D6 interdit la « boîte noire » | règle écrite (ex. le sentiment peut-il annuler un `signal_entree = true` ? peut-il en créer un ?) | S10 |
| IA9 | **Route `GET /signaux/{id}`** (offre §2.7) | D8 la consommera pour chaque nouvelle bougie | URL du service, fréquence de mise à jour, comportement si aucun signal | S11 |
| IA10 | **Fonctionnement si l'IA est indisponible** | exigence non fonctionnelle : « dégradation gracieuse si IA indisponible » | proposition commune : le panneau Quant reste affiché ; D8 marque la décision « IA indisponible » ou repasse sur le signal quantitatif seul (à choisir ensemble, puis faire valider) | S11 |
| IA11 | **Panneau sentiment D7** | un panneau par piste | une fonction appelable dans la mise en page commune, comme `afficher_panneau_risque_quant` | S10 |
| IA12 | **Service Docker `piste-ia`** | `docker-compose.yml` contient un emplacement commenté `piste-ia` | un `Dockerfile` et un `HEALTHCHECK` ; clé API en variable d'environnement, jamais dans le dépôt | S11 |
| IA13 | **Interprétation des valeurs `null`** | dans le « Signal quantitatif », `null` veut dire « non calculable » | confirmer que D6 ne remplace jamais un `null` par 0 et l'affiche comme « non disponible » | S10 |

---

## 4. Travail commun D7 / D8 à décider ensemble (les 3 pistes, approbation de l'encadreur)

À traiter pendant la revue croisée hebdomadaire des interfaces (30 min, offre §2.5).

| N° | Point | Proposition de la Piste Quant | À décider | Échéance |
|---|---|---|---|---|
| C1 | **Paquet partagé `dinika_contracts`** (offre §2.5) | partir de `contracts/schemas.py` (Bougie, Signal quantitatif), y ajouter Signal de sentiment et Signal fusionné, version SemVer | qui l'héberge et le publie ; date de bascule des 3 pistes | S10 |
| C2 | **Tests de contrat en CI** | un test par frontière : D1 → D2 (Bougie), D2/D3/D4 → D6 (Signal quantitatif), D6 → D7/D8 (Signal fusionné) | dans quelle CI ils tournent ; condition de blocage du merge | S11 |
| C3 | **Assemblage du tableau de bord D7** | une page à trois colonnes (marché / risque / sentiment) appelant les trois fonctions de panneau ; bandeau d'avertissement en haut, déjà prêt côté Quant | outil (Streamlit ou autre) ; passerelle commune ; `GET /dashboard/{id}` et WebSocket temps réel (offre §2.7) | S10-S11 |
| C4 | **Mesure des critères D7** | synthèse < 3 s et alertes < 5 s sont déjà mesurées par test pour le panneau Quant | mesurer de nouveau sur la page **assemblée**, données réelles | S11 |
| C5 | **Routes D8** (offre §2.7) | `POST /simulation/decision`, `GET /simulation/journal`, `GET /simulation/performance` | quelle piste les héberge ; format du journal | S10 |
| C6 | **Stockage du journal D8** | aujourd'hui en mémoire : rien n'est conservé au redémarrage | fichier en ajout seulement ou base de séries temporelles de la Piste Data ; règle de sauvegarde et de restauration (testée en S12) | S11 |
| C7 | **Capital virtuel de référence** (paramètre « commun » du planning) | 2 000 000 $ pour ES (D-012, tranché) ; à fixer pour le second instrument | valeur par instrument | S11 |
| C8 | **Plafond d'exposition du portefeuille D8** | 3,0 × le capital, provisoire (D-022) | valeur retenue (encadreur) | S11 |
| C9 | **Campagne de paper-trading** | zone hors-échantillon la plus récente, multiplicateur calibré sur la validation seulement (D-004) | instruments (≥ 2), période, taille de la zone hors-échantillon, dates de début et de fin | S12 (début) – S13 |
| C10 | **Déploiement Docker et TLS** | configuration Caddy prête, **jamais exécutée sous Docker** (D-008) | une machine et une date pour `docker compose -f docker-compose.tls.yml up` à trois services | S12 (J4) |
| C11 | **Revue croisée du code Quant** | grille prête : `docs/demandes_coordination.md`, partie 3 (R1 à R10, environ 1 h 30) | quelle étudiante relit, et quand | S10 |

---

## 5. Ce que la Piste Quant fournit déjà aux deux autres pistes

| Élément | Où | État |
|---|---|---|
| Contrat « Bougie » et « Signal quantitatif » v1.1.0 (Pydantic v2) | `contracts/schemas.py`, `docs/contrat_signal_quantitatif.md` | **À valider** par la Piste IA |
| Service FastAPI : `GET /signal/{id}`, `POST /bougie/{id}`, `GET /indicateurs/catalogue`, `GET /indicateurs/{id}`, `GET /risque/{id}/position`, `GET /risque/alertes`, `POST /backtest`, `GET /backtest/{id}/rapport`, `GET /provenance/{id}`, `GET /portefeuille`, `POST /reconciliation`, `GET /health` | `main.py` ; documentation sur `/docs` | Terminé (testé sur le pack ES) |
| Identifiant de corrélation : en-tête `X-Id-Execution` (fourni par l'appelant ou créé par le service) | `audit/logger.py`, `main.py` | Terminé |
| Panneau risque D7 appelable | `dashboard/panel_quant.py::afficher_panneau_risque_quant` | Terminé |
| Simulation hors-échantillon et portefeuille D8 | `paper_trading/simulator.py`, `paper_trading/portfolio.py` | En cours (en mémoire, un pack réel seulement) |
| Client de l'API Data (mode `prod`) | `data/repository.py` | Non vérifié (aucun service réel disponible) |

---

## 6. Décisions de l'encadreur qui touchent les autres pistes (rappel, inchangées)

Aucune n'est considérée comme validée tant que l'encadreur ne l'a pas tranchée. Détail : `docs/decisions.md` et
`docs/dossier_recette_J3.md`.

- **D-003** convention ATR/RSI (lien avec DA1) ;
- **D-018** prix ajustés par ratio (lien avec DA3) ;
- **D-022** plafond du portefeuille D8 (lien avec C8) ;
- **D-023** positions continues entre fenêtres TEST, **D-020** bougie d'entrée testée : changent les chiffres que
  D6 cite comme taux de réussite ;
- **D-028** perte maximale globale, **D-031** commission : désactivées tant que non fixées ;
- **D-030** niveau de risque transmis à D6 (lien avec IA1 à IA6) ;
- **D-033** moteur de backtesting interne (retrait éventuel de `backtesting==0.6.6` : non fait, en attente).

---

## 7. Calendrier (planning S9 à S13)

| Semaine | Dates | Jalon du planning | Réponses attendues |
|---|---|---|---|
| S9 | 19-23/10 | D7 : chaque piste livre son panneau ; D8 début | envoi de ce document |
| S10 | 26-30/10 | assemblage D7 ; D8 courbe de capital et journal | DA1, DA2, DA3, DA6, DA7, DA9 ; IA1 à IA8, IA11, IA13 ; C1, C3, C5, C11 |
| S11 | 02-06/11 | intégration de bout en bout ; synthèse < 3 s ; rapport mensuel n°3 | DA4, DA5, DA8, DA10 ; IA9, IA10, IA12 ; C2, C4, C6, C7, C8 |
| S12 | 09-13/11 | **J4 — Beta** : Docker, début de campagne, sauvegarde et restauration testées | C9 (début), C10 |
| S13 | 16-20/11 | **J5 — Recette définitive** : paper-trading ≥ 2 instruments | C9 (fin), métriques consolidées |

---

## 8. Grille de réponse

Merci de répondre ligne par ligne. Les réponses seront reportées dans `docs/journal_travail.md` et, si elles changent
une règle ou un paramètre, dans `docs/decisions.md` après accord de l'encadreur.

| N° | Réponse / décision | Responsable | Date | Statut (À faire · En cours · Terminé · À valider) |
|---|---|---|---|---|
| DA1 | | | | |
| DA2 | | | | |
| DA3 | | | | |
| DA4 | | | | |
| DA5 | | | | |
| DA6 | | | | |
| DA7 | | | | |
| DA8 | | | | |
| DA9 | | | | |
| DA10 | | | | |
| IA1 à IA6 | | | | |
| IA7 | | | | |
| IA8 | | | | |
| IA9 | | | | |
| IA10 | | | | |
| IA11 | | | | |
| IA12 | | | | |
| IA13 | | | | |
| C1 à C11 | | | | |
