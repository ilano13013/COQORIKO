# Confidentialité — ce que COQORIKO collecte réellement

Ce document décrit le comportement **du code**. La politique de confidentialité publique
(`/confidentialite`) en est la traduction pour les utilisateurs ; elle doit être validée par un
juriste avant mise en production (RGPD, loi Informatique et Libertés).

## Recherche publique

| Donnée | Collectée ? | Détail |
|---|---|---|
| Texte des requêtes | **Non** | Jamais écrit en base ni dans les journaux applicatifs. Nginx est configuré pour journaliser `$uri` sans chaîne de requête. |
| Adresse IP | **Non conservée** | Utilisée en mémoire, sous forme d'empreinte HMAC à clé secrète, pour la limitation de débit (fenêtre d'une minute), puis oubliée. Format de journal Nginx sans IP. |
| Cookies | **Aucun** côté public | Les préférences (thème, langue, filtres, nouvel onglet) sont stockées dans le `localStorage` du navigateur et ne quittent jamais l'appareil. |
| Statistiques | Agrégats anonymes | Par heure : nombre de recherches, nombre sans résultat, histogramme des latences. Rien qui permette d'identifier une personne ou une requête. |
| Questions à COQORIKO AI | **Non conservées** | Traitées en mémoire ; l'historique de conversation reste dans la page. |
| Traceurs tiers | **Aucun** | CSP `default-src 'self'` ; vérifié par le test de bout en bout. |
| Clics sur les résultats | **Non suivis** | Liens directs vers les sites, `rel="noopener noreferrer"`, `Referrer-Policy: no-referrer`. |

## Recherche intégrée aux sites clients (« moteur pour votre site »)
Mêmes règles que la recherche publique : ni requête, ni IP, ni cookie conservés. Le widget ne dépose
aucun cookie, n'utilise pas le stockage local et envoie ses requêtes sans référent. Seul le **nombre**
de recherches par mois et par espace client est enregistré (facturation, quota).

## Formulaires (données fournies volontairement)
- **Signalement d'un résultat** : URL, motif, commentaire facultatif. Pas d'identité.
- **Demande de déréférencement** : URL, base juridique, détails, e-mail de contact **facultatif**
  (nécessaire seulement pour une réponse). Durée de conservation à fixer par l'opérateur
  (recommandation : 12 mois après clôture), purge à automatiser (non fait en V1).
- **Proposition d'URL** (webmaster) : l'URL seulement.
- **Demande de contact professionnelle** (page « pour votre site ») : nom, organisation, e-mail, téléphone et
  site facultatifs, message, avec consentement explicite. Purge automatique après 3 ans ; suppression à la
  demande depuis la Console (administrateur).

## Console d'administration
Comptes nominatifs (identifiant, empreinte scrypt du mot de passe, secret TOTP), sessions
(jeton aléatoire, expiration 8 h), journal d'audit des actions. Accès réservé aux opérateurs.

## Données explorées sur le web
COQORIKOBot ne stocke que des pages publiquement accessibles, autorisées par `robots.txt`, et
respecte `noindex`. Des pages publiques peuvent contenir des données personnelles : le
déréférencement (droit à l'effacement, art. 17 RGPD) se fait via `/dereferencement` et la console.
Une URL déréférencée est inscrite en liste de blocage et n'est plus réindexée.
