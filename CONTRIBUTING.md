# Contribuer à COQORIKO

## Principes non négociables
1. **Aucun résultat, statistique ou citation simulés.** Les données de démonstration n'existent que
   dans les tests et sont nommées comme telles (« site de test », « corpus synthétique »).
2. **Aucune source de résultats tierce** (Google, Bing, Yahoo, Brave, SerpAPI…), même en secours.
3. **Aucun service soumis à collecte** dans le produit : pas de Google Fonts/Analytics/Maps, pas de CDN
   tiers, pas d'API d'IA hébergée (OpenAI, Anthropic, Gemini…). Toute ressource est servie par COQORIKO.
4. **Respect de `robots.txt`**, jamais de contournement de CAPTCHA ou de paywall.
5. **Aucun secret dans le code** : configuration par variables `COQORIKO_*` / fichier `.env` non versionné.
6. Toute nouvelle dépendance est inscrite dans [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md)
   (pays, licence, gouvernance, remplaçabilité). Une dépendance propriétaire ou payante requiert
   l'accord explicite du porteur du projet.

## Développer
```bash
scripts/install.sh && scripts/dev.sh
cd backend && ../.venv/bin/pytest -q
cd frontend && npm run typecheck && npm run test:e2e
```

## Qualité de recherche
Toute modification du classement doit passer `tests/test_relevance.py` (garde anti-régression :
NDCG@10 ≥ 0,85, MRR ≥ 0,85, P95 < 300 ms sur le corpus de test) et être évaluée avec
`coqoriko bench` sur le jeu de jugements de production lorsqu'il existera.

## Style
- Python : typé, fonctions courtes, SQL portable SQLite/PostgreSQL (placeholders `?`).
- Interface : textes en français par défaut (traductions dans `src/lib/i18n.ts`), accessibilité
  (contraste AA, navigation clavier, ARIA), aucune dépendance d'interface supplémentaire sans raison.
- Commits en français, au présent, décrivant le *pourquoi*.
