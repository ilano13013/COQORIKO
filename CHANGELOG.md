# Journal des versions

Format inspiré de *Keep a Changelog* ; versionnage sémantique.

## [Non publié]

### Modifié (design)
- Pagination centrée et compacte : « 1 … 4 5 [6] 7 8 … 44 », flèches Précédent/Suivant masquées en première et
  dernière page ; sur mobile, « Page X sur N » entre les deux flèches.
- Résultats : le domaine n'est plus répété dans le chemin, chemin lisible (sans « _ ») ; compteur
  « Environ N résultats · 12 ms » à côté des filtres.
- Onglets : les catégories pas encore disponibles (Cartes, Shopping, Documents) ne sont plus affichées ;
  plus d'étiquettes « BÊTA » visibles.
- Mode essai : boutons Bon/Moyen/KO atténués jusqu'au survol du résultat (toujours visibles au clavier,
  sur écran tactile et une fois notés) ; encadré d'essai plus sobre.
- Accueil : halo discret, raccourcis Images, Actualités, Vidéos, IA (plus de raccourcis « Bientôt ») ;
  page « aucun résultat » mise en carte.

### Corrigé
- Essai, vitesse : FineWeb-2 (environ 100 pages/s à la source) tourne en même temps que Common Crawl au lieu
  d'attendre la fin des 200 sites ; 64 vérifications de robots.txt en parallèle (une seule requête par site).
  Common Crawl : connexions HTTPS réutilisées. Son débit reste plafonné par Common Crawl lui-même, qui répond
  « 503 SlowDown » à une part des demandes : COQORIKO patiente au lieu d'insister.
- Reprise : les sites déjà remplis par une version précédente sont reconnus et sautés.
- Essai : relancer `essai-100k.bat` reprend les imports au lieu de tirer à nouveau 60 000 pages FineWeb-2
  (environ 1,2 Go de plus à chaque lancement) ; les sites Common Crawl déjà importés sont sautés.

### Ajouté
- **Sites populaires** : page d'accueil des sites les plus cités du web, d'après le graphe des liens de
  Common Crawl (classement trimestriel, lu par morceaux) ; moitié tous pays, moitié en .fr. Les recherches par
  nom de site (« outlook », « leboncoin ») trouvent le site. `coqoriko importer --populaires N`,
  `essai --populaires N` (10 000 avec `--grand-index`, en parallèle des autres imports).
- Essai : une page signalée manquante part aussitôt dans la file du robot, avec la page d'accueil de son site,
  même hors de la liste de sites de l'essai (domaine ajouté durablement).
- **Moteur pour votre site** : espaces clients (migration 0005). La recherche est limitée aux domaines du client,
  filtrés avant la limite par terme pour qu'un petit site ne soit pas évincé par le reste de l'index.
  Widget `widget.js` (Shadow DOM, sans cookie ni stockage local), page hébergée `/site/{clé}`,
  API `/api/site/{clé}/search`, origines autorisées (CORS), quota et compteur mensuel des recherches.
  Onglet « Espaces clients » dans la Console et commande `coqoriko espace`.
  Documentation : `docs/MOTEUR_POUR_VOTRE_SITE.md`.
