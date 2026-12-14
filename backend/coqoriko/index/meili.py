"""Adaptateur Meilisearch (auto-hébergé) pour COQORIKO Index.

Meilisearch (Meili SAS, France — licence MIT pour l'édition communautaire) sert ici de
moteur de rappel : il renvoie les documents candidats et leur score ; COQORIKO Rank
applique ensuite ses propres signaux (autorité, qualité, fraîcheur, diversité…).

Statut : adaptateur fonctionnel mais secondaire ; le moteur natif reste la référence
testée en continu. Voir docs/ARCHITECTURE.md (comparatif des moteurs).
"""
from __future__ import annotations

import json
import urllib.request

from ..db import Database
from .engine import Candidate, IndexEngine, IndexStats

INDEX_UID = "coqoriko_documents"


class MeiliEngine(IndexEngine):
    name = "meilisearch"

    def __init__(self, db: Database, url: str = "http://127.0.0.1:7700", key: str = ""):
        self.db = db
        self.url = url.rstrip("/")
        self.key = key
        self._ensured = False

    def _req(self, method: str, path: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.key:
            req.add_header("Authorization", f"Bearer {self.key}")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # jamais de proxy implicite
        with opener.open(req, timeout=10) as r:
            raw = r.read()
            return json.loads(raw) if raw else None

    def _ensure(self):
        if self._ensured:
            return
        try:
            self._req("POST", "/indexes", {"uid": INDEX_UID, "primaryKey": "id"})
        except Exception:
            pass
        self._req("PATCH", f"/indexes/{INDEX_UID}/settings", {
            "searchableAttributes": ["title", "anchor", "description", "url_text", "body"],
            "rankingRules": ["words", "typo", "proximity", "attribute", "exactness"],
        })
        self._ensured = True

    def upsert(self, doc_id: int, tokens: dict[str, list[str]], doc: dict) -> None:
        self._ensure()
        self._req("POST", f"/indexes/{INDEX_UID}/documents", [{
            "id": doc_id, "title": doc.get("title") or "", "description": doc.get("description") or "",
            "body": (doc.get("content") or "")[:50_000], "url_text": doc.get("url_text") or "",
            "anchor": doc.get("anchor") or "",
        }])

    def delete(self, doc_id: int) -> None:
        self._ensure()
        self._req("DELETE", f"/indexes/{INDEX_UID}/documents/{doc_id}")

    def candidates(self, terms: list[str], per_term_limit: int = 5000, raw_query: str = "",
                   domains: tuple[str, ...] | None = None) -> dict[int, Candidate]:
        # domains : filtré ensuite par SearchService (_passes_filters)
        self._ensure()
        res = self._req("POST", f"/indexes/{INDEX_UID}/search", {
            "q": raw_query or " ".join(terms), "limit": min(per_term_limit, 1000),
            "attributesToRetrieve": ["id"], "showRankingScore": True,
        }) or {}
        return {h["id"]: Candidate(h["id"], engine_score=float(h.get("_rankingScore") or 0)) for h in res.get("hits", [])}

    def doc_freqs(self, terms: list[str]) -> dict[str, int]:
        return {}

    def stats(self) -> IndexStats:
        n = int(self.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL", default=0))
        return IndexStats(n, {f: 1.0 for f in ("title", "desc", "body", "url", "anchor")})
