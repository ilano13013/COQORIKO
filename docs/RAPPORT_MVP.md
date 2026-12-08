# Bilan du MVP — COQORIKO V1.0

*Date : 8 décembre 2026. Tous les chiffres ci-dessous ont été mesurés ; leur nature (corpus de
test, corpus synthétique) est indiquée à chaque fois.*

## 1. En une phrase
La chaîne complète **URL découverte → exploration → extraction → nettoyage → dédoublonnage →
indexation → recherche → classement → affichage** fonctionne. Elle est couverte par des tests
automatisés sur SQLite et sur PostgreSQL. Elle n'a **pas encore été exécutée sur le web réel** :
l'environnement de développement bloque l'accès sortant aux sites publics (refus 403 du proxy
réseau, vérifié sur service-public.fr et fr.wikipedia.org).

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
| Index du web réel | **0 page réelle** — bloqué par le réseau de l'environnement de développement |
| Maps, Shopping, Knowledge | Non construits ; affichés « Bientôt » dans l'interface |
| Recherche sémantique (vecteurs) | Non construite (le classement est lexical + signaux) |
| Racinisation | Pluriels seulement (« compost » ≠ « compostage ») |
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
| `pytest` sur SQLite (unitaires, pipeline complet, API, IA, pertinence) | **65/65 réussis** |
| Même suite sur **PostgreSQL 16** | **65/65 réussis** (après correction d'un bug réel : `%` littéral dans le SQL) |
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
- **Web réel : 0.**
- Corpus de test : **23 documents** sur 2 sites fictifs (25 URL explorées ; 1 refusée par robots.txt,
  1 doublon, 1 canonicalisée, 1 redirection, 3 retirées : noindex/404).
- Test de charge : jusqu'à 50 000 documents **synthétiques** (texte aléatoire) pour mesurer la latence.

## 6. Performances mesurées
Voir [BENCHMARK.md](BENCHMARK.md).

| Mesure | Corpus | Résultat |
|---|---|---|
| Latence recherche P50 / P95 / P99 | Test (23 docs) | 1,5 / 4,1 / 22 ms |
| Latence recherche P50 / P95 / P99 | **Synthétique 50 000 docs**, SQLite | 62 / **205** / 545 ms |
| Objectif P95 < 300 ms | — | **Atteint jusqu'à 50 000 documents** ; P99 au-delà ; non garanti à plus grande échelle |
| Indexation | Synthétique | 55 documents/s (un cœur, SQLite) |
| Volume | Synthétique | 29 Ko/document (250 mots) ; ≈ 60–100 Go par million de pages réelles (projection) |
| Exploration des sites de test | Test | 25 URL en ≈ 1,5 s (délai de politesse de test 0,05 s) |
| Interface | — | JS principal 44 Ko gzip, aucune ressource tierce |

## 7. Qualité de recherche
Sur le corpus de test (20 requêtes jugées) : NDCG@10 = 0,99 ; MRR = 1,0 ; rappel@10 = 0,95.
**Ces chiffres ne disent rien de la qualité sur le web réel** : le corpus est petit et a été écrit
en même temps que l'algorithme. Ils servent de garde anti-régression. Une mesure significative
exige un index réel et un jeu de jugements indépendant d'au moins 200 requêtes.

## 8. Faiblesses
1. Aucun index réel : la valeur pour un utilisateur est nulle tant que le robot n'a pas tourné sur le web.
2. Classement purement lexical : les reformulations et requêtes conversationnelles seront moins bien servies que par un moteur à vecteurs.
3. Racinisation et détection de langue rudimentaires.
4. Index natif mono-nœud : P95 mesuré à 205 ms pour 50 000 documents ; l'objectif de 300 ms sera probablement dépassé entre 100 000 et 500 000 pages sans cache ni moteur dédié.
5. L'extraction du contenu principal est heuristique (pas de modèle de *boilerplate*).
6. Pas de surveillance automatique des vulnérabilités des dépendances.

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
1. **Décision du porteur** : choisir un hébergeur (français de préférence) et un nom de domaine — premiers coûts.
2. Premier crawl réel de 100 000 pages francophones à partir de graines publiques, puis mesure réelle (volume, débit, latence).
3. Jeu de jugements de pertinence réel (≥ 200 requêtes) et benchmark comparatif publié avec sa méthode.
4. Racinisation Snowball + recherche hybride lexicale/sémantique locale.
5. Validation juridique des pages légales ; choix de la licence du code.
6. Mise en service de l'IA générative avec un modèle Mistral local, évaluée sur la fidélité aux sources.
