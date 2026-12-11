# COQORIKOBot — le robot d'exploration

User-Agent :
```
Mozilla/5.0 (compatible; COQORIKOBot/1.0; +https://<domaine>/robot)
```
Le jeton à utiliser dans `robots.txt` est **`COQORIKOBot`** (insensible à la casse).
La page publique `/robot` de chaque instance explique le robot aux webmasters.

## Règles respectées

| Règle | Comportement |
|---|---|
| `robots.txt` | Analyseur conforme RFC 9309 : groupe le plus spécifique pour `COQORIKOBot`, sinon `*` ; règle la plus longue gagnante ; égalité → `Allow` ; jokers `*` et `$`. Réponse 4xx → tout est autorisé ; 5xx ou erreur réseau → tout est interdit (nouvel essai dans l'heure). Cache 24 h. |
| Pages interdites | Jamais téléchargées. Redirection vers une page interdite → abandon. |
| `Crawl-delay` | Respecté (plafonné à 30 s) ; sinon délai minimal par hôte de 1 s (réglable). |
| Politesse | Une requête à la fois par hôte ; ralentissement automatique sur réponses 429 et 503. |
| Bande passante | Limite globale par seau à jetons (2 Mo/s par défaut). |
| `noindex` / `nofollow` / `nosnippet` | Lus dans `<meta name="robots">`, `<meta name="coqorikobot">` et l'en-tête `X-Robots-Tag`. `noindex` → page retirée de l'index ; `nofollow` → liens non suivis ; `nosnippet` → pas d'extrait affiché. |
| Liens `rel="nofollow"`/`ugc`/`sponsored` | Non suivis, ne transmettent pas d'autorité. |
| Canonical | Suivie si elle reste sur le même domaine enregistrable. |
| Redirections | 301/308 : l'URL cible remplace l'ancienne ; chaque saut est revérifié (robots, SSRF). Max 5. |
| 404 / 410 | Page retirée de l'index. |
| Sitemaps | Déclarés dans `robots.txt` (URL absolues ou relatives) ; index de sitemaps ; `lastmod`. |
| Taille | 5 Mo maximum par réponse ; types HTML/XHTML/XML uniquement. |
| Pièges | URL trop longues ou profondes, segments répétés, trop de paramètres, calendriers infinis, pages de résultats du moteur interne d'un site (`/recherche?…`, `/search?…`) : ignorés. |
| Normalisation | Paramètres de suivi (`utm_*`, `gclid`…), de session et d'affichage (`limit`, `per_page`, `sort`, `order`, `view`…) retirés ; paramètres triés. `page=` est conservé (contenu différent). |
| Recrawl | Adaptatif : une page stable est revisitée de moins en moins souvent (jusqu'à 60 j), une page d'actualité plus souvent. Requêtes conditionnelles `If-None-Match` / `If-Modified-Since`. |
| CAPTCHA, paywall, authentification | **Jamais contournés.** Pas de cookies, pas d'exécution de JavaScript. |
| Réseaux privés | Adresses privées, locales, de lien local et réservées refusées (protection SSRF). |

## Pour les webmasters
- Bloquer COQORIKOBot : `User-agent: COQORIKOBot` / `Disallow: /`.
- Ralentir : `Crawl-delay: 10`.
- Retirer une page : `noindex`, ou formulaire `/dereferencement` de l'instance.
- Proposer une URL : formulaire `/webmaster` (elle passe par les mêmes contrôles que toute URL).

## Pilotage
Console → onglet *Robot* : démarrer, mettre en pause, reprendre, arrêter ; concurrence, délai,
bande passante ; graines ; domaines (bloquer, purger, prioriser) ; file d'attente ; journal.
En ligne de commande : `coqoriko crawl --seeds … [--max-pages N] [--duration S] [--forever]`.

## Exploration ciblée et proxy de sortie
- `--only-domains hôte1 hôte2 …` (ou `COQORIKO_CRAWL_ONLY_DOMAINS`) : seules ces hôtes entrent en file —
  utile pour un corpus thématique ou un réseau à liste blanche.
- `--max-per-domain N` (ou `COQORIKO_CRAWL_MAX_PAGES_PER_DOMAIN`) : plafond de pages par hôte, tenu
  même lorsqu'un seul sitemap annonce des dizaines de milliers d'URL. Seules les pages utiles le
  consomment : une URL refusée (robots.txt, erreur, redirection, doublon, page `noindex`…) rend sa
  place. Les liens qui dépassent le plafond attendent en réserve (`waiting`, au plus 4 × le plafond)
  et sont repris dès qu'une place se libère ou que le plafond est relevé. Les liens du contenu
  passent avant ceux des menus et pieds de page.
- `COQORIKO_CRAWL_PROXY=http://hôte:port` (+ `COQORIKO_CRAWL_CA_BUNDLE` pour un proxy qui
  réinspecte le TLS) : toutes les requêtes passent par ce proxy. La résolution DNS des sites est
  alors faite par le proxy, qui **doit** lui-même refuser les destinations privées ; COQORIKO
  continue de refuser les IP littérales non publiques et les noms internes.

## Statuts de la file (`frontier`)
`pending`, `waiting` (réserve au-delà du plafond), `inflight`, `done`, `error`, `gone` (404/410/noindex), `robots`, `blocked`,
`canonicalized`, `redirect`, `duplicate`, `skipped`, `excluded`. Après une interruption, les URL
`inflight` repassent en `pending` au démarrage suivant.
