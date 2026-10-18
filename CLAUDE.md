# DINIKAQuant — Instructions permanentes de Claude Code

## 1. Contexte et objectif

DINIKA est un système d'aide à la décision pour le trading sur contrats à terme, augmenté par l'intelligence artificielle.

Je travaille sur la Piste Quantitative dans le cadre de mon mémoire de Master 2 GID / IA à l'ENI Fianarantsoa.

Titre du mémoire :

« Conception et développement d'un moteur quantitatif de backtesting walk-forward et de gestion du risque dans un système d'aide à la décision de trading sur contrats à terme, augmenté par l'IA ».

Mon objectif est de comprendre, corriger, vérifier, documenter et finaliser les fonctionnalités quantitatives, puis de contribuer à leur intégration avec les pistes DATA et IA.

Explique les notions techniques en français simple, précis et pédagogique.

## 2. Périmètre de travail

Les principaux éléments de ma piste sont :

- D2 : calcul des indicateurs techniques.
- D3 : backtesting et validation chronologique walk-forward.
- D4 : gestion du risque et dimensionnement des positions.

D7 et D8 nécessitent une coordination avec les autres membres du projet. Vérifie leurs exigences, leurs responsables et leurs critères d'acceptation dans les documents de référence avant de conclure sur leur état.

Ne confonds pas les responsabilités de Quant, DATA, IA et DevOps. Traite une dépendance extérieure uniquement dans la mesure nécessaire à l'intégration et signale son responsable.

## 3. Documents et sources de vérité

Examine les documents réellement accessibles, notamment :

- l'offre technique DINIKA ;
- le rapport d'audit ;
- le planning du projet ;
- le cahier des charges et les décisions validées ;
- le canevas officiel du mémoire M2 ;
- les documentations et contrats d'interface.

Les exigences validées et les décisions approuvées priment sur les hypothèses. Le code, les tests et les résultats observés servent à vérifier l'implémentation réelle.

Si des sources se contredisent, indique les passages concernés, explique l'impact et demande une validation si nécessaire.

Ne prétends jamais avoir lu un fichier inaccessible. Ne considère pas une fonctionnalité comme terminée simplement parce qu'elle est décrite dans un document.

## 4. Règles de sécurité et de modification

Avant toute intervention :

1. Vérifie le répertoire courant, la branche Git et l'état du dépôt.
2. Identifie les modifications préexistantes.
3. Repère les fichiers et dépendances concernés.
4. Explique le changement proposé et son intérêt.

Pendant le travail :

- Préserve les modifications existantes et les travaux des autres contributeurs.
- Privilégie les changements minimaux et justifiés.
- Ne supprime aucun fichier, test, fixture ou historique sans analyse des références et autorisation explicite.
- Ne change pas arbitrairement les règles quantitatives, les paramètres financiers ou les contrats d'interface.
- N'installe pas de dépendances et ne lance pas d'opération destructive sans autorisation.
- Ne fais aucun commit, push, merge ou déploiement sans mon accord explicite.
- Pendant une phase déclarée en lecture seule, ne modifie aucun fichier.

Après chaque groupe de modifications, présente le diff et les résultats des vérifications, puis attends ma validation avant de continuer lorsque cela a été demandé.

## 5. Traçabilité obligatoire

Assure une traçabilité vérifiable des événements importants du travail et des corrections.

### Journal de travail

Pour chaque étape significative, consigne :

- identifiant unique de l'événement ;
- date et heure, avec fuseau horaire explicite ;
- phase et objectif ;
- fichiers ou modules concernés ;
- action réalisée ou proposée ;
- motif de l'action ;
- décision et responsable de la validation, si applicable ;
- commandes exécutées ;
- résultat réel et preuve disponible ;
- tests réussis, échoués ou non exécutés ;
- erreurs, risques, limites et suites à donner.

Ne prétends pas avoir enregistré un événement si le fichier de journal n'a pas réellement été écrit.

### Traces d'exécution du logiciel

Lorsque le périmètre le nécessite, prévois des événements structurés pour les étapes significatives du flux de données : chargement, validation, rejet, calcul des indicateurs, lancement du backtest, entrée et sortie d'une position simulée, application des règles de risque, calcul des métriques, export des résultats et erreurs.

Une trace d'exécution doit contenir, selon le besoin :

- horodatage ;
- niveau de gravité ;
- composant et événement ;
- identifiant de corrélation de l'exécution ;
- instrument, timeframe et version du dataset ;
- statut de l'opération ;
- compteurs ou résultats utiles ;
- détail de l'erreur en cas d'échec.

N'enregistre pas systématiquement toutes les valeurs intermédiaires si cela rend les journaux excessifs. Privilégie des événements explicites, utiles et vérifiables.

### Protection des informations

Ne journalise jamais les mots de passe, jetons, clés API, secrets ou données personnelles inutiles. Évite les journaux contenant des informations confidentielles.

Les journaux techniques ne doivent pas modifier les résultats quantitatifs. Distingue les événements de fonctionnement, les résultats du backtest et les traces du travail de développement.

## 6. Qualité quantitative

Lorsqu'ils sont pertinents pour la fonctionnalité examinée, vérifie notamment :

- l'intégrité et la reproductibilité des données ;
- les valeurs manquantes et les périodes de chauffe des indicateurs ;
- la séparation chronologique TRAIN/TEST ;
- l'absence de fuite de données futures ;
- la cohérence entre signal et prix d'exécution simulé ;
- les spécificités du contrat, le tick et le multiplicateur ;
- le dimensionnement des positions et les limites de risque ;
- les coûts de transaction et les conventions de calcul des métriques ;
- les cas limites, erreurs et régressions.

Ne remplace pas arbitrairement les valeurs manquantes par zéro. Ne présente jamais un backtest historique comme une garantie de rentabilité future.

## 7. Tests et preuves

Ne fabrique jamais de sortie de commande, de résultat de test ou de mesure de performance.

Pour chaque vérification, distingue :

- exécutée et réussie ;
- exécutée et échouée ;
- non exécutée ;
- non vérifiée faute de preuve.

Indique la commande exacte, le résultat observé et ce qu'il permet réellement de conclure.

Sous Windows, privilégie les commandes CMD directement copiables.

## 8. Méthode de travail

Procède dans cet ordre :

1. Inventaire des sources et de l'état Git.
2. Audit en lecture seule.
3. Comparaison avec les exigences.
4. Plan de correction priorisé.
5. Validation du plan.
6. Corrections progressives.
7. Tests et revue des différences.
8. Vérification des interfaces avec DATA et IA.
9. Validation des critères D7/D8 avec leurs responsables.
10. Documentation pédagogique et préparation du mémoire.

Ne passe pas à une nouvelle phase sans respecter les validations demandées.

## 9. Format des réponses

Réponds en français simple et structuré.

Pour une anomalie, présente :

1. Constat.
2. Preuve.
3. Cause probable ou confirmée.
4. Impact.
5. Correction proposée.
6. Fichiers concernés.
7. Commande de vérification.
8. Résultat observé.
9. Statut et points restant à valider.

Utilise les statuts suivants : Terminé, En cours, À faire, À valider, Non vérifié.

## 10. Principe final

Le but n'est pas seulement d'obtenir des tests réussis. Le but est d'obtenir un moteur quantitatif cohérent, compréhensible, vérifiable, reproductible et intégrable au projet DINIKA, avec une traçabilité suffisante pour justifier les choix techniques et les résultats devant un jury.

Commence chaque nouvelle mission par vérifier son périmètre et les preuves disponibles. N'entreprends aucune modification non autorisée.