- **Page commerciale** `/pour-votre-site` : démonstration en direct (espace choisi dans la Console), avantages,
  étapes, tarifs (`frontend/src/lib/offre.ts`, à valider par l'éditeur), FAQ et formulaire de contact
  (migration 0006, champ piège anti-robots, conservation 3 ans au plus). Demandes suivies dans la Console.

## [1.1.0] — 2026-12-09 — Premier index réel

Premier contact avec le web réel : 1 088 pages (fr.wikipedia.org, insee.fr, culture.gouv.fr).

### Ajouté
- Proxy de sortie pour le robot (`COQORIKO_CRAWL_PROXY`, `COQORIKO_CRAWL_CA_BUNDLE`).
- Exploration ciblée (`--only-domains`, `--max-per-domain`).
- `coqoriko reindex` (reconstruction de l'index depuis les documents stockés) et `coqoriko rank --quality`.
- Variantes morphologiques à la requête (« compost » → « compostage ») ; mots composés soudés à l'index.
- Cache de résultats en mémoire (60 s), vidé à chaque action de la console.
- Jeu de 30 requêtes à élément connu sur l'index réel (`bench/qrels_reel_preliminaire.json`).

- Migration 0002 : graphe de liens indexé par empreinte 64 bits de l'URL et tables `WITHOUT ROWID`
  (SQLite) ; base réelle 237 → 154 Mo (−35 %) sans changement de pertinence ni de latence mesurable.
- **Presse** : 79 sites de presse et médias ajoutés à la liste étendue (216 sites). Par précaution (droit voisin,
  art. L211-3-1 et L218-2 CPI) : très court extrait (110 caractères, `COQORIKO_PRESS_SNIPPET`), pas d'images dans
  l'onglet Images, pas de reprise dans COQORIKO AI. Liste des domaines de presse : `coqoriko/press.py`.
- **Grand index (environ 100 000 pages)** : `essai-100k.bat` / `essai --grand-index` avec `essai/sites-etendu.txt`
  (137 grands sites français, disponibilité dans Common Crawl vérifiée ; presse ajoutée ensuite avec extraits très courts ; avis sur le
  droit voisin) + 60 000 pages FineWeb-2. Imports en arrière-plan : le moteur est utilisable tout de suite ;
  trois sites importés à la fois ; FineWeb-2 par lots de 2 000 et paquets demandés en parallèle ; réglages propres
  à chaque import (le filtre de sites et le plafond du robot du serveur ne sont plus modifiés).
- **Import FineWeb-2** (`coqoriko importer --fineweb N`, `essai --import-fineweb N`) : pages françaises tirées
  au hasard dans les 360 millions du jeu, par paquets de 100 (service public de Hugging Face, rien à télécharger
  en bloc) ; filtres année, longueur, fiabilité de la langue, un site par paquet ; titre reconstruit depuis
  l'adresse avec les accents du texte ; robots.txt actuel vérifié. Mention ODC-By dans « Indépendance ».
- **Import Common Crawl** (`coqoriko importer`, `essai --import-cc N`) : pages déjà archivées par l'archive
  publique du web, lues par requêtes partielles sur les fichiers publics (index trié parcouru par dichotomie,
  sans dépendre du serveur d'index souvent saturé), puis traitées comme une exploration : robots.txt actuel
  vérifié en direct, noindex, plafond, doublons, liens. Pages réparties sur tout le site.
- Liste d'essai : service-public.fr remplacé par www.service-public.gouv.fr (redirection bloquée par le filtre de sites).
- **Wikipédia en direct** (sans rien stocker sur le disque) : articles insérés dans les résultats, fiche à droite
  quand l'article correspond à la recherche (bloc remonté en tête si l'index local n'a pas ce sujet), recherches
  associées ; accueil « À la une » (plus consultés, actualités, éphéméride, image du jour). Requêtes et vignettes
  passent par le serveur : Wikimédia ne voit pas l'adresse IP de l'internaute. Désactivable (`COQORIKO_WIKIPEDIA=0`).
- Page de résultats sur deux colonnes sur grand écran ; débordement horizontal corrigé sur téléphone.
- **Essai local gratuit** : `python essai.py` (Windows, macOS, Linux ; testé sous Linux) — installation dans
  le dossier du projet, exploration des sites de `essai/sites.txt`, ouverture du navigateur.
- **Mode essai** : notation Bon / Moyen / KO de chaque résultat, commentaire, page attendue ; export en rapport
  lisible (.md) et en jeu de jugements (.json) ; export réservé à l'ordinateur local. `coqoriko essai`, `coqoriko avis`.
- Robot : plafond par site compté sur les seules pages utiles, liens excédentaires gardés en réserve, liens de
  contenu explorés avant ceux des menus ; autorité recalculée par le robot intégré au serveur.
- `scripts/audit.sh` : failles connues des dépendances (pip-audit, npm audit).
- Signal « précision du titre » (poids 0,5) ; atténuation de diversité 0,55 → 0,7.
- Pluriels en -is (rois, lois, emplois, essais…) ramenés au singulier.
- Robot : paramètres d'affichage (`limit`, `sort`, `per_page`…) retirés des URL ; pages du moteur interne d'un site écartées.
- `coqoriko remove` cherche d'abord l'URL exacte (après un changement de normalisation, il retirait la mauvaise page).
- Second jeu de contrôle (`bench/qrels_reel_controle2.json`) : 0,762 en première mesure.
- Nombres signés indexés en un jeton (« UTC−10:00 » → `utc-10`), utilisés pour renforcer la requête.
- Migration 0003 : listes inversées de clé `(term, impact, doc_id)`, index `(term, impact)` supprimé ; 154 → 140 Mo.
- Migrations : les commentaires SQL sont retirés avant le découpage en instructions (un « ; » y coupait une instruction).

### Corrigé (révélé par le web réel, voir RAPPORT_MVP § 5 bis)
- Règle « ferme de liens » : seuls les liens externes comptent (30 % des pages réelles étaient signalées à tort).
- Expression exacte et proximité tolèrent un mot écrit en deux parties (« plate-forme » / « plateforme »).
- Plafond de pages par domaine dépassé par un grand sitemap.
- Plusieurs requêtes simultanées vers un même hôte (politesse).
- Faux positifs de spam massifs (« cialis » dans « commercialiser », nombres, nom du site, longueur).
- Contenu supprimé par erreur (classe CSS `--no-banner`) : 41 % des pages d'un site sans texte.
- Pic de latence de 4 s (ressources linguistiques reconstruites pendant une requête).
- Latence sur les longs documents (P95 de 1,3 s à ≈ 280 ms).
- Mots interrogatifs obligatoires ; appels de note dans les extraits ; dates de création affichées.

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
