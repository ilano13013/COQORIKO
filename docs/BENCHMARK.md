# Benchmark

Deux mesures distinctes, à ne jamais confondre :
1. **Pertinence** sur un corpus de **test** (sites fictifs) — garde anti-régression, pas une mesure de qualité réelle.
2. **Performance** sur un corpus **synthétique** (texte aléatoire) — mesure de latence et de volume, pas de pertinence.

Aucune comparaison avec un autre moteur n'a été faite.

## 1. Pertinence — corpus de test

- Corpus : 23 documents indexés en explorant 2 sites fictifs (`backend/tests/fixtures/sites.py`).
- Jugements : `bench/qrels_fixture.json`, 20 requêtes (fautes de frappe, questions, navigationnel, actualité…), pertinence graduée 1–3.
- Commande : `coqoriko bench --qrels bench/qrels_fixture.json`
- Garde automatique : `backend/tests/test_relevance.py` échoue si NDCG@10 < 0,85, MRR < 0,85 ou P95 ≥ 300 ms.

| Mesure | Valeur (8 déc. 2026) |
|---|---|
| NDCG@10 | 0,9917 |
| MRR | 1,000 |
| P@5 | 0,25 |
| P@10 | 0,125 |
| Rappel@10 | 0,95 |
| Taux sans résultat | 0 % |
| Domaines distincts moyens dans le top 10 | 1,3 (le corpus n'a que 2 domaines) |
| Latence P50 / P95 / P99 | 1,5 / 4,1 / 22,1 ms |

P@5 et P@10 sont faibles **par construction** : chaque requête n'a qu'1 ou 2 documents pertinents,
donc P@5 ne peut pas dépasser 0,4. Le rappel manquant (0,95) correspond à un document secondaire
qui ne remonte pas dans le top 10 pour une requête.

## 2. Performance — corpus synthétique

- Script : `bench/loadtest.py` (base temporaire jetée après la mesure).
- Documents : texte aléatoire, vocabulaire de 60 000 pseudo-mots tirés selon une loi de Zipf,
  250 mots + titre + description par document, 2 000 hôtes.
- Requêtes : 300 requêtes de 1 à 3 mots, moitié termes très fréquents (cas défavorable), moitié termes rares.
- Machine : conteneur de développement partagé (4 vCPU virtualisés, SQLite sur disque local), un seul processus.

| Documents | Base | Postings | Taille | Indexation | P50 | P95 | P99 | Moyenne |
|---|---|---|---|---|---|---|---|---|
| 2 000 | SQLite | 0,40 M | 60 Mo | 71 doc/s | 4,8 ms | 92 ms | 190 ms | 21 ms |
| 50 000 | SQLite | 10,1 M | 1,44 Go | 55 doc/s | 62 ms | **205 ms** | 545 ms | 90 ms |

**Objectif P95 < 300 ms : atteint à 50 000 documents**, mais avec peu de marge, et le P99 le
dépasse. Les requêtes lentes sont celles composées de termes très fréquents (des milliers de
candidats à classer).

### Projection (non mesurée)
- Volume : ≈ 29 Ko par document synthétique de 250 mots ; une page réelle (souvent 500–1 000 mots
  après nettoyage) devrait coûter ≈ 60–100 Ko, soit **≈ 60–100 Go par million de pages** (SQLite ou PostgreSQL).
- Latence : le nombre de candidats par terme est plafonné (5 000), ce qui borne le coût des termes
  fréquents ; on s'attend néanmoins à dépasser 300 ms de P95 entre 100 000 et 500 000 pages avec
  l'index natif. Au-delà, prévoir : cache de résultats (Valkey), index à élagage précalculé, ou
  moteur dédié (Tantivy/Meilisearch) derrière l'abstraction `IndexEngine`.
- Ces projections doivent être remplacées par une mesure sur un index réel (feuille de route V1.1).

## Reproduire
```bash
cd backend
../.venv/bin/pytest tests/test_relevance.py -s
../.venv/bin/python ../bench/loadtest.py --docs 50000 --queries 300            # SQLite
../.venv/bin/python ../bench/loadtest.py --docs 50000 --db-url postgresql://…  # PostgreSQL
```
