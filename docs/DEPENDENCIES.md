# Registre des dépendances

Chaque dépendance est évaluée : origine, licence, gouvernance, rôle, remplaçabilité.
Règle : **aucune dépendance propriétaire, payante ou soumise à collecte de données** sans accord
explicite du porteur du projet. Versions exactes : `pip freeze` / `frontend/package-lock.json`.

Légende remplaçabilité : 🟢 facile (interface standard) · 🟡 effort modéré · 🔴 structurante.

## Exécution — backend

| Dépendance | Version testée | Licence | Origine / gouvernance | Rôle | Remplaçable |
|---|---|---|---|---|---|
| Python | 3.13 | PSF | Python Software Foundation (fondation, États-Unis), communauté mondiale | Langage | 🔴 |
| FastAPI | 0.165 | MIT | Projet communautaire, mainteneur principal individuel | Routage API, OpenAPI | 🟡 (Starlette seul, Litestar) |
| Starlette | 1.10 | BSD-3 | Encode (Royaume-Uni), communauté | Fondation ASGI | 🟡 |
| Pydantic | 2.14 | MIT | Pydantic Services (Royaume-Uni), open source | Validation des requêtes | 🟡 (msgspec, attrs) |
| Uvicorn | 0.56 | BSD-3 | Encode (Royaume-Uni) | Serveur ASGI | 🟢 (Hypercorn, Granian) |
| aiohttp | 3.14 | Apache-2.0 | aio-libs (communauté) | Client HTTP du robot | 🟡 (httpx) |
| lxml (+ libxml2) | 6.2 | BSD / MIT | Communauté ; libxml2 projet GNOME | Analyse HTML/XML | 🟡 (selectolax, html5lib) |
| psycopg 3 *(option postgres)* | 3.3 | LGPL-3.0 | Mainteneur individuel (Europe), communauté | Pilote PostgreSQL | 🟢 (asyncpg) |
| SQLite | stdlib | Domaine public | Hwaci (États-Unis), code public | Base par défaut | 🟢 |
| PostgreSQL *(production)* | 16 | PostgreSQL (permissive) | PostgreSQL Global Development Group (communauté internationale, nombreux contributeurs européens) | Base de production | 🔴 |

Bibliothèque standard Python utilisée pour : scrypt, HMAC/TOTP, SHA-256, sqlite3, urllib.

## Exécution — frontend (servi par COQORIKO, aucun CDN)

| Dépendance | Licence | Origine / gouvernance | Rôle | Remplaçable |
|---|---|---|---|---|
| Vue 3 | MIT | Communauté, fondateur Evan You | Interface | 🔴 |
| vue-router | MIT | Équipe Vue | Navigation | 🟢 |
| Police Inter (auto-hébergée, sous-ensembles woff2) | SIL OFL 1.1 | Rasmus Andersson (individuel) | Typographie | 🟢 (police système en repli) |

## Développement et tests uniquement (non livrés en production)

| Dépendance | Licence | Origine | Rôle |
|---|---|---|---|
| Vite 8, @vitejs/plugin-vue | MIT | VoidZero Inc. / communauté | Build |
| TypeScript 6, vue-tsc | Apache-2.0 / MIT | Microsoft / équipe Vue | Typage (compilation seulement) |
| pytest, pytest-asyncio | MIT / Apache-2.0 | Communauté | Tests |
| httpx | BSD-3 | Encode | Client de test |
| fontTools | MIT | Communauté | Sous-ensembles de police (build) |
| Playwright | Apache-2.0 | Microsoft | Tests navigateur de bout en bout |

## Optionnelles (non requises pour fonctionner)

| Dépendance | Licence | Origine | Rôle | Statut |
|---|---|---|---|---|
| Meilisearch | MIT | Meili SAS (**France**) | Moteur d'index alternatif | Adaptateur écrit, **non testé** |
| llama.cpp (`llama-server`) | MIT | ggml.ai / communauté | Inférence locale | Testé contre un faux serveur compatible ; non testé avec un vrai modèle |
| Modèles Mistral open-weight (ex. Mistral-7B-Instruct) | Apache-2.0 | Mistral AI (**France**) | Génération locale | Non téléchargé (plusieurs Go) |
| Nginx | BSD-2 | F5 (États-Unis), open source | Reverse proxy TLS | Configuration fournie |
| Podman | Apache-2.0 | Red Hat (IBM) / communauté | Conteneurs sans démon root | Fichiers fournis, non exécutés ici |
| Let's Encrypt / certbot | — / Apache-2.0 | ISRG (association, États-Unis) | Certificats TLS gratuits | Alternative : certificats d'une AC européenne |
| Valkey | BSD-3 | Linux Foundation | Cache / limitation partagée | **Prévu, non utilisé en V1** |

## Services externes
Pas d'API de recherche commerciale, d'analyse d'audience, de police, de carte, de traduction, d'IA hébergée
ni de CDN. Trafic sortant : COQORIKOBot vers les sites explorés, et une source facultative :

| Service | Usage | Pays / gouvernance | Coût | Remplacement |
|---|---|---|---|---|
| API publique de Wikipédia (Wikimédia) | articles et fiche en complément de l'index ; « À la une » de l'accueil | fondation à but non lucratif (États-Unis), contenus CC BY-SA 4.0 | gratuit | désactivable (`COQORIKO_WIKIPEDIA=0`) ; import des fichiers publics de Wikipédia dans l'index |
| Archive Common Crawl (fichiers publics de data.commoncrawl.org) | import facultatif de pages déjà archivées (`coqoriko importer`) | fondation à but non lucratif (États-Unis), fichiers servis par Amazon S3/CloudFront | gratuit | robot COQORIKO (exploration directe) |
| Graphe des liens Common Crawl (classement des hôtes, data.commoncrawl.org/projects/hyperlinkgraph) | liste des sites les plus cités, dont la page d'accueil est explorée par COQORIKOBot (`--populaires N`) | fondation à but non lucratif (États-Unis), fichiers servis par Amazon S3/CloudFront | gratuit | graphe des liens propre à COQORIKO (table `links`) |
| FineWeb-2 (Hugging Face, `fra_Latn`), via datasets-server.huggingface.co | import facultatif de pages françaises tirées au hasard (`coqoriko importer --fineweb N`) | entreprise (États-Unis / France), données ODC-By 1.0 issues de Common Crawl — mention de source obligatoire | gratuit | Common Crawl, robot COQORIKO |

Les appels partent du serveur (jamais du navigateur), avec un User-Agent identifiable
(`COQORIKO_WIKIPEDIA_CONTACT` pour y ajouter une adresse de contact, comme le demandent les règles de Wikimédia).

## Points d'attention
- Une part importante de l'écosystème (Python, Vue, TypeScript, Playwright, Nginx) est gouvernée
  hors de France, mais en open source : le code peut être audité, forké et maintenu sans permission.
  C'est une **souveraineté de maîtrise**, pas d'origine — voir [SOVEREIGNTY.md](SOVEREIGNTY.md).
- psycopg est sous LGPL : utilisation comme bibliothèque dynamique sans contrainte sur le code de COQORIKO.
