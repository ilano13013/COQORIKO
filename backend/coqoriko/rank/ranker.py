"""COQORIKO Rank — fonction de classement configurable et explicable.

score = Σ poids_i × signal_i, avec :
* bm25      : pertinence lexicale BM25F multi-champs (titre, description, ancres, URL, corps), normalisée ;
* coverage  : proportion des termes de la requête présents ;
* title     : proportion des termes présents dans le titre ;
* phrase    : présence de l'expression exacte (titre > corps) ;
* proximity : proximité des termes dans le corps ;
* authority : autorité issue du graphe des liens (rank/authority.py) ;
* quality   : qualité documentaire (rank/quality.py) ;
* freshness : fraîcheur (décroissance exponentielle, demi-vie adaptée à l'intention) ;
* spam      : pénalité (signaux COQORIKO Shield) ;
* url_depth : préférence pour les URL courtes / pages d'accueil ;
* navigational : correspondance avec le site recherché.
Puis diversification : chaque résultat supplémentaire d'un même domaine est atténué.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..index.engine import FIELDS, Candidate, IndexStats

DEFAULT_WEIGHTS: dict[str, float] = {
    "bm25": 1.0,
    "coverage": 0.6,
    "title": 0.45,
    "title_match": 0.5,
    "phrase": 0.35,
    "proximity": 0.25,
    "authority": 0.35,
    "quality": 0.25,
    "freshness": 0.08,
    "spam": -1.2,
    "url_depth": 0.08,
    "navigational": 1.5,
    "diversity_decay": 0.7,
    "synonym_factor": 0.4,
    "k1": 1.2,
    "w_title": 2.5,
    "w_desc": 1.2,
    "w_body": 1.0,
    "w_url": 1.5,
    "w_anchor": 2.0,
    "b_title": 0.4,
    "b_desc": 0.5,
    "b_body": 0.75,
    "b_url": 0.3,
    "b_anchor": 0.6,
}

WEIGHT_DOC = {
    "bm25": "Pertinence lexicale BM25F (normalisée)",
    "coverage": "Proportion des termes de la requête trouvés",
    "title": "Termes présents dans le titre",
    "title_match": "Titre composé des seuls termes de la requête (« République » pour « république »)",
    "phrase": "Expression exacte retrouvée",
    "proximity": "Proximité des termes dans le texte",
    "authority": "Autorité (graphe des liens)",
    "quality": "Qualité documentaire",
    "freshness": "Fraîcheur",
    "spam": "Pénalité spam (négative)",
    "url_depth": "Préférence pour les URL courtes",
    "navigational": "Correspondance navigationnelle",
    "diversity_decay": "Atténuation par résultat supplémentaire d'un même domaine (0–1)",
    "synonym_factor": "Poids d'un synonyme par rapport au terme saisi",
}


@dataclass
class Scored:
    doc_id: int
    score: float
    features: dict[str, float] = field(default_factory=dict)
    doc: dict = field(default_factory=dict)


def idf(n_docs: int, df: int) -> float:
    return math.log(1 + (n_docs - df + 0.5) / (df + 0.5))


def bm25f(c: Candidate, doc: dict, term_weights: dict[str, float], dfs: dict[str, int], st: IndexStats,
          w: dict[str, float]) -> float:
    k1 = w["k1"]
    total = 0.0
    for t, qw in term_weights.items():
        p = c.postings.get(t)
        if p is None:
            continue
        tf = 0.0
        for f in FIELDS:
            tff = getattr(p, f"tf_{f}")
            if not tff:
                continue
            ln = doc.get(f"len_{f}") or 0
            avg = st.avg_len.get(f, 1.0) or 1.0
            b = w[f"b_{f}"]
            tf += w[f"w_{f}"] * tff / (1 - b + b * ln / avg)
        total += qw * idf(st.n_docs, dfs.get(t, 1)) * tf / (k1 + tf)
    return total


def freshness(doc: dict, half_life_days: float) -> float:
    ts = doc.get("published_at") or doc.get("modified_at")
    if not ts:
        return 0.0
    age_days = max(0.0, (time.time() - ts) / 86400)
    return 0.5 ** (age_days / half_life_days)


def url_depth_score(url: str) -> float:
    p = urlsplit(url)
    segs = [s for s in p.path.split("/") if s]
    return 1.0 / (1 + len(segs) + (1 if p.query else 0))


def merge_weights(custom: dict | None) -> dict[str, float]:
    w = dict(DEFAULT_WEIGHTS)
    for k, v in (custom or {}).items():
        if k in w:
            try:
                w[k] = float(v)
            except (TypeError, ValueError):
                pass
    return w


def diversify(items: list[Scored], decay: float) -> list[Scored]:
    """Réordonnancement glouton : le k-ième résultat d'un même domaine voit son score multiplié par decay^k."""
    remaining = list(items)
    out: list[Scored] = []
    seen: dict[str, int] = {}
    while remaining:
        best_i, best_v = 0, -1e18
        for i, s in enumerate(remaining[:200]):
            k = seen.get(s.doc.get("domain", ""), 0)
            v = s.score * (decay ** k) if s.score > 0 else s.score - k
            if v > best_v:
                best_i, best_v = i, v
        s = remaining.pop(best_i)
        d = s.doc.get("domain", "")
        if seen.get(d, 0):
            s.features["diversity_penalty"] = round(s.score - best_v, 4)
        seen[d] = seen.get(d, 0) + 1
        out.append(s)
        if len(out) >= 200:
            out.extend(remaining)
            break
    return out
