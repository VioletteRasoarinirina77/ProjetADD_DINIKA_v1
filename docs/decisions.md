# Décisions techniques — Piste Quantitatif DINIKA

Chaque décision est numérotée, datée et **assumée** (jamais cachée). Les choix marqués
« à valider » restent soumis à l'encadreur. Depuis le 2026-10-23, les décisions qui attendaient l'encadreur ont été
tranchées **par raisonnement** par la Piste Quant (D-034) : elles s'appliquent, mais restent à présenter à l'encadreur,
qui peut les modifier. Aucune n'est présentée comme validée par lui.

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
jamais chargées dans `Bougie`). **Convention retenue (D-034) : Wilder**, définition d'origine de l'ATR et du RSI ;
à communiquer à la Piste Data et à présenter à l'encadreur.

## D-004 — D8 utilise le paramètre calibré par D3 (point 11)
`simuler_paper_trading_hors_echantillon` calibre le multiplicateur ATR sur la zone de
validation (via `calibrer_multiplicateur_atr`), l'applique à la zone hors-échantillon et
l'expose dans `multiplicateur_atr_utilise`. Aucune donnée hors-échantillon n'influence la
calibration (test dédié).

## D-005 — Règle de signal isolée (point 7)
`strategy/rules.py` porte `generer_signaux_entree` ; `walk_forward.py` la réexporte.

## D-006 — Dimanches conservés (point 28)
Aucun filtre par jour de semaine. Test : 744 bougies du dimanche présentes sur 4453.

## D-007 — Position ouverte en fin de données (portée réduite par D-023 ; décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-020 — Bougie d'entrée testée contre le stop-loss et le take-profit (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-022 — Portefeuille (D8) aligné sur le moteur D3 ; capital obligatoire (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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
## D-023 — Positions continues entre fenêtres TEST du walk-forward (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-025 — Instruments synthétiques refusés par défaut par l'API (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-028 — Perte maximale globale : coupe-circuit, 10 % pour ES (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-031 — Commission de courtage par contrat, 5 $ pour ES (décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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

## D-033 — Moteur de backtesting développé en interne ; backtesting.py et vectorbt non retenus (point d'audit A8 ; décidé par raisonnement le 2026-10-23, D-034 ; à présenter à l'encadreur)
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
**Mise à jour 2026-10-23 (D-034).** Retrait de `backtesting==0.6.6` de `requirements-core.txt`, autorisé par
M. V. RASOARINIRINA (aucun paquet ne le requiert : `pip show backtesting` → « Required-by » vide). `requirements-vectorbt.txt`
est conservé comme option documentée.
**Preuve.** recherche `^(from|import) (backtesting|vectorbt)` dans le dépôt (hors `.venv`) : aucun résultat.

## D-034 — Décisions en attente tranchées par raisonnement (Piste Quant)
*2026-10-23 (UTC+3). Décision de M. V. RASOARINIRINA : ne plus attendre l'encadreur, raisonner sur la logique de chaque
point, appliquer, puis présenter l'ensemble à l'encadreur, qui peut modifier chaque choix. Mesures : ES, pack v1.0.*

**Choix conservés (aucun changement de code).**
- **D-023** positions continues entre fenêtres TEST : les fenêtres servent à recalibrer le multiplicateur, pas à
  remettre le compte à zéro ; couper les positions biaisait les résultats (34,1 % → 44,4 % de réussite en 250/60).
- **D-020** bougie d'entrée testée : l'entrée a lieu à l'Open ; le plus haut et le plus bas de la séance peuvent
  survenir après. Les ignorer serait une hypothèse favorable.
- **D-007** position finale non comptée : un trade non terminé n'a pas de résultat. La clôturer au dernier Close
  donnerait 91 trades et 45,1 % (gain latent de 6 350 $), résultat d'une sortie artificielle. Elle reste tracée à part.
- **D-003** Wilder ; **D-018** prix ajustés par ratio (rendements en % conservés) ; **D-027** grille
  {1,5 ; 2 ; 2,5 ; 3} × ATR ; **D-022** plafond du portefeuille 3,0 × capital ; **D-025** synthétiques refusés ;
  **D-030** seuils 0,33 / 0,66 (tiers égaux).

**Règles activées pour ES (`config/instruments.py`).** Valeurs propres à l'instrument réel ; les défauts de
`ParametresRisque` restent `None` (GOLD synthétique inchangé).
- **D-028** coupe-circuit à **10 %** depuis le plus haut du capital réalisé (≈ 10 pertes pleines à 1 %) ; ne se
  déclenche pas sur l'historique ES (drawdowns de 6,1 % à 8,4 %).
