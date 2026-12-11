# Bilan du MVP — COQORIKO V1.0 → V1.1

*Mis à jour le 9 décembre 2026 (V1.1). Tous les chiffres ci-dessous ont été mesurés ; leur nature
(corpus de test, corpus synthétique, index réel) est indiquée à chaque fois.*

## 1. En une phrase
La chaîne complète **URL découverte → exploration → extraction → nettoyage → dédoublonnage →
indexation → recherche → classement → affichage** fonctionne. Elle est couverte par des tests
automatisés sur SQLite et sur PostgreSQL, et elle a produit un **premier index réel de 1 088 pages**
publiques françaises (fr.wikipedia.org, insee.fr, culture.gouv.fr), seuls sites que l'environnement
de développement autorisait. Ce premier contact avec le web réel a révélé **dix-sept défauts** invisibles
sur le corpus de test ; tous sont corrigés et couverts par un test (§ 5 bis).

## 2. Fonctionnalités opérationnelles (testées)

| Domaine | Fonctionnalités |
|---|---|
| Robot | robots.txt RFC 9309, sitemaps (relatifs, index), politesse/crawl-delay, bande passante, canonical, redirections 301, noindex/nofollow/nosnippet, 404/410 → suppression, recrawl adaptatif + requêtes conditionnelles, pièges, reprise après interruption, SSRF (y compris DNS rebinding), favicons |
| Index | Index inversé natif SQLite/PostgreSQL, 5 champs, doublons exacts (SHA-256) et quasi-doublons (SimHash) avec choix du représentant |
| Classement | BM25F + 10 signaux, autorité par graphe de liens, anti-spam, diversité par domaine, poids modifiables dans la console, explication par résultat |
| Requêtes | 8 opérateurs, correction orthographique, synonymes, autocomplétion, intention, recherches associées, filtres langue/date, tri par date |
| Interface | Accueil conforme à la maquette, résultats, Images/Vidéos/Actualités (bêta), assistant, 10 pages institutionnelles, thèmes clair/sombre, FR/EN, mobile, accessibilité clavier/ARIA, OpenSearch |
| AI | Extraits sourcés et cités (aucune génération) ; génératif local via llama.cpp, citations vérifiées, anti-injection |
| Console | Connexion + MFA TOTP, 3 rôles, métriques réelles (base, /proc, agrégats horaires), pilotage robot, domaines, file, documents, classement + évaluation, signalements, déréférencement, journaux, utilisateurs, sauvegardes |
| Shield | Voir [SECURITY.md](../SECURITY.md) |
| Exploitation | CLI, scripts d'installation, Podman, Nginx sans IP, systemd, sauvegarde/restauration `pg_dump` |

## 3. Fonctionnalités incomplètes ou absentes

| Élément | État réel |
|---|---|
| Index du web réel | **1 088 pages** sur 3 sites seulement — volume de démonstration, pas un moteur généraliste |
| Maps, Shopping, Knowledge | Non construits ; affichés « Bientôt » dans l'interface |
| Recherche sémantique (vecteurs) | Non construite (le classement est lexical + signaux) |
| Racinisation | Pluriels + variantes de la même famille ajoutées à la requête (« compost » → « compostage ») ; pas de racinisation complète |
| Meilisearch | Adaptateur écrit, **jamais exécuté** |
| IA générative | Testée contre un faux serveur compatible ; **aucun vrai modèle Mistral exécuté** |
| Webmaster | Proposition d'URL uniquement (pas de vérification de propriété ni de statistiques par site) |
| Valkey | Non utilisé (limitation de débit en mémoire, un seul processus) |
| Podman / systemd / Nginx | Fichiers fournis, **non exécutés** ici (pas de démon de conteneurs) |
| Pages légales | Rédigées, champs éditeur/hébergeur « à compléter », **non validées juridiquement** |
| Licence du code | À choisir par le porteur |

## 4. Tests réalisés

