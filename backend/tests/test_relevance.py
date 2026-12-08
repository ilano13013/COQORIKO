"""Garde-fou de non-régression de la pertinence sur le corpus de TEST local.

Ces seuils ne mesurent pas la qualité sur le web réel : ils empêchent qu'une modification de
l'algorithme dégrade silencieusement les résultats du corpus de référence.
"""
from __future__ import annotations

import json
from pathlib import Path

from coqoriko.bench import evaluate, load_qrels

QRELS = Path(__file__).resolve().parents[2] / "bench" / "qrels_fixture.json"
# Valeurs de référence mesurées (voir docs/BENCHMARK.md) ; tolérance pour les arrondis.
MIN_NDCG = 0.85
MIN_MRR = 0.85


def test_relevance_regression(crawled, tmp_path):
    res = evaluate(crawled.search, load_qrels(str(QRELS)))
    (tmp_path / "bench.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "detail"}, ensure_ascii=False))
    assert res["ndcg@10"] >= MIN_NDCG, res
    assert res["mrr"] >= MIN_MRR, res
    assert res["latence_p95_ms"] < 300
