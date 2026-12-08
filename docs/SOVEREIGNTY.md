# Souveraineté : ce que COQORIKO garantit, et ce qu'il ne garantit pas

COQORIKO ne revendique **pas** une souveraineté absolue. Aucun logiciel moderne ne peut le faire
honnêtement : processeurs, systèmes d'exploitation, compilateurs et une grande partie des
bibliothèques open source sont conçus hors de France. Ce document dit précisément où en est le projet.

## Ce qui est garanti par conception (vérifiable dans le code)

1. **Index propre.** Les résultats proviennent exclusivement de pages explorées par COQORIKOBot.
   Aucun appel à Google, Bing, Yahoo, Brave, SerpAPI ou autre moteur — ni en principal ni en secours.
2. **Classement propre et explicable.** L'algorithme est dans `backend/coqoriko/rank/`, ses poids
   sont visibles et modifiables dans la console, chaque résultat peut être expliqué.
3. **Aucun service tiers au moment de l'usage.** Polices, icônes, logos et scripts sont servis par
   l'instance elle-même ; la CSP `default-src 'self'` empêche tout chargement externe. Le test de bout
   en bout vérifie qu'**aucune requête** ne part vers un autre hôte.
4. **IA locale.** Le mode génératif ne parle qu'à un serveur d'inférence local (llama.cpp) avec un
   modèle open-weight (Mistral, France). Sans lui, l'assistant ne fait qu'extraire des phrases citées.
5. **Données chez l'opérateur.** Une seule base (SQLite ou PostgreSQL) hébergée là où l'opérateur choisit.
6. **Pas de profilage.** Aucune requête nominative, aucun cookie côté public, aucune IP conservée.

## Ce qui dépend de tiers (et comment le réduire)

| Couche | Dépendance actuelle | Niveau de maîtrise | Piste |
|---|---|---|---|
| Hébergement | Au choix de l'opérateur | Recommandé : hébergeur français (OVHcloud, Scaleway, Clever Cloud…) ; vérifier la qualification SecNumCloud si nécessaire | — |
| Langages & frameworks | Python, Vue, TypeScript (gouvernance internationale/US) | Open source, forkable | Acceptable |
| Certificats TLS | Let's Encrypt (association US) | Remplaçable | AC européenne |
| Conteneurs de base | Images Docker Hub officielles | Reproductibles | Miroir interne / Debian |
| Modèle d'IA | Poids Mistral (France) | Fichiers locaux, licence Apache-2.0 | — |
| Matériel, OS | Hors périmètre | — | — |

## Interdits de conception (rappel)
Pas de Google Analytics, Fonts, Maps, Translate, Firebase ; pas d'AWS, Azure, GCP, Cloudflare,
Vercel, Netlify ; pas d'API OpenAI, Anthropic, Gemini dans le produit.

Note de transparence : le code de cette V1.0 a été écrit avec l'aide d'un assistant de programmation
(Claude, d'Anthropic) utilisé comme outil de développement. Aucune dépendance à ce service n'existe
dans le produit livré.

## Ce que COQORIKO ne prétend pas
- Être équivalent à Google : aucune mesure comparative n'a été faite, et l'index est aujourd'hui minuscule.
- Être conforme au RGPD ou à la LCEN sans validation juridique : les pages légales sont des
  projets marqués « à compléter », à faire relire par un juriste.
