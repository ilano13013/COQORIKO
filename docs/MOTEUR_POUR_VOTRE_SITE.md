# Moteur pour votre site

Offre destinée aux organisations (mairies, collectivités, entreprises, associations, écoles) :
une recherche **hébergée en France, sans pistage et sans service américain**, limitée aux pages
de leurs propres sites et intégrée à ces sites.

## Principe

Un **espace client** réunit :

| Élément | Rôle |
|---|---|
| Nom | Affiché en tête de la page de résultats hébergée |
| Domaines | La recherche ne renvoie **que** des pages de ces domaines (sous-domaines compris : `mairie.fr` couvre `www.mairie.fr` et `agenda.mairie.fr`). L'opérateur `site:` ne permet pas d'en sortir. |
| Clé (`cq_…`) | Identifie l'espace dans le widget. Elle est **publique** : elle figure dans le code HTML du site client. La protection repose sur les domaines, les origines autorisées et le quota. |
| Origines autorisées | Sites qui peuvent afficher le widget. Par défaut : `https://domaine` et `https://www.domaine`. Un autre site reçoit un refus 403 dans le navigateur. |
| Couleur | Couleur des titres et du bouton dans le widget |
| Quota mensuel | Facultatif. Au-delà, l'espace répond 429 jusqu'au mois suivant. |
| Compteur | Nombre de recherches par mois, pour la facturation. **Rien d'autre** n'est conservé : ni requête, ni IP, ni cookie. |

Les pages des clients font partie de l'index général : un espace n'est qu'un filtre. Le robot
COQORIKOBot les explore comme les autres, dans le respect de leur `robots.txt`, et les revisite
selon le rythme habituel (7 jours par défaut).

## Créer un espace (opérateur)

### Dans la Console
Onglet **Espaces clients** : créer l'espace, puis **Explorer** (pages d'accueil en tête de la file
du robot), puis **Code** pour obtenir le code à transmettre au client.

### En ligne de commande
```bash
coqoriko espace creer --nom "Mairie de Saint-Exemple" --domaine saint-exemple.fr --quota 20000
coqoriko espace explorer 1 --import-cc 2000   # pages déjà archivées par Common Crawl, puis robot
coqoriko espace liste
coqoriko espace voir 1                        # code d'intégration et recherches des 12 derniers mois
coqoriko espace modifier 1 --origine https://www.saint-exemple.fr --origine https://agenda.saint-exemple.fr
coqoriko espace modifier 1 --nouvelle-cle     # l'ancienne clé cesse aussitôt de fonctionner
coqoriko espace modifier 1 --desactiver       # fin de contrat, impayé…
coqoriko espace supprimer 1
```

`explorer --import-cc N` importe jusqu'à N pages par domaine depuis Common Crawl, toutes langues
confondues par défaut (`--langue fra` pour ne garder que le français). Le robot complète ensuite
l'exploration en continu (`coqoriko crawl --forever` ou le service `coqoriko-crawler`).

## Intégration chez le client

### 1. Widget (recommandé)
À coller dans la page « Recherche » du site :
```html
<div id="coqoriko"></div>
<script src="https://VOTRE-INSTANCE/widget.js" data-cle="cq_…" defer></script>
```
Options, en attributs du `<script>` :

| Attribut | Défaut | Rôle |
|---|---|---|
| `data-cle` | (obligatoire) | Clé de l'espace |
| `data-cible` | `#coqoriko` | Emplacement du widget (sélecteur CSS) |
| `data-placeholder` | « Rechercher sur le site » | Texte du champ |
| `data-param` | `q` | Paramètre d'adresse lu au chargement ; `non` pour l'ignorer |

Le widget prend la police et la couleur de texte du site. Il est isolé dans un Shadow DOM : le style
du site ne le casse pas, et il ne casse pas le style du site. Il ne dépose aucun cookie, n'utilise pas
le stockage local et n'envoie pas de référent.

**Champ de recherche déjà présent dans l'en-tête du site :** il suffit de faire pointer ce formulaire
vers la page qui contient le widget (`<form action="/recherche">` avec un champ `name="q"`).
Le widget lit `?q=` et lance la recherche.

### 2. Page de résultats hébergée
Pour un client qui ne peut pas modifier ses pages : un lien ou un formulaire vers
`https://VOTRE-INSTANCE/site/cq_…?q=`

### 3. API
`GET /api/site/{cle}/search?q=…&page=1&per_page=10` (JSON, sans `Origin` pour un appel de serveur
à serveur) et `GET /api/site/{cle}/config`. Les appels comptent dans le quota.

## Conditions pour le client
- Ses pages doivent être **publiques** et autoriser COQORIKOBot dans `robots.txt`.
- Une page modifiée est prise en compte à la visite suivante du robot (7 jours par défaut). Le client
  peut demander une exploration immédiate à l'opérateur (bouton **Explorer**).
- Un `sitemap.xml` à jour accélère et complète l'exploration.

## Page commerciale

`/pour-votre-site` présente l'offre (lien dans l'en-tête et le pied de page). À faire avant la mise en ligne :
- valider les prix, volumes et conditions dans `frontend/src/lib/offre.ts` (ce sont des propositions) ;
- renseigner le vrai domaine et l'adresse de contact dans `brand/brand.json` ;
- choisir l'espace montré en démonstration : bouton **☆ Démo** dans l'onglet Espaces clients
  (idéalement le site d'un premier client, avec son accord, ou votre propre site).

Les demandes du formulaire apparaissent dans la Console, onglet **Espaces clients**, section
**Demandes de contact**. Aucun e-mail n'est envoyé automatiquement : consultez la Console régulièrement.

## Pas encore disponible
- Documents privés ou intranet (nécessiterait une exploration authentifiée et un index séparé par client).
- Réglage du classement par client (mise en avant de pages, synonymes métier).
- Statistiques de recherche pour le client (requêtes les plus fréquentes, recherches sans résultat).
  Cela supposerait de conserver le texte des requêtes : à décider avec le client et à mentionner
  dans sa politique de confidentialité.
- Facturation automatique : le compteur mensuel existe, la facture reste à établir.
