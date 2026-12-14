# coqoriko.

**Cherchez librement.** — *Français par nature. Universel par ambition.*

COQORIKO est un moteur de recherche généraliste français, auto-hébergeable, construit sur sa propre
chaîne complète : robot d'exploration (**COQORIKOBot**), index inversé, classement explicable,
compréhension de requête, interface web et console d'administration. Il n'interroge **aucun**
moteur tiers (ni Google, ni Bing, ni Yahoo, ni Brave, ni SerpAPI) : chaque résultat provient d'une
page que COQORIKOBot a lui-même explorée, dans le respect de `robots.txt`.

> **État : V1.1 — MVP fonctionnel, premier index réel de 1 088 pages.**
> Le pipeline complet fonctionne de bout en bout, couvert par 88 tests automatisés (SQLite et
> PostgreSQL) et un test navigateur. Il a exploré et indexé 1 088 pages publiques françaises
> (fr.wikipedia.org, insee.fr, culture.gouv.fr) — un volume de démonstration, pas encore un moteur
> généraliste. Bilan honnête : [`docs/RAPPORT_MVP.md`](docs/RAPPORT_MVP.md).

## Ce qui fonctionne

| Brique | État |
|---|---|
| **Bot** : robots.txt RFC 9309, sitemaps, politesse par domaine, crawl-delay, canonical, redirections, noindex/nofollow, 404/410, recrawl adaptatif, requêtes conditionnelles, pièges à robots, reprise après interruption, protection SSRF | ✅ testé |
| **Index** : index inversé natif (SQLite ou PostgreSQL), champs titre/description/corps/URL/ancres, mots composés, dédoublonnage exact (SHA-256) et quasi-doublons (SimHash) | ✅ testé, 1 088 pages réelles |
| **Rank** : BM25F, couverture, titre, phrase, proximité, autorité (graphe de liens), qualité, anti-spam, fraîcheur, profondeur d'URL, navigationnel, diversité ; poids configurables ; explication par résultat | ✅ testé |
| **Recherche** : opérateurs `site:` `filetype:` `before:` `after:` `intitle:` `inurl:` `"…"` `-mot`, correction orthographique, synonymes, autocomplétion, intention, recherches associées | ✅ testé |
| **Verticales** : Images, Vidéos, Actualités (à partir des pages explorées) | bêta |
| **AI** : extraits sourcés avec citations ; génération locale facultative via llama.cpp + modèle Mistral open-weight ; filtrage des injections | ✅ extraits / génératif testé contre un faux serveur |
| **Console** : métriques réelles, pilotage du robot, domaines, poids de classement, évaluation, signalements, déréférencement, journaux, utilisateurs, sauvegardes | ✅ testé |
| **Shield** : scrypt, TOTP (MFA), sessions HttpOnly/SameSite, CSRF, rôles, verrouillage, limitation de débit, CSP, audit | ✅ testé |
| **Moteur pour votre site** : espaces clients limités à leurs domaines, widget intégrable sans cookie, page de résultats hébergée, origines autorisées, quota et compteur mensuel (voir [docs/MOTEUR_POUR_VOTRE_SITE.md](docs/MOTEUR_POUR_VOTRE_SITE.md)) | ✅ testé |
| Maps, Shopping, Knowledge Graph, recherche sémantique vectorielle | ❌ non construits (annoncés « Bientôt ») |

## Essai gratuit sur votre ordinateur

```bash
python essai.py        # Windows : py essai.py — guide pas à pas : docs/ESSAI_LOCAL.md
```

Explore les sites listés dans `essai/sites.txt`, ouvre le moteur dans le navigateur et active le
**mode essai** : chaque résultat se note Bon / Moyen / KO, avec commentaire ; les avis s'exportent
en rapport lisible et en jeu de jugements mesurable (`bench --qrels`). Rien ne quitte l'ordinateur.

## Démarrage rapide (développement)

Prérequis : Python 3.11+, Node.js 20+. Optionnel : PostgreSQL 14+.

```bash
scripts/install.sh            # venv, dépendances, build du frontend, migrations, .env
scripts/dev.sh                # sites fictifs de test + exploration + API + Vite
# → http://localhost:5173 (dev) ou http://localhost:8080 (build)
```

Commandes principales (`.venv/bin/python -m coqoriko <commande>`) :

| Commande | Rôle |
|---|---|
| `migrate` | crée/met à jour le schéma |
| `crawl --seeds URL… [--max-pages N] [--forever] [--only-domains H…] [--max-per-domain N]` | explore le web |
| `rank [--quality]` | recalcule l'autorité (graphe de liens) et, avec `--quality`, qualité et spam |
| `reindex` | reconstruit l'index inversé depuis les documents stockés |
| `serve [--with-crawler]` | API + interface sur :8080 |
| `search "requête"` | recherche en ligne de commande |
| `admin-create NOM --role admin` | crée un compte de console (affiche le secret TOTP) |
| `bench [--qrels fichier]` | NDCG@10, MRR, P@5, P@10, rappel, latences |
| `essai [--sites fichier] [--pages-par-site N] [--import-cc N] [--import-fineweb N] [--grand-index]` | essai local avec notation des résultats |
| `avis --dossier D` | exporte les avis du mode essai (.md et .json) |
| `importer --fineweb N [--depuis 2022]` | importe N pages françaises de FineWeb-2 (tirage au hasard, ODC-By 1.0) |
| `importer --site HÔTE [--pages N]` | importe des pages archivées par Common Crawl (robots.txt actuel vérifié) |
| `stats`, `remove URL`, `backup` | exploitation |

## Tests

```bash
cd backend && ../.venv/bin/pytest -q                       # 88 tests (SQLite)
COQORIKO_TEST_DB_URL=postgresql://… ../.venv/bin/pytest -q # mêmes tests sur PostgreSQL
cd frontend && npm run test:e2e                            # parcours navigateur (Playwright)
scripts/audit.sh                                           # failles connues des dépendances (pip-audit, npm audit)
```

Les tests explorent réellement deux **sites fictifs** servis localement
(`backend/tests/fixtures/sites.py`), clairement identifiés comme données de test.

## Documentation

[**Essai local**](docs/ESSAI_LOCAL.md) · [Architecture](docs/ARCHITECTURE.md) · [Feuille de route](docs/ROADMAP.md) ·
[Dépendances](docs/DEPENDENCIES.md) · [Souveraineté](docs/SOVEREIGNTY.md) ·
[Benchmark](docs/BENCHMARK.md) · [Déploiement](docs/DEPLOYMENT.md) ·
[Confidentialité](docs/PRIVACY.md) · [Robot](docs/CRAWLER.md) · [Sécurité](SECURITY.md) ·
[Contribuer](CONTRIBUTING.md) · [Journal des versions](CHANGELOG.md) · [Rapport MVP](docs/RAPPORT_MVP.md)

## Identité

Les réglages de marque sont centralisés dans [`brand/brand.json`](brand/brand.json) ; les logos SVG
(coq + loupe, toutes déclinaisons) sont générés par `scripts/build_brand.py` dans `brand/logos/`.

## Licence

À choisir par le porteur du projet (recommandation : AGPL-3.0 pour garantir que les versions
hébergées restent ouvertes, ou EUPL-1.2, licence européenne compatible). Aucune licence n'est
appliquée tant que ce choix n'est pas fait.