- **Exposition notionnelle d'un trade ≤ 100 % du capital** (aucun levier sur un seul trade). Sans effet en 250/60 ;
  réduit quelques tailles en 60/20 et 500/120, quand la calibration retient un stop serré.
- **D-031** commission **5 $ par contrat aller-retour** : ordre de grandeur des frais courtier + bourse +
  compensation sur ES ; **la source précise reste à citer dans le mémoire**.

**Effet mesuré (walk-forward, capital 2 000 000 $).**

| Protocole | Avant D-034 | Après D-034 |
|---|---|---|
| 60/20 | 103 trades, 42,7 %, Sharpe 0,441, DD 8,5 % | 103 trades, 42,7 %, Sharpe 0,446, DD 8,4 % |
| 250/60 (référence) | 90 trades, 44,4 %, Sharpe 0,533, DD 6,04 % | 90 trades, 44,4 %, Sharpe 0,529, DD 6,06 % |
| 500/120 | 85 trades, 44,7 %, Sharpe 0,536, DD 6,9 % | 85 trades, 44,7 %, Sharpe 0,537, DD 6,9 % |

Attribution (60/20) : commission seule 0,441 → 0,435 ; plafond d'exposition seul 0,441 → 0,448 ; les deux ensemble
0,446. Les effets ne s'additionnent pas : un trade modifié change le capital, donc la taille des suivants.

**Autres décisions appliquées.**
- **Panneau D7 en 250/60 sur le pack réel** (`dashboard/synthese.py::protocole_panneau`) : un seul protocole affiché,
  celui du rapport D3 et du taux transmis à D6. Les fixtures (150 ou 300 bougies) gardent 60/20. Minimum sur le pack :
  60 bougies réservées à D8 + 310 = 370 ; le protocole est affiché sous les métriques.
- **Zone hors-échantillon D8 par défaut : 250 bougies** (≈ 1 an, environ 6 trades) au lieu de 30 (0 à 2 trades).
- **T5 : référence « acheter et conserver »** dans le rapport D3 (`backtest/metrics.py::metriques_acheter_et_conserver`) :
  même zone TEST, sans levier, mêmes définitions de Sharpe et de drawdown. En 250/60 : rendement +498,9 %,
  Sharpe 0,770, drawdown 37,8 %. **La stratégie fait moins bien en Sharpe (0,529), avec un drawdown six fois plus
  faible.** Ce résultat est publié tel quel.
- **D-033** : retrait de `backtesting==0.6.6` (voir D-033).

**Incohérence corrigée, révélée par l'activation.** Le portefeuille D8 (`paper_trading/portfolio.py`) ne déduisait pas
la commission et n'appliquait pas le coupe-circuit, contrairement à D3 (écart mesuré : 65 $ = 5 $ × 13 contrats sur le
premier trade). Il applique désormais les deux ; un test vérifie l'identité D3 = portefeuille avec un coupe-circuit qui se
déclenche réellement (2 %). L'explication « 0 contrat » du panneau indique désormais le plafond d'exposition quand c'est
lui qui bloque, avec un capital minimal qui respecte les deux règles.

