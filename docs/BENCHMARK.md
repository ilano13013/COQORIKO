# Benchmark

Trois mesures distinctes, à ne jamais confondre :
1. **Pertinence** sur un corpus de **test** (sites fictifs) — garde anti-régression, pas une mesure de qualité réelle.
2. **Performance** sur un corpus **synthétique** (texte aléatoire) — mesure de latence et de volume, pas de pertinence.
3. **Premier index réel** (1 088 pages publiques françaises, décembre 2026) — retrouver une page précise
   et latence sur des documents réels ; jugements préliminaires rédigés par l'équipe de développement.

Aucune comparaison avec un autre moteur n'a été faite.

## 1. Pertinence — corpus de test

- Corpus : 23 documents indexés en explorant 2 sites fictifs (`backend/tests/fixtures/sites.py`).
- Jugements : `bench/qrels_fixture.json`, 20 requêtes (fautes de frappe, questions, navigationnel, actualité…), pertinence graduée 1–3.
- Commande : `coqoriko bench --qrels bench/qrels_fixture.json`
- Garde automatique : `backend/tests/test_relevance.py` échoue si NDCG@10 < 0,85, MRR < 0,85 ou P95 ≥ 300 ms.

| Mesure | Valeur (8 déc. 2026) |
|---|---|
| NDCG@10 | 0,9917 |
| MRR | 1,000 |
| P@5 | 0,25 |
| P@10 | 0,125 |
| Rappel@10 | 0,95 |
| Taux sans résultat | 0 % |
| Domaines distincts moyens dans le top 10 | 1,3 (le corpus n'a que 2 domaines) |
| Latence P50 / P95 / P99 | 1,5 / 4,1 / 22,1 ms |

P@5 et P@10 sont faibles **par construction** : chaque requête n'a qu'1 ou 2 documents pertinents,
donc P@5 ne peut pas dépasser 0,4. Le rappel manquant (0,95) correspond à un document secondaire
qui ne remonte pas dans le top 10 pour une requête.

## 2. Performance — corpus synthétique

- Script : `bench/loadtest.py` (base temporaire jetée après la mesure).
- Documents : texte aléatoire, vocabulaire de 60 000 pseudo-mots tirés selon une loi de Zipf,
  250 mots + titre + description par document, 2 000 hôtes.
- Requêtes : 300 requêtes de 1 à 3 mots, moitié termes très fréquents (cas défavorable), moitié termes rares.
- Machine : conteneur de développement partagé (4 vCPU virtualisés, SQLite sur disque local), un seul processus.

| Documents | Base | Postings | Taille | Indexation | P50 | P95 | P99 | Moyenne |
|---|---|---|---|---|---|---|---|---|
| 2 000 | SQLite | 0,40 M | 60 Mo | 71 doc/s | 4,8 ms | 92 ms | 190 ms | 21 ms |
| 50 000 | SQLite | 10,1 M | 1,44 Go | 55 doc/s | 62 ms | **205 ms** | 545 ms | 90 ms |

**Objectif P95 < 300 ms : atteint à 50 000 documents**, mais avec peu de marge, et le P99 le
dépasse. Les requêtes lentes sont celles composées de termes très fréquents (des milliers de
candidats à classer).

### Projection (non mesurée)
- Volume : ≈ 29 Ko par document synthétique de 250 mots ; une page réelle (souvent 500–1 000 mots
  après nettoyage) devait coûter ≈ 60–100 Ko. **La mesure sur l'index réel (§3) donne ≈ 218 Ko par page**, à cause du
  graphe de liens : la projection synthétique sous-estimait le volume d'un facteur 2 à 3.
- Latence : le nombre de candidats par terme est plafonné (5 000), ce qui borne le coût des termes
  fréquents ; on s'attend néanmoins à dépasser 300 ms de P95 entre 100 000 et 500 000 pages avec
  l'index natif. Au-delà, prévoir : cache de résultats (Valkey), index à élagage précalculé, ou
  moteur dédié (Tantivy/Meilisearch) derrière l'abstraction `IndexEngine`.
- Ces projections doivent être remplacées par une mesure sur un index réel (feuille de route V1.1).

## 3. Premier index réel — 9 décembre 2026

### Exploration
- Sites autorisés par l'environnement de développement (8) ; graines : leurs pages d'accueil.
  Plafond : 500 pages par site, politesse 1 s par hôte, une requête à la fois par hôte.
- **1 088 pages indexées** : fr.wikipedia.org 446 · www.insee.fr 282 · www.culture.gouv.fr 360.
- 1 469 requêtes, 645 Mo téléchargés, 23 min. Refusés par robots.txt : 45 ; `noindex` : 45 ;
  doublons et quasi-doublons : 30 ; canonicalisées : 16.
- Sites **non indexés**, sans contournement : www.education.gouv.fr et www.economie.gouv.fr
  (réponse 403 au robot), www.data.gouv.fr (connexion réinitialisée → robots.txt injoignable → rien
  n'est exploré, conformément à la RFC 9309), www.service-public.fr (redirige vers un domaine non
  autorisé dans l'environnement), www.vie-publique.fr (page d'accueil `noindex`).

### Pertinence — 30 requêtes à élément connu (`bench/qrels_reel_preliminaire.json`)
La page cible de chaque requête est connue et sans ambiguïté (« musée d'orsay » → article Musée
d'Orsay ; « risque de tremblement de terre en France » → « Risque sismique en France »…). Moitié
de noms exacts, moitié de formulations descriptives. **Jugements préliminaires, non indépendants.**

| Étape | NDCG@10 | MRR | Rappel@10 | P50 | P95 |
|---|---|---|---|---|---|
| Premier passage (code de la V1.0) | 0,917 | 0,901 | 0,967 | 151 ms | 276 ms* |
| + mots composés soudés, réindexation | 0,930 | 0,908 | 1,000 | — | — |
| + extraction corrigée (41 % des pages culture.gouv.fr étaient vides) | 0,948 | 0,932 | 1,000 | 128 ms | 262–288 ms |
| + règle « ferme de liens » sur les seuls liens externes, expression exacte tolérant les composés | **0,988** | **0,983** | **1,000** | 145–195 ms | **246–346 ms** |

\* Le P99 du premier passage (3,97 s) révélait la reconstruction synchrone des ressources
linguistiques pendant une requête ; corrigé (reconstruction en arrière-plan).

Dernière étape : la règle « ferme de liens » comptait les menus et pieds de page du site ; elle
classait 326 pages sur 1 088 (30 %) comme suspectes, dont la publication visée par « poids économique
de la culture 2024 ». Elle ne compte plus que les liens externes, avec un plancher de 30 : 10 pages
restent signalées. L'expression exacte et la proximité tolèrent désormais un mot de la requête écrit
en deux parties (« plate-forme » pour « plateforme »). Latence : mêmes valeurs à la variabilité près
(mesures entrelacées avec et sans la variante : P50 médian 160 contre 164 ms).

Échec restant : « la croisette cannes » (rang 2, l'article Cannes passe devant ; requête ambiguë).

**Limite de méthode** : ces corrections ont été diagnostiquées sur ces mêmes 30 requêtes. Elles
corrigent des règles générales (aucun poids n'a été ajusté), mais le gain mesuré est probablement
optimiste. D'où le jeu de contrôle ci-dessous.

### Jeu de contrôle — 19 requêtes (`bench/qrels_reel_controle.json`)
20 pages tirées au hasard (graine 20261209) parmi les pages non suspectes de plus de 150 mots ;
la page POP, déjà dans le jeu de diagnostic, est écartée. Requêtes rédigées **avant** toute
recherche, mesure unique, aucun réglage ensuite.

| Jeu | NDCG@10 | MRR | Rappel@10 |
|---|---|---|---|
| Diagnostic (30 requêtes, ayant servi aux corrections) | 0,988 | 0,983 | 1,000 |
| **Contrôle (19 requêtes, jamais utilisées pour régler)** | **0,974** | **0,965** | **1,000** |

L'écart est faible : les corrections ne semblent pas surajustées. Seul échec : « fuseau horaire
utc-10 » (rang 3, « UTC+10:00 » passe devant) — le signe est perdu à l'analyse lexicale ; à traiter
sans réutiliser ce jeu pour mesurer le gain.

Suite donnée : un mot suivi d'un nombre signé est désormais indexé en un seul jeton (« UTC−10:00 »
→ `utc-10`) et renforce la requête sans être exigé. « fuseau horaire utc-10 » passe au rang 1, et
« utc+10 » renvoie bien UTC+10:00. Le jeu de contrôle donne alors 1,0, mais **ce chiffre n'est plus
une mesure indépendante** : la correction vise l'échec qu'il a révélé. La valeur de référence
reste 0,974 / 0,965 ; un nouveau jeu de contrôle sera nécessaire pour la prochaine mesure.

### Second jeu de contrôle — 11 décembre 2026 (`bench/qrels_reel_controle2.json`)
20 pages tirées au hasard (graine 20261211), hors pages des deux jeux précédents et hors pages
d'aide, de modèle et de catégorie de Wikipédia ; requêtes rédigées avant toute recherche.

**Première mesure, valeur de référence : NDCG@10 = 0,762 ; MRR = 0,718 ; rappel@10 = 0,90.**
Nettement moins bon que le premier jeu de contrôle : ce dernier était plus facile, et les chiffres
précédents surestimaient la qualité. Analyse des sept échecs :

| Requête | Cause | Nature |
|---|---|---|
| « qu'est-ce qu'une république », « liste des rois de france » | Le signal de titre ne mesurait que la part de la requête présente dans le titre : « Seconde République (Espagne) » valait « République » ; « rois » n'était pas ramené à « roi » | Défaut du moteur |
| « première république française », « politique audiovisuelle … » | Cible deuxième en score brut, repoussée par la pénalité de diversité (0,55 par résultat supplémentaire d'un même site) | Défaut du moteur |
| « actualités du ministère de la culture » | La page tirée au sort était `/actualites?limit=60`, double de `/actualites` (paramètre d'affichage non normalisé) | Défaut du robot + jugement |
| « architecture et patrimoine martinique » | Deux pages de même titre dans deux rubriques du site ; l'autre est aussi valable | Jugement |
| « cyme ville antique » | L'article « Cyme » traite de botanique : la requête ne décrivait pas la page | Jugement (erreur de rédaction) |

Corrections du moteur : signal **précision du titre** (part du titre, hors nom du site, couverte par
la requête ; poids 0,5) ; atténuation de diversité 0,55 → **0,7** ; pluriels en -is protégés par
la règle générale (rois, lois, emplois, essais…) ramenés au singulier ; paramètres d'affichage
(`limit`, `sort`, `per_page`…) retirés à la normalisation des URL ; pages de résultats du moteur
interne d'un site (`/recherche?…`) écartées par le robot. Avec les jugements d'origine, le jeu passe
à 0,870 / 0,842 (0,8 en poids de titre dégradait le premier jeu de contrôle : écarté).

Puis correction des jugements, documentée dans le fichier : « cyme » retirée, « actualités » pointe
vers `/actualites`, « martinique » accepte les deux pages. Résultat : **0,957 / 0,947, rappel 1,0
(19 requêtes)** — chiffre **non indépendant** (diagnostic et corrections faits sur ce jeu).

| Jeu | Requêtes | NDCG@10 | MRR | Indépendant ? |
|---|---|---|---|---|
| Diagnostic | 30 | 0,988 | 0,983 | non |
| Contrôle 1 (avant « utc-10 ») | 19 | 0,974 | 0,965 | oui (mesure unique) |
| **Contrôle 2, première mesure** | 20 | **0,762** | **0,718** | **oui (mesure unique)** |
| Contrôle 2 après corrections | 19 | 0,957 | 0,947 | non |

La valeur la plus honnête de la qualité actuelle est donc **entre 0,76 et 0,97 selon le jeu**,
sur trois sites seulement : il faut un jeu plus grand, jugé hors de l'équipe.

Latence le même jour (68 requêtes, temps CPU, cinq passes) : P50 ≈ 95 ms, P95 ≈ 160–205 ms. La
machine d'exécution a changé depuis les mesures précédentes : ces valeurs ne leur sont pas
directement comparables.

### Volume
Base SQLite avant la migration 0002 : 237 Mo pour 1 088 pages (27 Mo de texte), soit ≈ 218 Ko par
page, dont 102 Mo pour le graphe de liens et ses index (84 433 liens ; URL longues stockées trois
fois) et 93 Mo pour les listes inversées (967 074 postings).

Après la migration 0002 (destination des liens indexée par une empreinte 64 bits, tables
`WITHOUT ROWID` en SQLite) : **154 Mo, soit ≈ 142 Ko par page (−35 %)**. Graphe de liens : 45 Mo
(table 39 Mo + index 6 Mo) ; listes inversées : 68 Mo. Pertinence identique à ce stade (NDCG@10 0,948,
MRR 0,932) ; latence inchangée aux fluctuations de mesure près (P95 257–311 ms après contre
263–298 ms avant, trois passes chacune, même machine). Projection grossière : ≈ 140 Go par
million de pages, à confirmer à plus grande échelle.

Migration 0003 (listes inversées rangées par terme puis impact, l'index `(term, impact)` supprimé) :
**140 Mo, soit ≈ 129 Ko par page** (−41 % depuis l'index initial). Listes inversées : 54 Mo
(table 31 Mo + index par document 23 Mo). Pertinence identique ; latence inchangée aux
fluctuations près (temps CPU, 49 requêtes, cinq passes × deux séries : P50 médian ≈ 148 ms après
contre ≈ 155 ms avant).

## Reproduire
```bash
cd backend
../.venv/bin/pytest tests/test_relevance.py -s
../.venv/bin/python ../bench/loadtest.py --docs 50000 --queries 300            # SQLite
../.venv/bin/python ../bench/loadtest.py --docs 50000 --db-url postgresql://…  # PostgreSQL
```
