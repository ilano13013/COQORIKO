# Architecture de COQORIKO V1.0

## Vue d'ensemble

```
            ┌──────────── COQORIKOBot (bot/) ────────────┐
 graines ─► │ frontier (file en base) → robots.txt →     │
 sitemaps   │ politesse/bande passante → Fetcher (SSRF)  │
            │ → extract (lxml) → nettoyage → dédup       │
            └──────────────┬─────────────────────────────┘
                           ▼
            ┌──────────── Index (index/) ────────────────┐
            │ Indexer : SHA-256 / SimHash → documents,    │
            │ postings (par champ, triés par impact),     │
            │ terms (df), liens, images, vidéos           │
            └──────────────┬─────────────────────────────┘
                           ▼
 requête ─► query/ (parseur d'opérateurs, orthographe, synonymes, intention)
                           ▼
            search.py : candidats → Rank (rank/) en 2 étapes → diversité
                           ▼                   → extraits surlignés
            API FastAPI (api/) ─► interface Vue (frontend/) / console / AI (ai/)
```

Un seul processus Python suffit en V1 (API + robot embarqué possible) ; en production, le robot
tourne dans un service séparé (`coqoriko crawl --forever`) et partage la base.

## Modules (backend/coqoriko)

| Module | Rôle |
|---|---|
| `config.py` | Réglages par variables `COQORIKO_*` / `.env` ; garde-fous prod |
| `db.py` | Accès SQL portable SQLite (WAL) / PostgreSQL (psycopg 3) ; migrations `migrations/*.sql` |
| `text.py` | Normalisation, tokenisation (élisions françaises), racinisation légère, langue, phrases |
| `bot/urls.py` | Normalisation d'URL, domaine enregistrable, pièges |
| `bot/robots.py` | Analyseur RFC 9309 (plus long préfixe, `*`, `$`, égalité → allow, 4xx → tout autorisé, 5xx → tout interdit) |
| `bot/fetcher.py` | HTTP : redirections manuelles revérifiées, limites de taille, types, conditionnel, bande passante |
| `bot/extract.py` | Titre, description, texte principal, liens, images, vidéos, JSON-LD, dates, directives robots, catégorie |
| `bot/dedup.py` | SHA-256, SimHash 64 bits, bandes LSH 4×16 |
| `bot/crawler.py` | Orchestrateur : file, politesse, recrawl adaptatif, reprise, état pilotable |
| `index/engine.py` | Abstraction `IndexEngine` ; `NativeEngine` (index inversé SQL) |
| `index/meili.py` | `MeiliEngine` (adaptateur expérimental, non testé) |
| `index/service.py` | Indexation, choix du représentant d'un groupe de doublons, suppression |
| `rank/` | Qualité/spam, autorité (PageRank pages + hôtes), BM25F et signaux, diversité |
| `query/` | Parseur, correcteur (SymSpell + Damerau-Levenshtein), synonymes, suggestions, intention |
| `search.py` | Service de recherche, verticales, extraits, explication |
| `ai/assistant.py` | RAG : passages extraits, génération locale facultative, anti-injection |
| `shield/` | Garde réseau SSRF, authentification/MFA/sessions, limitation de débit |
| `metrics.py` | Agrégats horaires anonymes, métriques système (/proc) |
| `api/` | API publique et API d'administration |

## Choix du moteur d'index

| Option | Pour | Contre | Décision V1 |
|---|---|---|---|
| **Index natif SQL** (retenu) | Zéro service supplémentaire ; même base que le reste ; classement entièrement maîtrisé et explicable ; fonctionne sur SQLite et PostgreSQL | P95 205 ms à 50 000 documents ; ne tiendra pas l'objectif de 300 ms bien au-delà (voir BENCHMARK) | Par défaut |
| **Meilisearch** (France, MIT) | Moteur français, très rapide, tolérance aux fautes, facile à opérer | Classement propriétaire au moteur (difficile d'intégrer BM25F + autorité + explication fine) ; conçu pour des millions, pas des milliards, de documents | Adaptateur expérimental derrière `IndexEngine` ; à évaluer comme générateur de candidats |
| Tantivy (Rust, MIT) / Quickwit | Bibliothèque Lucene-like très performante ; Quickwit est d'origine française | Nécessite une liaison Rust/Python | Candidat prioritaire pour la V2 |
| OpenSearch / Elasticsearch | Mature, distribué | Lourd ; gouvernance américaine ; licence d'Elasticsearch changeante | Écarté |

L'abstraction `IndexEngine` (`upsert`, `delete`, `candidates`, `doc_freqs`, `stats`, `vocabulary`)
permet de remplacer le moteur sans toucher au classement, qui reste fait par COQORIKO.

## Recherche : déroulé d'une requête

1. `parse_query` extrait opérateurs et termes ; `LanguageResources` corrige les fautes (seulement si
   le mot est absent du vocabulaire indexé et sans synonyme connu) et ajoute des synonymes pondérés.
2. `detect_intent` : navigationnelle (nom de site connu), informationnelle, transactionnelle, locale, actualité.
3. Candidats : postings triés par impact, avec un plafond par terme ; filtres d'opérateurs en SQL.
4. Étape 1 du classement : BM25F + couverture + titre + autorité + qualité + spam + fraîcheur + profondeur.
5. Étape 2 sur les 150 premiers : phrase exacte et proximité calculées sur le texte.
6. Diversification gloutonne par domaine (pénalité géométrique `diversity_decay`).
7. Extraits : meilleures lignes contenant les termes, surlignage en segments (jamais de HTML).
8. Cache : les réponses publiques sont gardées 60 s en mémoire (clé : requête, page, filtres, taille de
   l'index) ; toute action d'écriture de la console vide le cache (déréférencement immédiat).

Les ressources linguistiques (correcteur, familles de mots, suggestions) sont construites au démarrage
puis reconstruites toutes les 5 minutes **en arrière-plan** ; une requête n'attend jamais leur construction.

Chaque résultat peut renvoyer son **explication** (`explain=1`) : contribution de chaque signal.

## Données
Schéma : `backend/coqoriko/migrations/0001_initial.sql`. Les requêtes des utilisateurs ne sont
**jamais** stockées : seuls des compteurs horaires (nombre, latence en histogramme, zéro-résultat).

## Limites d'architecture connues
- Pas de recherche sémantique vectorielle (prévu : embeddings locaux + index HNSW, ex. pgvector).
- Racinisation limitée aux pluriels ; les dérivés (« compost » → « compostage ») sont ajoutés à la requête
  comme des synonymes pondérés, à partir des familles de mots présentes dans l'index.
- Stockage : ≈ 129 Ko par page réelle depuis les migrations 0002 et 0003 (≈ 218 Ko avant). Les listes inversées
  ont pour clé `(term, impact, doc_id)` : « les meilleurs documents d'un terme » est un parcours de clé primaire. Les liens sont indexés par une empreinte
  64 bits de l'URL de destination (`dst_hash`, calcul identique en SQLite et PostgreSQL) ; l'URL n'est stockée qu'une
  fois. En SQLite, `links` et `postings` sont des tables `WITHOUT ROWID`.
- Index natif mono-nœud : P95 de 205 ms mesuré à 50 000 documents synthétiques ; au-delà de quelques centaines de milliers de pages, un cache et un moteur dédié (Tantivy/Meilisearch) seront nécessaires.
- Valkey (cache, limitation de débit partagée, file de robot distribuée) n'est pas encore utilisé.