## D-035 — Défaut des facteurs de roll du pack ES v1.0 (DA3) : analyse de sensibilité, référence inchangée
*2026-10-23 (UTC+3), Piste Quant. Signalé par la Piste Data ; vérifié sur le pack (JT-033).*
**Constat.** Les 58 facteurs d'ajustement de la série continue v1.0 sont mal calculés : le rendement des jours de
changement de contrat est à peu près élevé au carré (13/03/2012 : +2,56 % ajusté contre +1,22 % brut ; rendement
absolu moyen 1,84 % les jours de roll contre 0,61 % les autres jours). Ce défaut touche aussi D-018.
**Décision.** Le pack v1.0 reste gelé et sert toujours de référence reproductible ; aucune règle n'est modifiée. Une
analyse de sensibilité relance le même walk-forward sur les prix bruts (prix ajusté ÷ `cumulative_adjustment_factor`,
formule de la Piste Data) : `python -m scripts.analyse_sensibilite_roll` → `docs/analyse_sensibilite_roll_ES.md`.
**Résultat.** 250/60 : Sharpe 0,529 (ajusté) contre 0,635 (brut), drawdown 6,1 % contre 6,0 % ; 60/20 : 0,446 contre
0,476 ; 500/120 : 0,537 contre 0,520. Acheter et conserver reste supérieur en Sharpe (0,737 à 0,770) avec un drawdown
de 35 à 38 %. Les conclusions ne reposent donc pas sur le défaut.
**Suite.** Remplacer la référence par le pack v1.1 corrigé dès sa livraison (achat de données soumis à l'encadreur).

## D-036 — Client de la Piste Data : route `/marche/{id}/series` et relais WebSocket (DA2, DA7)
*2026-10-23 (UTC+3), Piste Quant, à la suite de la réponse de la Piste Data du même jour.*
**Constat.** `data/repository.py` n'appelait que `/api/v1/instruments/{id}/...`, qui lit un fichier figé au 13/09/2026 et ne
connaît que ES ; la Piste Data recommande `GET /marche/{id}/series?horizon=1d` (base PostgreSQL, UTC, tous instruments) et
propose un flux `WebSocket /stream/{id}` (mode « Data diffuse »).
**Décision.** (1) `DataRepository.series()` lit la nouvelle route ; `candles_validees()` (mode `prod`) l'utilise ;
l'ancienne méthode `candles()` reste disponible mais n'est plus appelée. Contrôles côté Quant : contrat `Bougie`, instrument,
tri et refus des doublons (D-026) ; chargement tracé dans le journal d'audit (`chargement_series_data`). (2) Nouveau relais
`data/flux_bougies.py` : il transmet à `POST /bougie/{id}` chaque bougie **clôturée** (sinon fuite du futur) et
**strictement plus récente** que la dernière connue du service Quant ; il ignore et trace les messages de contrôle, les
doublons, les retards et les autres instruments ; il se reconnecte après une coupure (délai doublé, plafonné à 30 s). Le
calcul D2 reste à un seul endroit. Aucune dépendance ajoutée : `websockets` est déjà installé par Streamlit.
**Hypothèses à confirmer avec la Piste Data.** Réponse de `/marche/{id}/series` = liste JSON au contrat `Bougie` ; message
WebSocket = une bougie ou une liste de bougies, tout objet sans `close` étant un message de contrôle ; horodatage = ouverture
de la période, en UTC.
**Limite.** L'ancienne séquence refusait les données que la Piste Data déclarait invalides (`/quality`) ; la nouvelle route
n'a pas (encore) d'équivalent connu : la question est posée à la Piste Data. Aucun essai contre le vrai service n'a été fait.

## D-037 — Paper-trading en direct D8 : décisions, exécution à la bougie d'après, journal persistant
*2026-10-25 (UTC+3), Piste Quant. Décision de M. V. RASOARINIRINA : finir sans attendre l'encadreur.*
**Constat.** L'offre (§2.7) prévoit `POST /simulation/decision`, `GET /simulation/journal` et `GET /simulation/performance` ;
seule la simulation hors-échantillon en mémoire existait, sans journal conservé ni validation sur plusieurs instruments.
**Décision.** `paper_trading/live.py` : une décision « entrer » (source « quant » ou « fusion ») devient un ordre exécuté à
l'Open de la bougie d'après (aucune fuite du futur), avec les règles de D3 : taille et niveaux calculés sur le prix d'entrée
réel et le capital courant, bougie d'entrée testée (D-020), stop prioritaire, sortie à l'Open en cas de gap (D-017), spread
et commission (D-031), coupe-circuit (D-028), plafond d'exposition par trade et de portefeuille (D-022, D-034). Les ordres
irrecevables sont tracés avec leur motif. Le journal (JSON Lines en ajout seulement, `logs/simulation_d8.jsonl`, variable
`DINIKA_JOURNAL_SIMULATION`) est relu au démarrage. `POST /bougie/{id}` exécute les ordres et teste les positions.
`simuler_hors_echantillon_instruments` applique la validation hors-échantillon à plusieurs instruments, chacun calibré
sur sa seule zone de validation. Le stockage partagé (PostgreSQL) reste une décision commune.
**Preuve.** `paper_trading/test_live.py` (13 tests) et `tests/test_api_simulation.py` (4 tests) ; suite complète : 551 tests
réussis, couverture 99,61 %.


## D-038 — Client de la Piste Data aligné sur l'API 2.4.0 (réponse DA1-DA10 du 2026-10-26)
*2026-10-26 (UTC+3), Piste Quant, à la suite de la réponse de la Piste Data (`Reponse_Data_2026-10-26/`, hors Git).*
**Constat.** Les hypothèses de D-036 étaient fausses sur quatre points, vérifiés dans `README_API.md`, `openapi.json` et
`test_api_v240.py` livrés par la Piste Data : (1) `/marche/{id}/series` rend un objet `{"bars": [...]}` et non une liste :
le mode `prod` échouait ; (2) sans `limit`, l'API ne rend que 500 bougies, et sans `start`, seulement les plus récentes ;
(3) le flux envoie `{"type": "snapshot"|"bars", "bars": [...]}` : le relais ne transmettait aucune bougie ; (4) chaque barre
porte `timeframe = "1d"` (l'horizon), alors que le moteur et le pack écrivent `"1D"` : le relais aurait levé `KeyError`.
**Décision.** `series()` lit `bars` (une liste nue reste acceptée), demande `limit=5000` depuis `start=1970-01-01` et
pagine par `start` tant qu'une page est pleine (`start` inclusif : la bougie déjà lue est écartée) ; `vers_bougie` ramène
`"1d"` à `"1D"` et refuse un timeframe différent de l'horizon demandé ; `decoder_message` lit `bars` ; un message `revision`
est journalisé (`bougie_flux_revision`) mais **non appliqué** : l'état incrémental n'avance que dans le temps (D-026), et
corriger une bougie passée exige de rechauffer l'état depuis l'historique. Aucune dépendance ajoutée.
**Hors périmètre de cette décision.** Port de l'API Data (8000 aujourd'hui, réglable par `PISTE_DATA_API_URL` et
`PISTE_DATA_WS_URL`) ; clé d'accès `X-API-Key` (désactivée par défaut, à décider à la revue d'interfaces) ; pack ES v1.2.
**Preuve.** `tests/test_data.py`, `tests/test_api_data.py`, `tests/test_flux_bougies.py` (30 tests, dont un serveur
WebSocket réel au format 2.4.0). **Limite.** Aucun essai contre le vrai service de la Piste Data.

