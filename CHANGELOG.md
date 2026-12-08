# Journal des versions

Format inspiré de *Keep a Changelog* ; versionnage sémantique.

## [1.0.0] — 2026-12-08 — MVP

### Ajouté
- **COQORIKOBot** : exploration asynchrone (aiohttp), analyseur `robots.txt` maison conforme RFC 9309,
  sitemaps (y compris index et URL relatives), politesse par domaine et `Crawl-delay`, file persistante
  avec reprise après interruption, canonical (même domaine enregistrable), redirections permanentes,
  `noindex`/`nofollow`/`nosnippet` (meta et `X-Robots-Tag`), suppression des pages 404/410, recrawl
  adaptatif, requêtes conditionnelles (ETag/Last-Modified), limite de bande passante, détection de
  pièges (calendriers, paramètres infinis), favicons, protection SSRF y compris contre le DNS rebinding.
- **Index** natif (SQLite WAL ou PostgreSQL) : postings par champ, dédoublonnage SHA-256 et SimHash ;
  adaptateur Meilisearch expérimental (non testé).
- **Classement** BM25F multi-signaux, autorité de type PageRank (pages et hôtes), qualité, anti-spam,
  fraîcheur, diversification par domaine, poids réglables, explication détaillée.
- **Requêtes** : opérateurs, correction orthographique sur le vocabulaire indexé, synonymes,
  autocomplétion, intention, recherches associées.
- **Verticales bêta** : images, vidéos, actualités.
- **COQORIKO AI** : extraits sourcés avec citations ; mode génératif local (llama.cpp + Mistral) facultatif.
- **API** FastAPI (`/api/docs`), **interface** Vue 3 (thèmes clair/sombre, FR/EN, accessibilité ARIA),
  **console** (MFA obligatoire, rôles, pilotage, métriques réelles, journaux, sauvegardes).
- Pages : mission, indépendance, confidentialité, CGU, mentions légales, classement, robot,
  signalements, déréférencement, webmaster.
- Benchmark de pertinence (NDCG@10, MRR, P@k, rappel, latences) avec garde anti-régression,
  test de charge sur corpus synthétique, tests de bout en bout Playwright.
- Déploiement : Podman, Nginx (sans journalisation d'IP), systemd, sauvegarde `pg_dump`.

### Connu / non fait
Voir [docs/RAPPORT_MVP.md](docs/RAPPORT_MVP.md).