| Suite | Résultat |
|---|---|
| `pytest` sur SQLite (unitaires, pipeline complet, API, IA, pertinence, proxy, migrations) | **88/88 réussis** |
| Même suite sur **PostgreSQL 16** | **88/88 réussis** (après correction d'un bug réel : `%` littéral dans le SQL) |
| Test navigateur Playwright (`frontend/tests/e2e.mjs`) | **10/10 étapes** dont « aucune requête vers un hôte tiers » |
| Sauvegarde `pg_dump` → restauration dans une base vierge | 23 documents restaurés sur 23 |
| Typage `vue-tsc` + build Vite | OK (JS principal 44 Ko gzip) |
| Revue visuelle (captures desktop/mobile, clair/sombre) | Défauts corrigés : langue par défaut, double anneau de focus, extraits, recherches associées, favicons manquants |

Le test du pipeline explore réellement deux **sites fictifs** servis en local et vérifie : page
interdite par robots.txt jamais demandée, page orpheline trouvée par le sitemap, noindex respecté,
canonical et redirection résolues, copie dédoublonnée, page de spam déclassée, piège calendrier
arrêté, page devenue 404 retirée au recrawl, reprise après interruption, métriques de la console
égales aux comptes en base.

## 5. Nombre réel de pages indexées
- **Web réel : 1 088 pages** (fr.wikipedia.org 446, www.culture.gouv.fr 360, www.insee.fr 282), explorées
  le 9 décembre 2026 en 23 min, 1 469 requêtes, robots.txt respecté (45 pages refusées), 45 `noindex`.
  **1 084 pages** depuis le retrait de trois variantes `?limit=` et d'une page de recherche interne (§ 5 bis n° 13).
  Cinq autres sites autorisés n'ont rien donné, sans contournement : 403 au robot (education.gouv.fr,
  economie.gouv.fr), robots.txt injoignable (data.gouv.fr), redirection hors liste (service-public.fr),
  accueil `noindex` (vie-publique.fr). Détails : [BENCHMARK.md § 3](BENCHMARK.md).
- Corpus de test : **23 documents** sur 2 sites fictifs (25 URL explorées ; 1 refusée par robots.txt,
  1 doublon, 1 canonicalisée, 1 redirection, 3 retirées : noindex/404).
- Test de charge : jusqu'à 50 000 documents **synthétiques** (texte aléatoire) pour mesurer la latence.

## 5 bis. Défauts révélés par le web réel (tous corrigés, avec test de non-régression)

