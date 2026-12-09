"""Évaluation objective de la pertinence (benchmark interne).

Métriques : NDCG@10, MRR, Precision@5, Precision@10, Recall@10, taux de recherches sans résultat,
diversité (domaines distincts dans le top 10), latence P50/P95/P99.

Format des jugements (``bench/qrels*.json``) :
{"name": "...", "queries": [{"q": "requête", "relevant": {"<URL complète ou chemin>": note 1..3}}]}
Une clé sans « :// » est comparée au chemin de l'URL (utile pour le corpus de test local,
dont le port change à chaque exécution).
"""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

from .config import REPO_DIR
from .metrics import percentile


def load_qrels(path: str | None = None) -> dict | None:
    p = Path(path or os.environ.get("COQORIKO_QRELS", str(REPO_DIR / "bench" / "qrels.json")))
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _grade(url: str, relevant: dict[str, int]) -> int:
    if url in relevant:
        return relevant[url]
    path = urlsplit(url).path
    return relevant.get(path, 0)


def dcg(grades: list[int]) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades))


def evaluate(search, qrels: dict, weights: dict | None = None, k: int = 10) -> dict:
    per_query = []
    lat = []
    zero = 0
    if getattr(search, "lang", None) is not None:
        search.lang.refresh()  # construction initiale hors chronométrage (faite au démarrage du serveur)
    ttl = getattr(search, "cache_ttl", 0)
    if ttl:
        search.cache_ttl = 0  # latences mesurées sans cache de résultats
    try:
        return _evaluate(search, qrels, weights, k, per_query, lat)
    finally:
        if ttl:
            search.cache_ttl = ttl


def _evaluate(search, qrels: dict, weights, k: int, per_query: list, lat: list) -> dict:
    zero = 0
    for item in qrels["queries"]:
        rel = item["relevant"]
        t0 = time.perf_counter()
        res = search.search(item["q"], per_page=k, weights=weights, record=False)
        lat.append((time.perf_counter() - t0) * 1000)
        urls = [r["url"] for r in res.results[:k]]
        grades = [_grade(u, rel) for u in urls]
        ideal = sorted(rel.values(), reverse=True)[:k]
        ndcg = dcg(grades) / dcg(ideal) if ideal and dcg(ideal) > 0 else 0.0
        rr = next((1.0 / (i + 1) for i, g in enumerate(grades) if g > 0), 0.0)
        p5 = sum(1 for g in grades[:5] if g > 0) / 5
        p10 = sum(1 for g in grades[:10] if g > 0) / 10
        nrel = sum(1 for v in rel.values() if v > 0)
        recall = sum(1 for g in grades if g > 0) / nrel if nrel else 0.0
        if not res.results:
            zero += 1
        per_query.append({"q": item["q"], "ndcg@10": round(ndcg, 4), "rr": round(rr, 4), "p@5": p5, "p@10": p10,
                          "recall@10": round(recall, 4), "domaines_top10": len({urlsplit(u).netloc for u in urls}),
                          "top": urls[:3], "corrigee": res.corrected_query})
    n = len(per_query) or 1
    lat.sort()
    return {
        "jeu": qrels.get("name", "sans nom"),
        "requetes": len(per_query),
        "ndcg@10": round(sum(x["ndcg@10"] for x in per_query) / n, 4),
        "mrr": round(sum(x["rr"] for x in per_query) / n, 4),
        "p@5": round(sum(x["p@5"] for x in per_query) / n, 4),
        "p@10": round(sum(x["p@10"] for x in per_query) / n, 4),
        "recall@10": round(sum(x["recall@10"] for x in per_query) / n, 4),
        "taux_sans_resultat": round(zero / n, 4),
        "diversite_moyenne_top10": round(sum(x["domaines_top10"] for x in per_query) / n, 2),
        "latence_p50_ms": percentile(lat, 0.5), "latence_p95_ms": percentile(lat, 0.95),
        "latence_p99_ms": percentile(lat, 0.99),
        "detail": per_query,
    }
