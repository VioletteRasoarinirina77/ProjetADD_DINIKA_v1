# Décisions techniques — Piste Quantitatif DINIKA

Chaque décision est numérotée, datée et **assumée** (jamais cachée). Les choix marqués
« à valider » restent soumis à l'encadreur.

## D-001 — Couverture mesurée sur le code moteur uniquement
`audit/` et `paper_trading/` contiennent leurs `test_*.py` au même niveau que le code :
ils sont exclus de la mesure (`[tool.coverage.run] omit`). Les blocs
`if __name__ == "__main__"` (démos CLI) sont exclus. Seuil : 75 % (CDC).

## D-002 — Instruments réels vs synthétiques (point 4)
`InstrumentConfig.origine_donnees` : `REEL_GELE` (ES, pack v1.0 vérifié SHA-256) ou
`SYNTHETIQUE` (GOLD, fixtures). Défaut = `SYNTHETIQUE`. Aucun résultat « réel » ne doit
être annoncé pour un instrument synthétique.

## D-003 — Écart ATR/RSI entre D2 et le CSV de la Piste Data (point 29)
Constaté par test sur les 4453 lignes : SMA-20 identique (écart < 1e-9) ; EMA-20 converge
(< 0,01 après 100 bougies) ; ATR-14 et RSI-14 diffèrent en valeur (D2 : lissage de Wilder
via pandas_ta ; Piste Data : moyenne simple, corrélation 0,98 / 0,87).
Décision : D2 reste calculé de façon **indépendante** (les colonnes dérivées du CSV ne sont
jamais chargées dans `Bougie`). **À valider** avec l'encadreur : convention de référence.

## D-004 — D8 utilise le paramètre calibré par D3 (point 11)
`simuler_paper_trading_hors_echantillon` calibre le multiplicateur ATR sur la zone de
validation (via `calibrer_multiplicateur_atr`), l'applique à la zone hors-échantillon et
l'expose dans `multiplicateur_atr_utilise`. Aucune donnée hors-échantillon n'influence la
calibration (test dédié).

## D-005 — Règle de signal isolée (point 7)
`strategy/rules.py` porte `generer_signaux_entree` ; `walk_forward.py` la réexporte.

## D-006 — Dimanches conservés (point 28)
Aucun filtre par jour de semaine. Test : 744 bougies du dimanche présentes sur 4453.

## D-007 — Position ouverte en fin de données (à valider ; portée réduite par D-023)
Une position encore ouverte à la fin d'un DataFrame n'est pas comptée comme trade
(simplification assumée, documentée dans `simuler_trades`). Depuis D-023, le walk-forward ne
l'applique plus à chaque fenêtre TEST, seulement à la fin de la zone TEST (une position au plus).