| # | Défaut | Effet constaté | Correction |
|---|---|---|---|
| 1 | Plafond de pages par domaine vérifié après le lot | Un sitemap INSEE a mis 42 000 URL en file malgré un plafond de 500 | Compté URL par URL |
| 2 | Politesse par créneau horaire seulement | Jusqu'à 5 requêtes simultanées sur un même hôte quand une réponse dépassait le délai | Une seule requête en cours par hôte |
| 3 | « cialis » sans frontière de mot | 328 pages sur 640 pénalisées comme spam (« commer**cialis**er », « spé**cialis**é ») | Frontières de mots |
| 4 | Diversité lexicale, nombres et nom du site comptés comme bourrage | Pages statistiques et longues pages pénalisées | Fenêtre fixe, nombres et nom d'hôte exclus |
| 5 | Classe CSS `full-layout--no-banner` prise pour une bannière | **41 % des pages de culture.gouv.fr indexées sans texte** | Modificateurs BEM ignorés + garde-fou |
| 6 | Mots composés | « plateforme » ne trouvait pas « plate-forme » | Forme soudée indexée ; `coqoriko reindex` |
| 7 | Ressources linguistiques reconstruites pendant une requête | Pic de 4 s toutes les 5 minutes | Reconstruction en arrière-plan, construite au démarrage |
| 8 | Étape 2 et extraits sur des articles de 50 000 caractères | 0,8 à 1,3 s par requête sur 425 pages | Analyse bornée, un seul passage, préfiltre ; P95 ≈ 280 ms |
| 9 | Mots interrogatifs obligatoires, appels de note, dates de création | « Quel est le taux de chômage » sans réponse ; « [1],[Note 1] » dans les extraits ; article daté de 2005 | Mots vides, nettoyage, date de modification |
| 10 | Règle « ferme de liens » comptant les menus du site | 30 % des pages signalées comme suspectes, dont des publications officielles | Liens externes seulement, plancher de 30 ; 10 pages restent signalées |
| 11 | Expression exacte et composés | « plateforme ouverte du patrimoine » ne reconnaissait pas « plate-forme ouverte du patrimoine » | Mots en deux parties soudés pour l'expression et la proximité |
| 12 | Titre : « Seconde République (Espagne) » valait « République » | « république » ne plaçait pas l'article République en tête | Précision du titre (part du titre couverte par la requête) |
| 13 | Paramètres d'affichage et moteur interne | `/actualites?limit=9`, `?limit=30`, `?limit=60` indexées en plus de `/actualites` ; page `/recherche?…` indexée | `limit`, `sort`, `per_page`… retirés des URL ; `/recherche?…` écartée |
| 14 | `coqoriko remove` après changement de normalisation | Retirer `…?limit=30` supprimait `/actualites` (sa forme normalisée) | L'URL exacte est cherchée d'abord |
| 15 | Plafond de pages par site mal compté | Les liens de menu, répétés sur chaque page, étaient recomptés ; les URL refusées par robots.txt ou redirigées consommaient le quota, et les liens découverts au-delà du plafond étaient perdus : « 25 pages par site » donnait 8 à 12 pages | URL nouvelles seules comptées ; places rendues (robots.txt, redirection, doublon, erreur, `noindex`) ; liens excédentaires gardés en réserve (4 × le plafond) |
| 16 | Ordre d'exploration | Sur Wikipédia, le quota se remplissait de pages d'aide et de communauté (liens de menu en tête de page) | Liens de gabarit (menus, en-tête, pied, barre latérale) moins prioritaires que ceux du contenu : 3 → 15 articles sur 25 pages |
| 17 | Autorité jamais recalculée avec le robot intégré (`serve --with-crawler`) | Pages explorées par le serveur à autorité nulle | Recalcul toutes les 5 minutes si l'index a changé |

## 6. Performances mesurées
Voir [BENCHMARK.md](BENCHMARK.md).

| Mesure | Corpus | Résultat |
|---|---|---|
| Latence recherche P50 / P95 / P99 | Test (23 docs) | 1,5 / 4,1 / 22 ms |
| Latence recherche P50 / P95 / P99 | **Synthétique 50 000 docs**, SQLite | 62 / **205** / 545 ms |
| Objectif P95 < 300 ms | — | **Atteint jusqu'à 50 000 documents** ; P99 au-delà ; non garanti à plus grande échelle |
| Indexation | Synthétique | 55 documents/s (un cœur, SQLite) |
| Volume | Synthétique | 29 Ko/document (250 mots) |
| Volume | **Réel (1 088 pages)** | ≈ 129 Ko/page après compactage du graphe de liens et des listes inversées (218 Ko avant, −41 %) ; ≈ 130 Go par million de pages (extrapolation) |
| Latence recherche P50 / P95 / P99 | **Réel, 30 requêtes** | 145–195 / 246–346 / ≈ 350 ms (machine de développement partagée, forte variabilité) |
| Exploration réelle | Réel | ≈ 1 page/s par site (politesse 1 s), 645 Mo pour 1 469 requêtes |
| Exploration des sites de test | Test | 25 URL en ≈ 1,5 s (délai de politesse de test 0,05 s) |
| Interface | — | JS principal 44 Ko gzip, aucune ressource tierce |

## 7. Qualité de recherche
- Corpus de test (20 requêtes) : NDCG@10 = 0,99 ; MRR = 1,0 ; rappel@10 = 0,95 — garde anti-régression,
  sans valeur sur le web réel.