## D-039 — Pack ES v1.2 accepté hors de Git ; rapport qualité au format v1.2 (réponse Data du 2026-10-26)
*2026-10-26 (UTC+3), Piste Quant. Statut : appliqué ; à présenter à l'encadreur.*
**Constat.** Le pack v1.2 (4 512 séances, jours de roll corrigés, empreinte `70e3e5ee…aeab07195`) était refusé à juste titre
par D-024 (une seule empreinte officielle, celle de la v1.0). Son rapport qualité change de format : clés renommées
(`duplicate_timestamps`, `invalid_ohlc`, `negative_volume`), nouvelle clé `non_positive_prices`, plus de `chronological`, plus
de `GAPS.json` ; l'ancien code concluait à tort « ordre chronologique non garanti ».
**Décision.** (1) `InstrumentConfig.sha256_autres_versions` déclare les autres versions gelées acceptées, par numéro de
version du manifest ; une version absente reste contrôlée contre l'empreinte v1.0, donc refusée si son CSV diffère. (2)
`quality()` lit les deux formats ; quand le rapport ne garantit pas l'ordre, le moteur vérifie lui-même que les horodatages du
CSV sont strictement croissants ; sans `GAPS.json`, les trous de plus de 3 jours sont calculés sur les bougies (2 pour la v1.2).
(3) Les scripts de rapport suivent `DINIKA_PACK_DIR` et écrivent `docs/rapport_backtest_ES_v1.2.md` et
`docs/analyse_sensibilite_roll_ES_v1.2.md` (résultats dérivés, sans données brutes) ; les fichiers v1.0 sont inchangés.
**Licence (DA6).** Le pack v1.2 reste dans `Reponse_Data_2026-10-26/`, ignoré par Git ; les tests n'en dépendent pas
(`tests/integration/test_pack_versions.py` travaille sur une copie modifiée du pack v1.0).
**Résultat v1.2 (250/60).** 85 trades, 44,7 %, Sharpe 0,529, drawdown 6,7 % ; acheter et conserver : Sharpe 0,702, drawdown
35,1 %. La référence du mémoire reste la v1.0 tant que le défaut ci-dessous n'est pas tranché.
**Défaut découvert — À valider.** Quand le dimensionnement donne 0 contrat, `backtest/simulator.py` ouvre quand même une
position de taille 0 : elle bloque les entrées jusqu'à sa sortie et compte comme trade (gagnant si le take-profit est atteint).
v1.2 250/60 : une position de 0 contrat du 23/04/2025 au 10/09/2025. v1.0 250/60 : aucune (référence inchangée) ; v1.0
500/120 : une. Le paper-trading en direct (D-037) ignore déjà un ordre de taille nulle. Correction proposée : ne pas entrer
quand la taille est nulle (mesuré : v1.2 250/60 → 86 trades, 45,3 %, Sharpe 0,601 ; v1.0 500/120 → 84 trades, Sharpe 0,555).

