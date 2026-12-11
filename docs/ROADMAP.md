# Feuille de route

## V1.0 — MVP (livré)
Chaîne complète robot → index → classement → recherche → interface, console, sécurité, IA extractive,
tests et benchmark sur corpus de test. Voir [RAPPORT_MVP.md](RAPPORT_MVP.md).

## V1.1 — Premier index réel (en cours)
- [x] Premier index réel : 1 088 pages sur 3 sites, défauts révélés corrigés (voir RAPPORT_MVP § 5 bis).
- [x] Jeu préliminaire de 30 requêtes à élément connu sur l'index réel.
- [x] Optimiser le stockage du graphe de liens (migration 0002 : −35 % sur l'index réel).
- [x] Ranger les listes inversées par impact (migration 0003 : 154 → 140 Mo).
- [ ] Compresser les listes inversées (codage delta par blocs), au-delà de ce que permet SQL.
- [x] Signes dans les requêtes (« utc-10 » / « UTC+10 ») : jeton signé à l'index et à la requête.
- [x] Second jeu de contrôle : 0,762 en première mesure (voir BENCHMARK) ; corrections faites.
- [x] Essai local gratuit (`essai.py`) avec notation des résultats et export des avis.
- [x] Audit des dépendances (`scripts/audit.sh`) : aucune faille connue au 11 décembre 2026.
- [ ] Essai du lanceur sous Windows et macOS.
- [ ] Troisième jeu de contrôle, plus grand (≥ 50 requêtes), pour mesurer les corrections du second.
- [ ] Jeu de jugements par des évaluateurs extérieurs à l'équipe.
- [ ] Déclasser les pages « carrefour » (accueils, éphémérides, calendriers) sur les requêtes informationnelles.
- [ ] Déployer sur un serveur avec accès Internet sortant (décision et budget du porteur du projet).
- [ ] Liste de graines : sites publics français (administrations, presse, encyclopédies, universités), dans le respect de `robots.txt`.
- [ ] Viser 100 000 puis 1 000 000 de pages ; mesurer coût disque, débit, latence (voir BENCHMARK).
- [ ] Constituer un **jeu de jugements de pertinence réel** (≥ 200 requêtes françaises annotées) et l'utiliser comme garde anti-régression.
- [ ] Purge automatique des demandes clôturées ; tableau de bord des délais de traitement.
- [ ] Validation juridique des pages légales (mentions, CGU, confidentialité).

## V1.2 — Qualité de recherche
- [x] Variantes morphologiques présentes dans l'index ajoutées à la requête (« compost » → « compostage »).
- [ ] Racinisation française complète si les mesures sur l'index réel le justifient.
- [ ] Recherche sémantique : embeddings locaux (modèle open-weight multilingue) + index vectoriel (pgvector), fusion hybride BM25 + dense.
- [ ] Apprentissage du classement (*learning to rank*) à partir des jugements, sans données personnelles.
- [ ] Meilleure détection de langue (n-grammes de caractères) et extraction du contenu principal.

## V1.3 — Montée en charge
- [ ] Moteur d'index dédié (Tantivy ou Meilisearch, évalués sur le même benchmark).
- [ ] Valkey : cache de résultats, limitation de débit partagée, file de robot distribuée.
- [ ] Plusieurs robots en parallèle, partitionnés par hôte.

## V2 — Verticales
- [ ] Knowledge : fiches à partir de données ouvertes (Wikidata, data.gouv.fr) avec sources.
- [ ] Maps : OpenStreetMap auto-hébergé (tuiles vectorielles, Nominatim).
- [ ] Shopping : flux produits publics, schema.org Product, sans affiliation cachée.
- [ ] Webmaster complet : vérification de propriété, statistiques d'exploration par site.
- [ ] IA générative déployée avec un modèle Mistral local et évaluée sur la fidélité aux sources.
