"""COQORIKO Rank — autorité documentaire par analyse du graphe des liens.

Algorithme maison inspiré des méthodes de marche aléatoire sur graphe :
* graphe des pages (liens suivis uniquement, liens internes pondérés à 0,3 pour limiter
  l'auto-promotion) ;
* graphe des hôtes (un hôte ne peut voter qu'une fois pour un autre hôte) ;
* autorité finale = combinaison logarithmique normalisée des deux scores.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict

from ..bot.urls import domain_of
from ..db import Database

INTERNAL_WEIGHT = 0.3


def _pagerank(nodes: list, edges: dict, damping: float = 0.85, iters: int = 40, tol: float = 1e-9) -> dict:
    n = len(nodes)
    if n == 0:
        return {}
    pr = {v: 1.0 / n for v in nodes}
    out_w = {v: sum(w for _, w in edges.get(v, ())) for v in nodes}
    incoming = defaultdict(list)
    for src, lst in edges.items():
        for dst, w in lst:
            incoming[dst].append((src, w))
    for _ in range(iters):
        dangling = sum(pr[v] for v in nodes if out_w[v] == 0)
        new = {}
        base = (1 - damping) / n + damping * dangling / n
        for v in nodes:
            s = 0.0
            for src, w in incoming.get(v, ()):
                s += pr[src] * w / out_w[src]
            new[v] = base + damping * s
        delta = sum(abs(new[v] - pr[v]) for v in nodes)
        pr = new
        if delta < tol:
            break
    return pr


def _normalize(scores: dict) -> dict:
    if not scores:
        return {}
    n = len(scores)
    vals = {k: math.log(v * n + 1e-12) for k, v in scores.items()}
    lo, hi = min(vals.values()), max(vals.values())
    if hi - lo < 1e-9:
        return {k: 0.5 for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in vals.items()}


def compute_authority(db: Database) -> dict:
    t0 = time.time()
    docs = db.query("SELECT id, url, canonical_url, domain FROM documents WHERE indexed_at IS NOT NULL")
    by_url = {}
    for d in docs:
        by_url[d["url"]] = d["id"]
        if d["canonical_url"]:
            by_url.setdefault(d["canonical_url"], d["id"])
    dom_of_doc = {d["id"]: d["domain"] for d in docs}
    edges: dict[int, list] = defaultdict(list)
    host_edges: dict[str, set] = defaultdict(set)
    inlinks: dict[int, int] = defaultdict(int)
    for r in db.query("SELECT src_doc_id, dst_url, internal FROM links WHERE nofollow = 0"):
        dst = by_url.get(r["dst_url"])
        src = r["src_doc_id"]
        if dst is None or src not in dom_of_doc or dst == src:
            continue
        edges[src].append((dst, INTERNAL_WEIGHT if r["internal"] else 1.0))
        inlinks[dst] += 1
        sd, dd = dom_of_doc[src], dom_of_doc[dst]
        if sd != dd:
            host_edges[sd].add(dd)
    page_pr = _normalize(_pagerank([d["id"] for d in docs], edges))
    hosts = sorted({d["domain"] for d in docs} | {domain_of("http://" + h) for h in host_edges})
    host_pr = _normalize(_pagerank(hosts, {h: [(x, 1.0) for x in s] for h, s in host_edges.items()}))
    rows = []
    for d in docs:
        a = 0.6 * page_pr.get(d["id"], 0.0) + 0.4 * host_pr.get(d["domain"], 0.0)
        rows.append((round(a, 5), inlinks.get(d["id"], 0), d["id"]))
    with db.transaction():
        db.executemany("UPDATE documents SET authority = ?, inlinks_count = ? WHERE id = ?", rows)
        db.executemany("UPDATE domains SET host_rank = ? WHERE domain = ?", [(round(v, 5), h) for h, v in host_pr.items()])
    return {"documents": len(docs), "liens": sum(len(v) for v in edges.values()), "hotes": len(hosts),
            "duree_s": round(time.time() - t0, 3)}
