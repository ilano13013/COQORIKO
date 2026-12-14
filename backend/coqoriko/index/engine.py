"""COQORIKO Index — abstraction du moteur d'indexation et moteur natif.

Le moteur natif stocke de véritables listes inversées (terme → documents, fréquences par
champ) dans la base relationnelle. Les listes sont lues par impact décroissant, ce qui
borne le coût d'une requête même lorsque l'index grossit. Le classement (BM25F et
signaux complémentaires) est réalisé par COQORIKO Rank, indépendamment du moteur.

Un adaptateur Meilisearch (``index/meili.py``) implémente la même interface ; le choix
se fait par ``COQORIKO_INDEX_ENGINE``.
"""
from __future__ import annotations

import math
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field

from ..db import Database
from ..text import analyze, compound_joins, signed_tokens

FIELDS = ("title", "desc", "body", "url", "anchor")
MAX_BODY_TOKENS = 20_000


@dataclass
class Posting:
    tf_title: int = 0
    tf_desc: int = 0
    tf_body: int = 0
    tf_url: int = 0
    tf_anchor: int = 0
    first_pos: int = 0


@dataclass
class Candidate:
    doc_id: int
    postings: dict[str, Posting] = field(default_factory=dict)
    engine_score: float | None = None


@dataclass
class IndexStats:
    n_docs: int
    avg_len: dict[str, float]


def tokenize_fields(title: str, description: str, body: str, url_text: str, anchor: str) -> dict[str, list[str]]:
    body_part = (body or "")[: MAX_BODY_TOKENS * 12]
    return {
        "title": analyze(title) + compound_joins(title) + signed_tokens(title),
        "desc": analyze(description) + compound_joins(description) + signed_tokens(description),
        "body": analyze(body, max_tokens=MAX_BODY_TOKENS) + compound_joins(body_part) + signed_tokens(body_part),
        "url": analyze(url_text),
        "anchor": analyze(anchor, max_tokens=2000),
    }


def build_postings(tokens: dict[str, list[str]]) -> dict[str, Posting]:
    post: dict[str, Posting] = defaultdict(Posting)
    for f in FIELDS:
        for i, t in enumerate(tokens[f]):
            p = post[t]
            setattr(p, f"tf_{f}", getattr(p, f"tf_{f}") + 1)
            if f == "body" and p.first_pos == 0:
                p.first_pos = i + 1
    return post


def impact(p: Posting) -> float:
    """Score statique d'un couple (terme, document) servant à ordonner les listes inversées."""
    return round(3.0 * min(p.tf_title, 3) + 1.5 * min(p.tf_desc, 3) + 2.0 * min(p.tf_anchor, 5)
                 + 1.5 * min(p.tf_url, 2) + math.log1p(p.tf_body) + (0.5 if 0 < p.first_pos <= 50 else 0.0), 4)


class IndexEngine(ABC):
    name = "abstract"

    @abstractmethod
    def upsert(self, doc_id: int, tokens: dict[str, list[str]], doc: dict) -> None: ...

    @abstractmethod
    def delete(self, doc_id: int) -> None: ...

    @abstractmethod
    def candidates(self, terms: list[str], per_term_limit: int = 5000, raw_query: str = "",
                   domains: tuple[str, ...] | None = None) -> dict[int, Candidate]: ...

    @abstractmethod
    def doc_freqs(self, terms: list[str]) -> dict[str, int]: ...

    @abstractmethod
    def stats(self) -> IndexStats: ...

    def vocabulary(self, limit: int = 200_000) -> list[tuple[str, int]]:
        return []