## D-008 — TLS (exigence CDC non-fonctionnelle)
Le service FastAPI reste en HTTP sur le réseau Docker interne ; le chiffrement est assuré par un
reverse-proxy Caddy (`docker-compose.tls.yml`, `deploy/Caddyfile`), seul point exposé (80/443).
Certificat local auto-signé en dev, Let's Encrypt automatique si `DINIKA_DOMAINE` est un vrai domaine.
**Limite assumée** : configuration testée structurellement uniquement (pas d'exécution Docker dans
l'environnement de développement) ; à valider par un `docker compose -f docker-compose.tls.yml up`
avant la recette J5. Le journal d'audit et les clés en variables d'environnement restent inchangés.

## D-009 — Sharpe et drawdown : tranché par l'encadreur (journalier annualisé √252, equity)
**Défaut initialement corrigé** : l'ancienne formule divisait la chute (en POINTS) par `max(|sommet de
PnL cumulé en points|, 1)`. Quand le sommet était proche de 0, le résultat était en réalité un nombre de
points, affiché ensuite comme un pourcentage (constaté sur le pack réel : « drawdown 333,8 », soit
33 379 % à l'écran).

**Décision finale de l'encadreur** (remplace la version précédente de cette section) :
- **Sharpe** : rendements **journaliers** de la courbe d'equity (en dollars, PnL réellement dimensionné
  par D4), annualisé par **`√252`** (jours de bourse par an) — `backtest/metrics.py::calculer_sharpe_annualise`,
  constante `JOURS_TRADING_PAR_AN = 252`.
- **Drawdown** : calculé sur la **courbe d'equity en dollars** (pas sur un capital normalisé à 1) —
  `calculer_drawdown_equity`. Reste un ratio sans unité dans `[0, 1]`, mais reflète maintenant le compte
  réel (capital courant, taille en contrats entiers, coûts de transaction), pas une hypothèse de
  « 100 % investi sans levier ».
- La courbe d'equity est construite trade par trade dans `backtest/equity.py` à partir du capital
  résolu par D-012 (`config.instruments.resoudre_capital_virtuel`) et du dimensionnement réel de D4.
- Taux de réussite et nombre de trades sont inchangés (comptés sur le PnL en points, indépendamment de
  l'equity).

## D-013 — Bug corrigé : le dimensionnement ne suivait pas le capital courant
En connectant D-009 (equity) à D-012 (capital configurable), un bug a été trouvé dans
`backtest/simulator.py::simuler_trades` : chaque nouvelle entrée était dimensionnée avec le paramètre
`capital_virtuel` d'origine (jamais mis à jour), et non avec `capital_courant` (capital initial + PnL déjà
réalisés), qui était pourtant calculé (`capital_courant += pnl_dollars`) mais jamais relu. Le sizing ne
compoundait donc jamais au sein d'une même simulation. Corrigé : `calculer_risque(..., capital_courant,
...)`. Impact limité sur ES avec 2 M$ de capital (le compoundage change peu la taille), mais le
comportement correspond maintenant à ce que documente le module.

## D-010 — L'origine des données annoncée suit la source réellement lue
`/provenance/{id}` et le journal d'audit annonçaient `reel_gele` pour ES en mode `dev`, alors que les
données venaient de fixtures (version et SHA-256 vides). Corrigé : `dev` → toujours `synthetique` ;
`pack` → `reel_gele` + version + SHA-256 ; `prod` → origine de la config, sans hash (l'API Data n'en fournit pas).

## D-011 — Panneau D7 sur le pack réel : fenêtre de 1000 bougies et capital saisissable
Le walk-forward sur les 4453 bougies dure ~4,5 s (> seuil CDC de 3 s). Le panneau travaille donc sur les
1000 dernières bougies du pack (~4 ans) : limite affichée à l'écran, et mesurée par test (< 3 s).
Le capital virtuel est saisissable dans le panneau (valeur par défaut : D-012).

## D-012 — Dimensionnement d'ES : tranché par l'encadreur (capital configurable, contrat standard)
**Problème constaté** : avec l'ancien capital par défaut (10 000 $) et 1 % de risque par trade, le risque
autorisé était 100 $, alors que le risque d'UN contrat ES dépasse 7 000 $. La taille entière (règle non
négociable) tombait à 0 : ni signal dimensionné, ni trade en paper-trading.

**Décision finale de l'encadreur** :
- **Capital virtuel configurable**, par instrument, avec trois niveaux de priorité (`config/instruments.py`,
  `resoudre_capital_virtuel` / `resoudre_capital_portefeuille`) :
  1. valeur explicite passée par l'appelant (paramètre `capital_virtuel` de l'API, champ du panneau) ;
  2. variable d'environnement `DINIKA_CAPITAL_VIRTUEL` (déploiement) ;
  3. défaut par instrument, `InstrumentConfig.capital_virtuel_defaut`.
- **Contrat ES standard** (pas de micro-contrat MES) : `multiplicateur_contrat = 50`, inchangé.
- **1 % de risque par trade**, inchangé (`ParametresRisque.pourcentage_risque_par_trade`).
- **Sizing automatique**, inchangé : `taille = floor(risque_max_dollars / risque_par_contrat)` (D4).
- Le défaut d'ES est fixé à **2 000 000 $** dans `config/instruments.py` : c'est la valeur la plus basse
  qui garde une taille ≥ 1 sur la quasi-totalité des trades historiques du pack réel, avec le contrat
  standard et 1 % de risque — donc le résultat mécanique des quatre points ci-dessus, pas un choix libre.
  Le défaut de GOLD (synthétique) reste 10 000 $.
- Le panneau D7 explique toujours un « 0 contrat » avec les chiffres (`dashboard/synthese.py`), pour les
  cas où l'utilisateur choisit lui-même un capital plus faible.


## D-014 — Points d'amélioration indépendants de l'encadreur (A1, A3, A4, A5, A6)
- **A1 — Alertes D7 (< 5 s)** : `dashboard/alertes.py`, `generer_alertes()`. Signale un drawdown élevé,
  un Sharpe très négatif, une taille nulle, un ATR indisponible, trop peu de trades, ou un écart de
  réconciliation — chronométré et testé sous le seuil CDC de 5 s (`test_generer_alertes_prouve_le_critere_cdc_moins_de_5_secondes`).
  Les seuils (`SEUIL_DRAWDOWN_*`, `SEUIL_SHARPE_NEGATIF`, `NB_TRADES_MINIMUM_FIABLE`) sont des valeurs de
  travail, comme les autres seuils du projet : à valider par l'encadreur.
- **A3 — Disponibilité mesurable** : `HEALTHCHECK` dans le `Dockerfile` (interroge `/health` sans dépendance
  supplémentaire) et `restart: unless-stopped` sur tous les services (`docker-compose.yml`,
  `docker-compose.tls.yml`). Rend l'état "healthy/unhealthy" visible (`docker ps`) et permet un redémarrage
  automatique après un crash. Ne prouve pas un SLA de 99 % (cela dépend de l'hébergement), mais le rend
  mesurable et partiellement auto-réparant.
- **A4 — Versions figées** : `requirements-core.txt` passe de bornes `>=` à des versions exactes (`==`),
  celles testées par la suite complète. `requirements-vectorbt.txt` reste en borne minimale (jamais
  installée en pratique : absente de la CI et de l'image Docker).
- **A5 — PEP8 et docstrings** : `ruff` inclut désormais `W` et `D` (convention Google), avec
  `per-file-ignores` sur les tests. `ruff check .` passe sans exception.
- **A6 — Couverture** : 99,2 % globale (contre 96,7 % avant ces points). `main.py`, `config/instruments.py`
  et `scripts/generer_rapport_backtest.py` sont à 100 %. Reste 10 lignes non couvertes, toutes dans des
  branches d'affichage Streamlit ou de garde-fou peu risquées (`dashboard/panel_quant.py`,
  `paper_trading/portfolio.py`, `indicators/incremental.py`) — rendement décroissant au-delà.




## D-016 — Signal d'entrée calculé sur la série continue
*Entrée reconstituée d'après `docs/D3_processus.md`, `strategy/rules.py::ajouter_signaux` et
`tests/backtest/test_signaux_continus.py`. Date et décideur non documentés.*
**Constat.** Recalculer le signal sur chaque fenêtre déclarait un croisement fictif à la première
bougie dès que le prix était déjà au-dessus de sa moyenne : 47 fenêtres de test sur 70 (250/60).
**Décision.** Le signal est calculé une seule fois sur la série continue, puis transporté dans chaque fenêtre.
**Effet (chiffres de `D3_processus.md`).** 250/60 : 106 → 83 trades, Sharpe 0,186 → 0,002.

## D-017 — Sortie au gap
*Entrée reconstituée d'après `docs/D3_processus.md` et `backtest/simulator.py`. Date et décideur non documentés.*
**Constat.** Un stop touché sortait toujours au prix du stop, même si la bougie ouvrait en dessous.
**Décision.** Si la bougie ouvre sous le stop, la sortie se fait à l'Open. Le take-profit sort toujours
à son propre prix (aucun gain de gap comptabilisé).
**Effet (chiffres de `D3_processus.md`).** 250/60 : 83 → 82 trades, Sharpe 0,002 → 0,019.

## D-018 — Série continue ajustée par ratio
*Entrée reconstituée d'après `docs/D3_processus.md` et le CSV du PACK. Date et décideur non documentés.*
**Constat.** Le PACK est une série continue ajustée (`cumulative_adjustment_factor`) : mesuré sur le CSV,
facteur de 0,8716 à 1,0135 (0,8734 à la première bougie, 1,0 à la dernière). Les anciens prix ne sont pas
des cotations réelles.
**Décision.** Aucune reconversion en points bruts : les PnL en dollars des années anciennes sont exprimés
en points ajustés (sous-estimés jusqu'à environ 13 % en 2012). Limite signalée dans le rapport.
**À confirmer** avec la Piste Data (niveau des prix passés dépendant de rolls ultérieurs).

## D-019 — Performance de la simulation
*Entrée reconstituée d'après `docs/D3_processus.md` et `tests/backtest/test_simulateur_perf.py`.
Les gains annoncés ne sont pas remesurés ici. Date et décideur non documentés.*
**Constat.** L'accès ligne par ligne (`df.iloc[i]`) dominait le temps d'un backtest.
**Décision.** Simulation sur tableaux numpy ; une version de référence lente et lisible est conservée dans
`test_simulateur_perf.py` et doit produire des résultats strictement identiques.
**Effet (chiffres de `D3_processus.md`).** Synthèse D7 de 0,94 s à 0,11 s, résultats identiques.

## D-020 — Bougie d'entrée testée contre le stop-loss et le take-profit (à valider par l'encadreur)
**Constat.** `backtest/simulator.py` sautait la bougie d'entrée (t+1) : un stop touché le jour même de
l'entrée n'était détecté qu'à partir de t+2. Biais favorable au backtest, contraire au docstring qui
annonçait une hypothèse « conservatrice ».
**Décision.** La bougie d'entrée est évaluée par le même bloc que les bougies suivantes : sortie possible le
jour même (`sortie_ts == entree_ts`), stop prioritaire si stop et take-profit sont touchés sur la même bougie.
Le gap à l'ouverture ne s'applique pas à la bougie d'entrée (stop et take-profit sont calculés depuis son
Open) ; il reste traité à l'Open sur les bougies suivantes (D-017). Les autres règles sont inchangées.
**Effet mesuré sur le PACK ES v1.0.** Série complète (k = 2,5) : 79 trades, PnL identique, 1 trade clôturé le
jour de l'entrée. Walk-forward 250/60 : Sharpe 0,019 → 0,022, drawdown 17,8 % → 17,7 %, 82 trades.
Walk-forward 500/120 : 86 → 81 trades, Sharpe 0,098 → 0,045 (effet surtout indirect, via la calibration du
multiplicateur ATR sur TRAIN).
**Tests.** `tests/backtest/test_bougie_entree.py` (14 tests, sans valeur figée) ; copie de référence de
`test_simulateur_perf.py` et valeurs de `test_reference_pack_es.py` mises à jour. Rapport régénéré.




## D-021 — Mesure D4 : risque par trade (constat, aucun changement de code)
**Mesure sur le PACK ES v1.0** (série complète, k = 2,5, capital initial 2 000 000 $, 79 trades dont 45 perdants) :
taille de 1 à 16 contrats (médiane 4), exposition notionnelle médiane 31 % du capital (maximum 71 %). Le
dimensionnement vise 1 % du capital COURANT à l'entrée (le capital varie de 2 000 000 $ à environ 2 406 000 $).
**Résultat.** Aucune sortie sous le niveau du stop. Pire perte : 1,019 % du capital courant, soit 1,000 % avant
coût de transaction ; 3 trades dépassent 1 % uniquement à cause du coût (0,5 point).
**Erreur corrigée.** Une première lecture comparait les pertes à un risque initial fixe (20 000 $) et attribuait
à tort 16 dépassements aux gaps ; la taille suit le capital courant, qui dépasse 2 000 000 $.
**Limite.** Mesure faite avec k = 2,5 uniquement. Un gap à l'ouverture reste possible avec d'autres paramètres
(D-017 : sortie à l'Open) et la perte n'est alors pas bornée par la taille.
**Décision.** Aucune modification de D4. État des plafonds : plafond d'exposition par trade
(`risk/exposure.py`) désactivé par défaut ; plafond par portefeuille (`paper_trading/portfolio.py`) à 3,0 × capital,
valeur provisoire ; perte globale (journalière ou sur drawdown) non implémentée.
**À valider par l'encadreur :** (a) faut-il une perte globale maximale ? (b) faut-il activer le plafond
d'exposition par trade ? (c) valeur du ratio de portefeuille. (d) L'arrondi au tick de 0,25 n'est pas appliqué :
la série du pack est ajustée par ratio, seuls 76 prix sur 4 453 sont des multiples de 0,25.
**Limite.** Les expositions notionnelles des années anciennes sont sous-estimées (prix ajustés vers le bas).

## D-022 — Portefeuille (D8) aligné sur le moteur D3 ; capital obligatoire (à valider par l'encadreur)
**Constat.** Pour un seul instrument (ES, 2 000 000 $, k = 2,5), `paper_trading/portfolio.py` donnait 80 trades et
2 584 131,86 $ de capital final, contre 79 trades et 2 403 669,48 $ pour D3 : +180 463 $ sans raison de marché.
**Cause mesurée.** Le portefeuille pouvait rouvrir une position à l'Open de la bougie pendant laquelle la précédente
se fermait, alors qu'elle était encore ouverte à cet Open. D3 ignore un signal reçu pendant une position. Cette seule
règle explique tout l'écart : l'ajouter seule ramène le capital final à 2 403 669,48 $.
**Décision.** (1) Interdire la réentrée à l'Open d'une bougie de sortie. (2) Aligner les sorties sur D3 : bougie
d'entrée testée (D-020), sortie à l'Open en cas de gap (D-017), stop prioritaire ; ces règles ne changent pas le
résultat sur ES (série complète, k = 2,5) mais assurent la cohérence pour d'autres paramètres. (3) `capital_initial`
devient obligatoire dans `simuler_portefeuille` (l'ancien défaut de 10 000 $ donnait 0 trade sur ES réel, sans message).
(4) Une position fermée le jour de son entrée ne compte plus dans l'exposition des instruments traités ensuite.
**Preuve.** `paper_trading/test_portfolio_alignement_d3.py` (14 tests), dont l'équivalence : ES seul, le portefeuille
reproduit les 79 trades de D3 (dates, prix, PnL, capital final). 6 de ces tests échouent sur l'ancien code.
**À valider :** le ratio de plafond (3,0) reste provisoire ; le point (4) est un choix de conception.
## D-023 — Positions continues entre fenêtres TEST du walk-forward (à valider par l'encadreur)
*Décision prise le 2026-10-17 (UTC+3) par Marie Violette RASOARINIRINA (Piste Quant), option
« continuité » retenue parmi trois (continuité, clôture forcée au dernier Close, mesure seule).
Validation de l'encadreur professionnel : non encore obtenue.*

**Constat.** Chaque fenêtre TEST était simulée isolément : D-007 s'appliquait à CHAQUE fenêtre. Une
position encore ouverte à la dernière bougie d'une fenêtre disparaissait (ni trade, ni equity) et un signal
sur cette dernière bougie était perdu. Mesuré sur le PACK ES (lecture seule, calibration à capital fixe) :

| Train / Test | Trades comptés | Positions ignorées | dont gagnantes au dernier Close de la fenêtre |
|---:|---:|---:|---:|
| 60 / 20 | 68 | 109 | 88 |
| 250 / 60 | 82 | 42 | 39 |
| 500 / 120 | 81 | 22 | 20 |

Biais de sélection : les trades vite arrêtés au stop étaient gardés, les gagnants encore en cours
écartés. Le taux de réussite (destiné à D6) et le Sharpe étaient sous-estimés.

**Décision.** Les fenêtres TEST étant contiguës, la zone TEST est simulée d'un seul tenant
(`backtest/walk_forward.py`, `backtest/simulator.py::simuler_trades_detaille`) :
- au début de chaque fenêtre, le multiplicateur ATR est calibré sur SON train (inchangé), avec le capital
  réalisé connu à cet instant ; il s'applique aux entrées décidées dans cette fenêtre ;
- une position ouverte garde les stop et take-profit calculés à son entrée, même si la fenêtre change ;
- un signal sur la dernière bougie d'une fenêtre est exécuté à l'Open de la première bougie de la suivante ;
- seule la position éventuellement ouverte à la toute fin de la zone TEST reste non comptée (D-007).
La calibration sur train simule toujours son train isolément (inchangé).

**Effet mesuré sur le PACK ES v1.0** (capital 2 000 000 $) :

| Train / Test | Avant (trades / réussite / Sharpe / drawdown) | Après |
|---:|---|---|
| 60 / 20 | 68 / 13,2 % / −1,200 / 33,4 % | 103 / 42,7 % / 0,441 / 8,5 % |
| 250 / 60 | 82 / 34,1 % / 0,022 / 17,7 % | 90 / 44,4 % / 0,533 / 6,0 % |
| 500 / 120 | 81 / 34,6 % / 0,045 / 12,9 % | 85 / 44,7 % / 0,536 / 6,9 % |

En 250/60, 36 des 90 trades franchissent une frontière de fenêtre ; une position (entrée le 2026-08-03,
2 contrats) reste ouverte en fin de données. Les résultats se rapprochent de la simulation sur la série
complète (D-021 : 79 trades, environ 43 % de gagnants), ce qui confirme que l'ancien écart était un artefact.
Lecture honnête : un Sharpe de 0,53 sur 14,5 ans représente environ deux erreurs-types (≈ 0,26), pour une
seule règle et un seul instrument ; ce n'est pas une preuve de rentabilité future.

**Tests.** `tests/backtest/test_continuite_fenetres.py` (5 tests : stop conservé quand le multiplicateur
change, position finale renvoyée, appel par bougie avec le capital réalisé, équivalence avec une simulation
continue de la zone TEST, frontières franchies, calibration de chaque fenêtre sur son seul train) ; valeurs de
`tests/backtest/test_reference_pack_es.py` mises à jour ; rapport régénéré.

## D-024 — Empreinte SHA-256 officielle épinglée dans la configuration (point d'audit A3)
*2026-10-17 (UTC+3), Piste Quant.*
**Constat.** `PackDataRepository` comparait le CSV au seul manifest du pack : un CSV modifié accompagné d'un
manifest recalculé passait la vérification.
**Décision.** `InstrumentConfig.sha256_dataset_attendu` (ES : `23af73a8…3ac`, pack v1.0). Le repository
vérifie d'abord la cohérence CSV / manifest (message inchangé), puis l'égalité avec l'empreinte officielle
(`ErreurIntegritePack`, « empreinte officielle »). Une nouvelle version du dataset exige une modification
explicite et tracée de cette valeur, après validation avec la Piste DATA.
**Tests.** `tests/test_source_unique.py` (déplacé depuis `scripts/`, où pytest ne le collectait pas et où il
échouait à l'import).

## D-025 — Instruments synthétiques refusés par défaut par l'API (choix de la Piste Quant, à valider)
*2026-10-17 (UTC+3), option retenue par Marie Violette RASOARINIRINA parmi deux (garder GOLD étiqueté
« synthétique » / le refuser par défaut). Validation de l'encadreur : non encore obtenue.*
**Décision.** `main.obtenir_bougies` répond HTTP 403 pour un instrument SYNTHETIQUE (GOLD), hors mode `prod`,
sauf si `DINIKA_AUTORISER_SYNTHETIQUE` vaut 1/true/oui/yes. ES reste servi depuis le pack réel ; l'entrée ES
inutilisée de `main.FIXTURES_PAR_INSTRUMENT` est supprimée. Le chemin du pack n'est plus défini qu'une fois
(`integration/source_pack.py`, repris par `main.py`, `dashboard/panel_quant.py`, le script de rapport).
**Portée.** Seule l'API est concernée : le panneau Streamlit et les fonctions D8 lisent directement leurs
fixtures et les étiquettent toujours « synthétiques ». La suite de tests autorise explicitement les données
synthétiques (`conftest.py`) ; les tests du comportement par défaut retirent l'autorisation. Variable ajoutée à
`.env.example` et aux deux fichiers docker-compose (défaut 0).

## D-026 — Flux incrémental D2 strictement chronologique et mono-instrument (point d'audit A5)
*2026-10-17 (UTC+3), Piste Quant. Correction de défaut, aucune règle quantitative modifiée.*
**Constat.** `POST /bougie` et `indicators/incremental.py::mettre_a_jour` acceptaient une bougie déjà vue, plus
ancienne ou d'un autre instrument : SMA, EMA, RSI, ATR et MACD étaient recalculés sur un historique faux, sans erreur.
**Décision.** `EtatIndicateurs` mémorise `instrument_id` et `dernier_timestamp`. `mettre_a_jour` lève
`ValueError` (HTTP 422 côté API) si la bougie n'est pas strictement postérieure ou si l'instrument diffère ;
l'état n'est pas modifié. Une correction de bougie passée exige de rechauffer l'état depuis l'historique corrigé.
**Tests.** `tests/indicators/test_integrite_flux_incremental.py` (6 tests, dont l'API).

## D-027 — Grille de calibration D3 dans la configuration (point d'audit A4, valeurs inchangées)
*2026-10-17 (UTC+3), Piste Quant.*
`ParametresRisque.candidats_multiplicateur_atr` (défaut `[1,5 ; 2 ; 2,5 ; 3]`, valeurs > 0, au moins une) remplace la
constante de `backtest/walk_forward.py`, qui reste exportée en lecture seule. Résultats de référence identiques
(`test_reference_pack_es.py`). Les valeurs restent à valider par l'encadreur.
**Suite de A4.** (a) Perte globale : traitée par D-028. (b) Capital par défaut du panneau : traité par D-029.
(c) Reste ouvert — D8 (commun) : `CAPITAL_INITIAL_DEFAUT`, `TAILLE_HORS_ECHANTILLON_DEFAUT` et le
plafond de portefeuille de 3,0 restent écrits dans `paper_trading/`.

## D-028 — Perte maximale globale : coupe-circuit prévu, désactivé par défaut (à valider par l'encadreur)
*2026-10-18 (UTC+3), option « prévue mais désactivée » retenue par Marie Violette RASOARINIRINA parmi trois
(désactivée / activée à 20 % / ne rien coder). Valeur de la limite : à fixer par l'encadreur.*
**Constat.** Le critère D4 du CDC (« exposition & perte max ») n'était couvert que par la perte par trade (1 %).
**Décision.** `ParametresRisque.perte_max_globale_pourcentage` (None par défaut ; sinon 0 < X < 100). Règle
(`risk/perte_globale.py`, appliquée dans `backtest/simulator.py` au moment de la décision d'entrée) : si la perte du
capital RÉALISÉ depuis son plus haut atteint X %, aucune nouvelle entrée ; les positions ouvertes gardent leurs
stops ; les entrées reprennent quand la perte repasse sous X %. Capital réalisé (et non mark-to-market) : seule
valeur connue sans ambiguïté à la clôture.
**Effet.** Aucun tant que X n'est pas fixé : résultats de référence inchangés (`test_reference_pack_es.py`).
**Portée.** S'applique à D3 (backtest, calibration) et à D8 hors-échantillon, qui réutilisent `simuler_trades`.
`paper_trading/portfolio.py` (D8 commun) a sa propre boucle et ne l'applique pas : à aligner avec le travail commun
si la limite est activée (sinon l'équivalence D-022 ne tiendrait plus).
**Tests.** `tests/risk/test_perte_globale.py` (10 tests : mesure, bornes, désactivation par défaut, entrée bloquée
puis permise dans une simulation).

## D-029 — Capital par défaut du panneau risque D7 = capital D-012 de l'instrument
*2026-10-18 (UTC+3), choix de Marie Violette RASOARINIRINA (« corriger le code », plutôt que la documentation).*
**Constat.** D-011 annonçait le capital D-012 par défaut dans le panneau, mais `dashboard/panel_quant.py` et
`dashboard/synthese.py` utilisaient 10 000 $ : ouvert sans réglage, le panneau affichait « 0 contrat » sur ES.
**Décision.** Le champ « Capital virtuel » propose `resoudre_capital_virtuel(instrument)` (2 000 000 $ pour ES,
10 000 $ pour GOLD) ; `construire_synthese_panneau_risque(capital_virtuel=None)` résout de même. La constante
`risk/position_sizing.py::CAPITAL_VIRTUEL_DEFAUT`, devenue inutilisée, est supprimée. L'explication « 0 contrat »
reste testée en saisissant 10 000 $ explicitement.

## D-030 — Contrat « Signal quantitatif » v1.1.0 : signal d'entrée, taux de réussite, niveau de risque
*2026-10-18 (UTC+3), Piste Quant. Choix de Marie Violette RASOARINIRINA : niveau de risque par volatilité relative
(option recommandée parmi trois), taux de réussite en 250/60. Relecture par la Piste IA : à faire avant gel.
Valeurs des paramètres : à valider par l'encadreur.*
**Constat (audit A2).** L'offre technique (§2.4) prévoit que la Piste Quant transmette à D6 le taux de réussite
historique (D3) et le niveau de risque (D4) dans le contrat « Signal quantitatif ». `/signal` renvoyait
`validation = None` et n'indiquait pas s'il y avait un signal d'achat.
**Décision.** Champs ajoutés, tous facultatifs (compatibilité v1.0) : `version_contrat`, `signal_entree` (règle D3,
partagée par le backtest et le flux temps réel via `strategy/rules.py`), `taux_reussite_historique` et `validation`
avec `protocole` (walk-forward 250/60, `ParametresSignalQuantitatif`), `niveau_risque` et `evaluation_risque`
(`risk/niveau_risque.py` : percentile de l'ATR / Close sur 250 séances, seuils 0,33 / 0,66). `walk_forward_backtest`
joint désormais son protocole à tout résultat (`/backtest` compris). Le taux est calculé à la chauffe puis réutilisé.
Fiche destinée à la Piste IA : `docs/contrat_signal_quantitatif.md`.
**Mesures.** ES : taux 0,444 (90 trades) ; dernière bougie : `signal_entree = false`, `niveau_risque = faible`
(percentile 0,116). Signal incrémental identique au backtest sur les 4 453 bougies (247 signaux). Premier appel
`/signal/ES` (chauffe + walk-forward) : 3,16 s mesurées, une fois par démarrage.
**Limites.** Le panneau D7 garde son walk-forward 60/20 sur sa fenêtre de 1 000 bougies (protocole joint au
résultat) ; GOLD (150 bougies) ne publie ni taux ni niveau de risque.
**Tests.** `tests/test_contrat_signal_v1_1.py` (14 tests).

## D-031 — Commission de courtage par contrat, nulle par défaut (à valider par l'encadreur)
*2026-10-18 (UTC+3), Piste Quant (point 3 du plan d'achèvement).*
**Constat.** Le coût de transaction se limitait au spread fixe de 0,5 point ; aucune commission (D3 « coûts simplifiés »).
**Décision.** `InstrumentConfig.commission_par_contrat_dollars` (≥ 0, défaut 0), en dollars par contrat et par
aller-retour, déduite de `pnl_dollars` (donc de l'equity, du Sharpe et du drawdown) dans `backtest/simulator.py`. Le PnL
en points et le taux de réussite n'en dépendent pas. Le dimensionnement D4 ne l'intègre pas (comme le spread).
**Effet.** Aucun tant que la valeur reste 0 : résultats de référence inchangés.
**Limite.** `paper_trading/` (D8 commun) recalcule son PnL en dollars depuis les points : à aligner avant d'activer une
commission non nulle. **Valeur à fixer** par l'encadreur (tarif du courtier simulé).
**Tests.** `tests/backtest/test_commission.py` (3 tests).

## D-032 — Routes de l'offre technique §2.7 pour D2, D3 et D4
*2026-10-18 (UTC+3), Piste Quant (point 2 du plan d'achèvement). Aucune nouvelle règle quantitative.*
**Constat.** L'offre (§2.7, « indicatif ») prévoit `GET /indicateurs/{id}?horizon=`, `GET /indicateurs/catalogue`,
`POST /backtest`, `GET /backtest/{id}/rapport`, `GET /risque/{id}/position`, `GET /risque/alertes`, absentes de l'API.
**Décision.** Six routes ajoutées dans `main.py`, qui réutilisent les modules existants :
- `/indicateurs/catalogue` : indicateurs, méthode, périodes et chauffe par instrument ;
- `/indicateurs/{id}?horizon=N` : valeurs D2 batch des N dernières bougies de l'historique source (`null` en chauffe) ;
- `POST /backtest` : walk-forward sur une période (`debut`/`fin` avec fuseau), protocole de référence 250/60 par défaut,
  rapport identifié (`id_backtest`, journalisé comme identifiant de corrélation), avertissement « ne préjuge pas des
  performances futures » ; `GET /backtest/{id}/rapport` le relit. Rapports en mémoire (100 au plus), perdus au
  redémarrage : ils sont rejouables à l'identique ;
- `/risque/{id}/position?capital_virtuel=` : dimensionnement D4 sur le dernier Close et niveau de risque ;
- `/risque/alertes?instruments=` : alertes D7 (instruments réels par défaut), synthèse sur 1 000 bougies (D-011).
`GET /backtest/{instrument}` (60/20 par défaut) est conservé pour compatibilité. La fenêtre de 1 000 bougies est définie
une seule fois (`dashboard/synthese.py::FENETRE_MAX_BOUGIES_PACK`).
**Tests.** `tests/test_api_routes_offre.py` (23 tests : valeurs identiques aux modules, périodes, erreurs 403/404/422).

## D-033 — Moteur de backtesting développé en interne ; backtesting.py et vectorbt non retenus (point d'audit A8, à valider par l'encadreur)
*2026-10-20 (UTC+3), Piste Quant. **Statut : en attente de validation par l'encadreur** (arbitrage prévu par l'offre
technique). Aucun changement de code.*
**Constat.** L'offre technique (§2.6, tableau des outils) indique pour le backtesting « backtesting.py / vectorbt
(arbitré en Sprint 0) ». Cet arbitrage n'était tracé nulle part. Aucun module ni test n'importe `backtesting` ou
`vectorbt` ; pourtant `backtesting==0.6.6` figure dans `requirements-core.txt` (installé par la CI et l'image Docker) et
`vectorbt` dans `requirements-vectorbt.txt` (jamais installé).
**Décision proposée.** Le backtest est un simulateur interne écrit avec pandas et NumPy (`backtest/simulator.py`,
`backtest/walk_forward.py`, `backtest/metrics.py`, `backtest/equity.py`), réutilisé par D8. Raison : chaque règle dont
dépend un chiffre du rapport est écrite explicitement, documentée ici et testée, au lieu de dépendre des conventions
internes d'une bibliothèque :
- calibration du multiplicateur ATR sur TRAIN seulement, zone TEST continue (D-023) ;
- taille en contrats entiers sur le capital courant, multiplicateur du contrat (D4, D-012) ;
- prix de sortie au stop, au take-profit ou à l'Open en cas de gap, bougie d'entrée testée (D-017, D-020) ;
- spread et commission par contrat (D-031), coupe-circuit de perte globale (D-028) ;
- Sharpe journalier √252 et drawdown sur l'equity en dollars (D-009) ;
- même moteur pour D3 et le paper-trading D8 (D-022).
**Effet.** Aucun sur les résultats. Le mémoire (§4.3.2) présente déjà ce choix.
**Proposition (non appliquée).** Retirer `backtesting==0.6.6` de `requirements-core.txt` ; conserver
`requirements-vectorbt.txt` comme option documentée ou le supprimer. Décision de M. V. RASOARINIRINA (2026-10-20) :
ne rien retirer avant la validation de l'encadreur ; analyse des conséquences du retrait dans JT-019.
**Preuve.** recherche `^(from|import) (backtesting|vectorbt)` dans le dépôt (hors `.venv`) : aucun résultat.