- **Index réel, 30 requêtes à élément connu** : NDCG@10 = **0,988** ; MRR = **0,983** ; rappel@10 = **1,0**
  (0,917 / 0,901 / 0,967 avant les corrections du § 5 bis). Jugements préliminaires rédigés par l'équipe
  de développement : ils mesurent la capacité à retrouver une page précise, pas la pertinence générale.
  Les corrections ont été diagnostiquées sur ces mêmes requêtes ; un **jeu de contrôle** de 19 requêtes
  tirées au hasard et rédigées avant toute recherche donne NDCG@10 = **0,974**, MRR = **0,965**,
  rappel@10 = 1,0 (mesure unique, sans réglage). Un **second jeu de contrôle** (20 requêtes) donne en
  première mesure NDCG@10 = **0,762**, MRR = **0,718**, rappel@10 = 0,90 : le premier jeu était plus
  facile. Après corrections du moteur et de trois jugements erronés : 0,957 / 0,947 (non indépendant).
  **Qualité actuelle : entre 0,76 et 0,97 selon le jeu, sur trois sites** (voir BENCHMARK § 3).
- Constat qualitatif : les pages « carrefour » (accueil de Wikipédia, éphémérides, calendriers de
  l'INSEE) remontent encore trop souvent en positions 2 à 5.
- Une mesure significative exige un index de taille réelle et un jeu de jugements indépendant d'au moins 200 requêtes.

## 8. Faiblesses
1. Index réel minuscule (1 088 pages, 3 sites) : la valeur pour un utilisateur reste nulle tant qu'un serveur avec accès Internet n'explore pas largement le web francophone.
2. Classement purement lexical : les reformulations et requêtes conversationnelles seront moins bien servies que par un moteur à vecteurs.
3. Racinisation et détection de langue rudimentaires.
4. Index natif mono-nœud : P95 de 205 ms sur 50 000 documents synthétiques et 250 à 350 ms sur 1 088 longues pages réelles (machine partagée) : l'objectif de 300 ms est à la limite dès maintenant et sera dépassé à plus grande échelle sans moteur dédié.
5. L'extraction du contenu principal est heuristique (pas de modèle de *boilerplate*).
6. Pas de surveillance automatique des vulnérabilités des dépendances.
7. Stockage : ≈ 129 Ko par page après compactage ; listes inversées (54 Mo) et graphe de liens (45 Mo) dominent. Pas encore de compression des listes (codage delta).

## 9. Risques
| Risque | Niveau | Mitigation |
|---|---|---|
| Juridique : droit d'auteur sur les extraits, données personnelles dans les pages, LCEN | Élevé | robots.txt + noindex + nosnippet respectés ; extraits courts ; déréférencement ; **validation juridique avant ouverture** |
| Réputation du robot (charge sur les sites) | Moyen | Politesse stricte, page `/robot`, contact webmaster, ralentissement sur 429/503 |
| Spam et manipulation du classement | Moyen | Détection de spam, autorité par hôte, signalements ; à renforcer avec des données réelles |
| Coût de montée en charge | Moyen | Croissance progressive (voir DEPLOYMENT) |
| Dépendance à quelques mainteneurs open source | Faible | Toutes remplaçables (voir DEPENDENCIES) |
| Attente d'« équivalence Google » | Élevé | Communication honnête : moteur francophone ciblé, pas de comparaison non mesurée |

## 10. Coûts
**0 € dépensé.** Aucun abonnement, serveur, nom de domaine, licence ni API payante. Tous les
composants sont open source. Le premier coût réel sera l'hébergement (≈ 20 €/mois pour un pilote,
voir DEPLOYMENT) — **à décider par le porteur du projet**.

## 11. Prochaines étapes recommandées
0. **Essai gratuit par le porteur** (`python essai.py`, voir [ESSAI_LOCAL.md](ESSAI_LOCAL.md)) : explorer
   ses sites de référence, noter les résultats, transmettre le rapport d'avis pour correction.
1. **Décision du porteur** : choisir un hébergeur (français de préférence) et un nom de domaine — premiers coûts.
2. Crawl de 100 000 pages francophones sur ce serveur, puis mesure réelle (volume, débit, latence).
3. Jeu de jugements de pertinence réel (≥ 200 requêtes) et benchmark comparatif publié avec sa méthode.
4. Racinisation Snowball + recherche hybride lexicale/sémantique locale.
5. Validation juridique des pages légales ; choix de la licence du code.
6. Mise en service de l'IA générative avec un modèle Mistral local, évaluée sur la fidélité aux sources.