class NativeEngine(IndexEngine):
    name = "native"

    def __init__(self, db: Database):
        self.db = db
        self._stats: IndexStats | None = None
        self._stats_ts = 0.0

    def upsert(self, doc_id: int, tokens: dict[str, list[str]], doc: dict) -> None:
        post = build_postings(tokens)
        with self.db.transaction():
            old_terms = {r["term"] for r in self.db.query("SELECT term FROM postings WHERE doc_id = ?", (doc_id,))}
            self.db.execute("DELETE FROM postings WHERE doc_id = ?", (doc_id,))
            self.db.executemany(
                "INSERT INTO postings(term, doc_id, tf_title, tf_desc, tf_body, tf_url, tf_anchor, first_pos, impact) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(t, doc_id, p.tf_title, p.tf_desc, p.tf_body, p.tf_url, p.tf_anchor, p.first_pos, impact(p))
                 for t, p in post.items()],
            )
            new_terms = set(post)
            removed = old_terms - new_terms
            added = new_terms - old_terms
            if removed:
                self.db.executemany("UPDATE terms SET df = df - 1 WHERE term = ?", [(t,) for t in removed])
            if added:
                self.db.executemany(
                    "INSERT INTO terms(term, df) VALUES (?, 1) ON CONFLICT(term) DO UPDATE SET df = terms.df + 1",
                    [(t,) for t in added],
                )
        self._stats = None

    def delete(self, doc_id: int) -> None:
        with self.db.transaction():
            old_terms = [r["term"] for r in self.db.query("SELECT term FROM postings WHERE doc_id = ?", (doc_id,))]
            self.db.execute("DELETE FROM postings WHERE doc_id = ?", (doc_id,))
            if old_terms:
                self.db.executemany("UPDATE terms SET df = df - 1 WHERE term = ?", [(t,) for t in old_terms])
        self._stats = None

    def candidates(self, terms: list[str], per_term_limit: int = 5000, raw_query: str = "",
                   domains: tuple[str, ...] | None = None) -> dict[int, Candidate]:
        """``domains`` : recherche limitée à ces sites (espaces clients). Le filtre est appliqué
        avant la limite par terme, sinon les pages d'un petit site seraient évincées par le reste du web."""
        out: dict[int, Candidate] = {}
        if domains:
            from ..espaces import domain_sql

            cond, dparams = domain_sql(domains, "d.domain")
        for t in dict.fromkeys(terms):
            if domains:
                rows = self.db.query(
                    "SELECT p.doc_id, p.tf_title, p.tf_desc, p.tf_body, p.tf_url, p.tf_anchor, p.first_pos FROM postings p "
                    f"JOIN documents d ON d.id = p.doc_id WHERE p.term = ? AND {cond} ORDER BY p.impact DESC LIMIT ?",
                    (t, *dparams, per_term_limit),
                )
            else:
                rows = self.db.query(
                    "SELECT doc_id, tf_title, tf_desc, tf_body, tf_url, tf_anchor, first_pos FROM postings "
                    "WHERE term = ? ORDER BY impact DESC LIMIT ?",
                    (t, per_term_limit),
                )
            for r in rows:
                c = out.get(r["doc_id"])
                if c is None:
                    c = out[r["doc_id"]] = Candidate(r["doc_id"])
                c.postings[t] = Posting(r["tf_title"], r["tf_desc"], r["tf_body"], r["tf_url"], r["tf_anchor"], r["first_pos"])
        return out

    def doc_freqs(self, terms: list[str]) -> dict[str, int]:
        if not terms:
            return {}
        rows = self.db.query(f"SELECT term, df FROM terms WHERE term IN ({self.db.in_clause(terms)})", list(terms))
        return {r["term"]: r["df"] for r in rows}

    def stats(self) -> IndexStats:
        if self._stats is not None and time.time() - self._stats_ts < 30:
            return self._stats
        r = self.db.query_one(
            "SELECT COUNT(*) AS n, AVG(len_title) AS t, AVG(len_desc) AS d, AVG(len_body) AS b, AVG(len_url) AS u, "
            "AVG(len_anchor) AS a FROM documents WHERE indexed_at IS NOT NULL"
        ) or {}
        self._stats = IndexStats(
            int(r.get("n") or 0),
            {"title": float(r.get("t") or 1) or 1, "desc": float(r.get("d") or 1) or 1, "body": float(r.get("b") or 1) or 1,
             "url": float(r.get("u") or 1) or 1, "anchor": float(r.get("a") or 1) or 1},
        )
        self._stats_ts = time.time()
        return self._stats

    def vocabulary(self, limit: int = 200_000) -> list[tuple[str, int]]:
        return [(r["term"], r["df"]) for r in
                self.db.query("SELECT term, df FROM terms WHERE df > 0 ORDER BY df DESC LIMIT ?", (limit,))]


def make_engine(db: Database, name: str = "native", **kw) -> IndexEngine:
    if name == "native":
        return NativeEngine(db)
    if name == "meilisearch":
        from .meili import MeiliEngine

        return MeiliEngine(db, **kw)
    raise ValueError(f"moteur d'index inconnu : {name}")