## D-040 — Aucune position de 0 contrat dans le backtest D3 ; pack v1.2 = référence du mémoire
*2026-10-26 (UTC+3). Décision de M. V. RASOARINIRINA sur proposition de la Piste Quant (choix « Corriger » et « Pack v1.2 »).
À présenter à l'encadreur.*
**Constat.** Voir D-039 : `simuler_trades_detaille` ouvrait une position quand la taille calculée valait 0.
**Décision.** (1) `backtest/simulator.py` n'entre plus quand `taille_position_recommandee` vaut 0 ; le signal est ignoré et
les signaux suivants restent possibles. Même règle dans `paper_trading/simulator.py` (un trade redimensionné à 0 contrat
n'est pas journalisé) ; le portefeuille (`paper_trading/portfolio.py`) et le paper-trading en direct l'appliquaient déjà.
(2) Les chiffres du mémoire sont recalculés sur le pack v1.2 ; la v1.0 reste citée en comparaison.
**Effet mesuré (walk-forward, 2 000 000 $).** v1.0 : 60/20 et 250/60 inchangés (référence 0,529) ; 500/120 : 85 → 84 trades,
Sharpe 0,537 → 0,555 ; prix bruts 250/60 : 0,635 → 0,668. v1.2 : 250/60 : 85 → 86 trades, 44,7 % → 45,3 %, Sharpe 0,529 →
0,601, drawdown 6,7 % → 6,4 % ; 500/120 : Sharpe 0,300 → 0,383. Acheter et conserver v1.2 (250/60) : Sharpe 0,702.
**Preuve.** `tests/backtest/test_bougie_entree.py` (+2), `paper_trading/test_paper_trading.py` (+1) ; deux tests qui
reposaient sans le dire sur des positions de 0 contrat reçoivent un capital suffisant (`test_walk_forward.py`,
`test_perte_globale.py`) ; suite complète : 565 tests réussis, couverture 99,62 %.

## D-041 — Contrat « Signal quantitatif » v1.2.0 : protocole et date du taux de réussite (R1, IA1, IA4)
*2026-10-27 (UTC+3), Piste Quant, à la demande de la Piste IA (réponse du 2026-10-27). À valider avec la Piste IA au gel
du 28/10.*
**Décision.** `SignalQuantitatif` gagne deux champs facultatifs : `protocole_backtest`, résumé texte **dérivé** de
`validation.protocole` par un validateur du schéma (jamais saisi à part), et `date_calcul_taux_reussite`, datée à la chauffe
du service et conservée tant que le taux est réutilisé (`POST /bougie`). Version **1.2.0** et non 1.1.1 : ajout compatible =
version mineure (SemVer, règle aussi retenue par la Piste IA). `services/quant_engine.py` reçoit le champ dérivé ; la date
n'y est pas renseignée (pas de chauffe dans ce chemin).
**Précision apportée à la Piste IA (R2).** D8 ne lit pas `GET /risque/{id}/position` : il appelle la même fonction
(`calculer_risque`) à l'exécution, sur l'Open de la bougie d'après et le capital courant.
**Preuve.** `tests/test_contrat_signal_v1_1.py` (+4) ; exemples réels hors Git (`docs/references/exemples_signal_quantitatif_v1.2.0/`).

## D-042 — Stockage PostgreSQL de l'historique Quant
*2026-10-27 (UTC+3). Demande de M. V. RASOARINIRINA (choix « PostgreSQL »). Décidé par raisonnement — à présenter à
l'encadreur.*
**Décision.** `stockage/` (SQLAlchemy Core) enregistre les backtests et leurs trades, les signaux publiés, les événements de
paper-trading et les évaluations du modèle. Il y a cinq tables (`docs/schema_stockage_postgresql.sql`) : les mêmes servent à
PostgreSQL 16 en exploitation (`docker compose up -d base-quant`) et à SQLite en mémoire dans les tests. Le stockage
s'active avec `DINIKA_DATABASE_URL` ; sans cette variable, le service fonctionne comme avant et les routes
`/historique/*` répondent 503.
**Règles.** Une écriture qui échoue est journalisée (`stockage_erreur`) sans interrompre le calcul. Le journal D8 en fichier
reste la référence (D-037) : la base en reçoit une copie via un observateur, jamais pendant la relecture au démarrage. Le
stockage ne modifie aucun résultat quantitatif.
**Pourquoi PostgreSQL et non Firebase.** Les données sont relationnelles (backtest → trades) et doivent être interrogeables
en SQL. Le déploiement est local, avec Docker, sans service externe ni clé. Rien ne quitte la machine (licence DA6).
**Preuve.** `tests/test_stockage.py` (8 tests) ; essai réel sur PostgreSQL du 2026-10-27 : 1 backtest, 86 trades, 1 signal,
1 événement et 3 évaluations comptés avec `psql`.

## D-043 — Filtre d'apprentissage automatique des signaux, évalué en walk-forward
*2026-10-27 (UTC+3). Demande de M. V. RASOARINIRINA (choix « Modèle d'apprentissage »). Décidé par raisonnement — à
présenter à l'encadreur.*
**Décision.** `ml/filtre_signal.py` est un filtre facultatif qui garde ou écarte chaque signal de la règle D3 :
- caractéristiques connues à la clôture : RSI-14, ATR en %, écart à la SMA-20, histogramme MACD, rendement sur 5 jours ;
- étiquette « gagnant » selon les règles de sortie de `prix_de_sortie` ;
- modèles : régression logistique et gradient boosting (scikit-learn, `random_state=0`) ;
- apprentissage avant chaque fenêtre TEST, sur les seuls signaux dont l'issue était connue avant son début ;
- au moins 30 exemples, sinon la fenêtre garde la règle seule ; seuil de 0,5.
Le filtre passe par `walk_forward_backtest_detaille(..., filtre_signaux=...)`. La règle, les coûts et le risque sont
inchangés. Le filtre n'est pas branché sur le Signal publié.
**Résultat (pack v1.2, 250/60, `docs/evaluation_ml_ES_v1.2.md`).**

| Variante | AUC | Trades | Sharpe |
|---|---:|---:|---:|
| Règle seule | — | 86 | 0,601 |
| Régression logistique | 0,458 | 40 | 0,367 |
| Gradient boosting | 0,470 | 55 | 0,669 |

Les deux AUC sont inférieures à 0,5 : les modèles ne reconnaissent pas les gagnants. Le Sharpe plus élevé du gradient
boosting vient du chemin différent des trades, pas d'une prédiction. **Conclusion : on ne garde pas le filtre pour le
signal.** C'est un résultat négatif honnête, présenté comme tel.
**Preuve.** `tests/ml/test_filtre_signal.py` (10 tests, dont « couper l'avenir ne change aucune décision passée » et le
déterminisme) ; `tests/scripts/test_evaluation_ml.py` (4 tests).

## D-044 — Panneau Quant en React (Streamlit gardé en secours)
*2026-10-27 (UTC+3). Demande de M. V. RASOARINIRINA (choix « Panneau Quant en React »). Streamlit (D7) reste disponible
tant que les autres pistes n'ont pas validé le changement (C3).*
**Décision.** `frontend/` contient une interface React 18, Vite 5 et Recharts, qui lit uniquement l'API Quant. Elle a six
onglets : risque et signal, indicateurs, backtest, paper-trading, modèle d'apprentissage et historique PostgreSQL. Le
bandeau d'avertissement est permanent. Une valeur absente est affichée « non disponible » et n'est jamais remplacée par 0.
Côté API, la décision ajoute deux éléments : le CORS limité à `DINIKA_CORS_ORIGINES` (par défaut `http://localhost:5173`)
et la route `GET /bougies/{id}?horizon=250`.
**Preuve.** 6 tests Vitest ; `npm run build` réussi ; captures dans Chrome sans interface sur l'API réelle.

## D-045 — Distance du stop arrondie au tick du contrat
*2026-10-27 (UTC+3). Demande de M. V. RASOARINIRINA (« commencer par la Priorité 1 »). Décidé par raisonnement — à
présenter à l'encadreur. Reprend le point (d) laissé ouvert dans D-021.*
**Constat.** Les stops étaient arrondis au centime. Le signal du 13/09/2026 proposait un stop à 7461,39, qui n'est pas
un prix négociable sur ES (tick de 0,25 point, soit 12,50 $ par contrat). La configuration ne contenait pas le tick.
**Décision.** `InstrumentConfig.taille_tick` est ajouté : ES 0,25 et GOLD 0,10 (GOLD reste synthétique).
`calculer_niveaux` arrondit la **distance** du stop au nombre entier de ticks supérieur, et celle du take-profit au tick
le plus proche. La taille de position est calculée sur cette distance arrondie : le risque par contrat n'est jamais
sous-estimé et la limite de 1 % reste respectée.
**Pourquoi la distance et non le prix.** La série continue est ajustée en arrière : seuls 1,7 % des prix historiques
du pack tombent sur le tick, alors que les prix du contrat en cours y tombent. Arrondir la distance garde un nombre
entier de ticks partout, et un prix d'entrée sur le tick donne des niveaux sur le tick.
**Effet mesuré (2 000 000 $) :**
- signal actuel : stop 7461,39 → 7461,25, take-profit 7923,73 → 7924,00 ;
- pack v1.2, 250/60 : 86 trades, 45,3 %, drawdown 6,4 % inchangés ; Sharpe 0,601 → 0,602 ;
- v1.2 60/20 : 0,396 → 0,397 ; v1.2 500/120 : 0,383 → 0,385 ;
- pack v1.0, 250/60 : 0,529 → 0,533 ; v1.0 500/120 : 0,555 → 0,541 ;
- filtre d'apprentissage : AUC inchangées.
**Preuve.**
- `tests/risk/test_exposition_stops.py` (+4) ;
- valeur de référence mise à jour dans `test_reference_pack_es.py` et `test_filtre_signal.py` ;
- plafond du test `test_exposition_deja_engagee_augmente_avec_une_position_ouverte` ajusté de 29 à 27 (la position
  GOLD passe de 8,64 M$ à 7,92 M$) ;
- rapports v1.0 et v1.2 régénérés.

## D-046 — L'interface lit les instruments et leurs paramètres dans la configuration (`GET /instruments`)
*2026-10-27 (UTC+3). Demande de M. V. RASOARINIRINA : rendre l'interface cohérente avec le code.*
**Constat.** L'interface React écrivait en dur ES, son libellé, le protocole 250/60 et le capital de 2 000 000 $.
**Décision.** `GET /instruments` renvoie pour chaque instrument :
- le libellé et l'origine des données ;
- `disponible` : vrai pour des données réelles, ou pour des données synthétiques autorisées (D-025) ;
- le multiplicateur, le tick, la commission et le capital par défaut ;
- les règles de risque et le protocole de référence (`ParametresSignalQuantitatif`).

L'interface s'appuie sur cette route : le sélecteur affiche GOLD désactivé (« non autorisé »), le backtest est
prérempli avec le protocole et le capital de l'instrument, et le panneau risque présente le contrat et ses règles. Le
champ `InstrumentConfig.libelle` est purement descriptif.
**Preuve.** `tests/test_api_routes_offre.py` (+2) ; `frontend/src/test/App.test.jsx` (+3, soit 9 tests Vitest).

## D-047 — Campagne D8 hors-échantillon exposée par l'API et enregistrée en base ; commission appliquée
*2026-10-30 (UTC+3). Demande de M. V. RASOARINIRINA : finaliser le backend, PostgreSQL, l'API et l'interface D7/D8 sans attendre les autres pistes. Décidé par raisonnement — à présenter à l'encadreur.*
**Constat.** Le pack est gelé : aucune nouvelle bougie n'arrive, donc un ordre du paper-trading en direct ne s'exécute jamais. De plus, `_construire_journal` ne déduisait pas la commission (D-031), contrairement à D3 et au portefeuille.
**Décision.** `GET /simulation/hors-echantillon/{id}?taille=250` rejoue D8 sur les bougies les plus récentes, avec calibration sur la seule zone de validation ; résultat en cache et copié dans la table `campagnes_simulation`. La commission est déduite. Les trades de campagne portent leur motif de sortie, leur stop et leur take-profit (champs ajoutés, règle inchangée).
**Effet mesuré (pack v1.2, 250 bougies).** Capital final 2 025 450,23 $ → 2 025 440 $ (2 trades d'un contrat, soit 10 $) ; 1,27 %, drawdown 0,56 %, k = 3,0. Deux trades ne permettent aucune conclusion statistique.
**Preuve.** `tests/test_finalisation_d7_d8.py`.

## D-048 — D8 lit le Signal fusionné v1.0.0, avec mode dégradé « technique seule »
*2026-10-30 (UTC+3). Source : réponse de la Piste IA du 2026-10-27 (IA7 à IA10). Contrat et seuils à valider (gel prévu le 30/10).*
**Décision.** `contracts/schemas.py` reprend le contrat. `paper_trading/signal_fusionne.py` lit `GET {PISTE_IA_API_URL}/signaux/{id}`. Réponse 404 : « attendre ». Service absent, en panne ou réponse invalide : décision « technique seule » (étapes 2 et 3 de la règle), sans sentiment. `POST /simulation/decision-fusionnee/{id}` trace la décision, avec `signal_id`, `mode_fusion` et `conviction` ; source « quant » en mode dégradé, « fusion » en mode complet.
**Limite.** Testé contre un service simulé (respx) : le vrai service de la Piste IA n'a pas été essayé. Non vérifié.

## D-049 — La base PostgreSQL ne bloque plus aucun calcul ; journal D8 rattrapé ; sauvegarde testée
*2026-10-30 (UTC+3).*
**Constat (reproduit).** Base configurée mais arrêtée : `/signal/ES` et `/simulation/performance` répondaient 500, car `create_all` à l'ouverture n'était pas protégé.
**Décision.** `_obtenir_depot` trace l'échec (`stockage_erreur`) et réessaie après 30 s ; délai de connexion de 2 s ; lectures en panne → 503 ; `/health` publie `stockage` (`ok`, `desactive`, `injoignable`). La copie du journal D8 devient idempotente (`synchroniser_evenements`) et rattrape ce qui a été écrit pendant une panne. Ajouts : `GET /historique/campagnes/{id}`, `GET /historique/resume`, `scripts/sauvegarder_base.cmd`, `scripts/restaurer_base.cmd`, `tests/test_stockage_postgresql.py` (schéma temporaire, actif en CI).
**Preuve.** Après correction : 200 avec base arrêtée. Sauvegarde puis restauration dans une base séparée : 4 backtests, 344 trades, 3 signaux, à l'identique.

## D-050 — Tableau de bord D7, interface de démonstration et déploiement
*2026-10-30 (UTC+3). Demandes de M. V. RASOARINIRINA : finaliser D7/D8, puis rendre le frontend démontrable et présentable.*
**Décision.** `GET /dashboard/{id}` rassemble marché, risque, alertes, décision et simulation. L'interface React gagne un onglet Démonstration (6 étapes de D1 à D8, valeurs du moteur), le Tableau de bord à trois panneaux, un rejeu de campagne bougie par bougie, le calcul détaillé de la taille (route `/risque/{id}/position`), un schéma du walk-forward, la comparaison des trois protocoles, le thème clair et sombre, l'export CSV du journal et un lien direct par onglet. Docker : service `interface-quant` (port 8080) et pack v1.2 monté en lecture seule ; `lancer.cmd` ; CI étendue à l'interface et à PostgreSQL. L'alerte « peu de trades » précise désormais la fenêtre de 1 000 bougies.
**Limites.** Actualisation par interrogation périodique (30 s) : WebSocket non livré, faute de la dépendance. Le choix de React diffère de la proposition Streamlit de la Piste IA (C3, à valider). Page commune avec les panneaux Data et IA non assemblée.

## D-051 — Flux temps réel de la Piste Data : moniteur séparé du signal, refus des barres d'une autre unité de temps
*2026-11-06 (UTC+3). Source : paquet `DocDonneesReels` de la Piste Data (v1.0, 06/11/2026, API Data 2.6.0). Décidé par raisonnement, à présenter à l'encadreur.*
**Constat.** Le paquet livre 3 597 vraies barres ES d'une seconde (21/10/2026, 13:30 à 14:30 UTC, `source = databento_replay`), un simulateur du flux `/stream/ES` et le contrat du flux (snapshot, bars, revision, alert, heartbeat, error). `POST /bougie/{id}` acceptait n'importe quel `timeframe` : une barre d'une seconde serait entrée dans l'état journalier des indicateurs et aurait pu exécuter un ordre D8 à son Open. Le relais `data/flux_bougies.py` ignorait les messages `alert` et ne savait pas transmettre la clé du port 8001.
**Décision.** (1) `POST /bougie/{id}` refuse (422) une bougie dont l'unité de temps diffère de celle qui a chauffé l'état. (2) `data/moniteur_flux.py` : moniteur de surveillance au contrat du flux, avec dédoublonnage sur (`timestamp`, `contract_instrument_id`), tri, barres en retard écartées des indicateurs (D-026), révisions tracées mais non appliquées, signaux suspendus sur une alerte `silence` ou après 15 s sans barre, et provenance affichée (`databento_replay` n'est jamais présenté comme des cotations en direct). Les indicateurs D2 (`mettre_a_jour`) sont calculés sur un état séparé : aucune décision ni aucun ordre. (3) Routes `POST /flux/{id}/demarrer`, `POST /flux/{id}/arreter`, `GET /flux/{id}/etat`. Adresse `PISTE_DATA_WS_URL`, clé `PISTE_DATA_API_KEY`, jamais journalisée ni renvoyée. (4) Onglet React « Flux temps réel » (rafraîchissement chaque seconde). (5) Relais : messages `alert` journalisés, clé transmise. (6) `DocDonneesReels/` ajouté à `.gitignore` (licence Databento, ADR-003).
**Preuve.** `tests/test_moniteur_flux.py` (16), `frontend/src/test/FluxTempsReel.test.jsx` (3). Essai réel du 06/11 avec le simulateur du paquet (×20) : 1 184 barres reçues (300 à l'ouverture), 0 doublon, 0 hors contrat, 0 reconnexion ; barre 1s refusée par `/bougie/ES` (422).
**Limites.** Les barres sont un rejeu de données passées, pas un flux en direct (non souscrit). Les révisions et les alertes n'ont été testées que sur des messages injectés : le simulateur n'en envoie pas, et le dossier `exemples_messages/` cité par le manifeste du paquet est absent. Les périodes D2 (réglées sur le journalier) sont appliquées telles quelles aux barres d'une seconde, pour de la surveillance seulement. L'API réelle de la Piste Data (ports 8010 et 8001) n'a pas été essayée.
