"""Chaîne d'indexation : nettoyage → déduplication → évaluation qualité → stockage → listes inversées."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from ..bot.dedup import bands, content_hash, hamming, simhash, to_signed
from ..bot.extract import Extracted
from ..bot.urls import domain_of
from ..db import Database, url_hash
from ..rank.quality import assess
from .engine import IndexEngine, tokenize_fields

NEAR_DUP_DISTANCE = 3


@dataclass
class IndexOutcome:
    status: str  # indexed | updated | unchanged | duplicate | near-duplicate | skipped
    doc_id: int | None = None
    duplicate_of: str | None = None
    detail: str = ""


def url_text(url: str) -> str:
    p = urlsplit(url)
    host = (p.hostname or "").replace("www.", "")
    return " ".join([host.replace(".", " "), re.sub(r"[/_\-.+]", " ", unquote(p.path))])


TLD_COUNTRY = {"fr": "FR", "be": "BE", "ch": "CH", "ca": "CA", "lu": "LU", "de": "DE", "es": "ES", "it": "IT",
               "uk": "GB", "nl": "NL", "pt": "PT", "ma": "MA", "sn": "SN", "tn": "TN", "dz": "DZ"}


class Indexer:
    def __init__(self, db: Database, engine: IndexEngine):
        self.db = db
        self.engine = engine

    def _anchors_for(self, url: str) -> str:
        rows = self.db.query(
            "SELECT anchor FROM links WHERE dst_hash = ? AND dst_url = ? AND nofollow = 0 AND anchor IS NOT NULL "
            "AND anchor <> '' LIMIT 50",
            (url_hash(url), url),
        )
        return " ".join(r["anchor"] for r in rows)[:5000]

    def _preference(self, url: str) -> tuple:
        inl = self.db.scalar("SELECT COUNT(DISTINCT src_doc_id) AS n FROM links WHERE dst_hash = ? AND dst_url = ? "
                             "AND nofollow = 0", (url_hash(url), url), 0)
        return (int(inl), -len(url))

    def _find_near_duplicate(self, sh: int, exclude_id: int | None) -> dict | None:
        cands: set[int] = set()
        for b, v in bands(sh):
            for r in self.db.query("SELECT doc_id FROM simhash_bands WHERE band = ? AND value = ?", (b, v)):
                if r["doc_id"] != exclude_id:
                    cands.add(r["doc_id"])
            if len(cands) > 500:
                break
        if not cands:
            return None
        rows = self.db.query(
            f"SELECT id, url, simhash FROM documents WHERE id IN ({self.db.in_clause(list(cands))}) AND indexed_at IS NOT NULL",
            list(cands),
        )
        for r in rows:
            if r["simhash"] is not None and hamming(r["simhash"], sh) <= NEAR_DUP_DISTANCE:
                return r
        return None

    def index(self, ex: Extracted, *, http_status: int = 200, etag: str | None = None,
              last_modified: str | None = None, content_type: str = "text/html") -> IndexOutcome:
        url = ex.url
        text = ex.text or ""
        if not (ex.title or text.strip()):
            return IndexOutcome("skipped", detail="document vide")
        if self.db.query_one("SELECT url FROM url_blocklist WHERE url = ?", (url,)):
            return IndexOutcome("skipped", detail="URL déréférencée")
        existing = self.db.query_one("SELECT id, content_hash, title, description FROM documents WHERE url = ?", (url,))
        h = content_hash(ex.title + "\n" + text)
        if existing and existing["content_hash"] == h and existing["title"] == ex.title \
                and (existing["description"] or "") == ex.description:
            self.db.execute("UPDATE documents SET crawled_at = ?, http_status = ?, etag = ?, last_modified = ? WHERE id = ?",
                            (time.time(), http_status, etag, last_modified, existing["id"]))
            return IndexOutcome("unchanged", existing["id"])
        exclude = existing["id"] if existing else None
        dup = self.db.query_one(
            "SELECT id, url FROM documents WHERE content_hash = ? AND indexed_at IS NOT NULL AND id <> ?",
            (h, exclude if exclude is not None else -1),
        )
        if dup:
            # Choix de la version de référence : plus de liens entrants, puis URL la plus courte
            if self._preference(url) > self._preference(dup["url"]):
                self.remove_doc(dup["id"])
                self.db.execute("UPDATE frontier SET status = 'duplicate' WHERE url = ?", (dup["url"],))
            else:
                if existing:
                    self.remove_doc(existing["id"])
                return IndexOutcome("duplicate", duplicate_of=dup["url"])
        sh = to_signed(simhash(ex.title + " " + text))
        near = self._find_near_duplicate(sh, exclude) if len(text) > 200 else None
        if near:
            if self._preference(url) > self._preference(near["url"]):
                self.remove_doc(near["id"])
                self.db.execute("UPDATE frontier SET status = 'duplicate' WHERE url = ?", (near["url"],))
            else:
                if existing:
                    self.remove_doc(existing["id"])
                return IndexOutcome("near-duplicate", duplicate_of=near["url"])

        src_reg = domain_of(url)
        external = sum(1 for l in ex.links if domain_of(l.url) != src_reg)
        quality, spam, _signals = assess(ex.title, ex.description, text, url, len(ex.links), len(ex.headings),
                                         ex.paragraphs, bool(ex.structured), ex.lang, external)
        anchor = self._anchors_for(url)
        utext = url_text(url)
        tokens = tokenize_fields(ex.title, ex.description, text, utext, anchor)
        dom = domain_of(url)
        tld = dom.split(":")[0].rsplit(".", 1)[-1]
        country = TLD_COUNTRY.get(tld)
        now = time.time()
        values = dict(
            canonical_url=ex.canonical or url, domain=dom, title=ex.title, description=ex.description,
            content=text, lang=ex.lang, country=country, published_at=ex.published_at, modified_at=ex.modified_at,
            crawled_at=now, indexed_at=now, content_type=content_type, category=ex.category,
            keywords=", ".join(ex.keywords), headings=json.dumps(ex.headings[:30], ensure_ascii=False),
            images=json.dumps(ex.images[:30], ensure_ascii=False), videos=json.dumps(ex.videos[:10], ensure_ascii=False),
            structured=json.dumps(ex.structured[:10], ensure_ascii=False)[:20000],
            outlinks_count=len(ex.links), content_hash=h, simhash=sh, quality=quality, spam_score=spam,
            len_title=len(tokens["title"]), len_desc=len(tokens["desc"]), len_body=len(tokens["body"]),
            len_url=len(tokens["url"]), len_anchor=len(tokens["anchor"]), nosnippet=1 if ex.nosnippet else 0,
            http_status=http_status, etag=etag, last_modified=last_modified, word_count=ex.word_count,
        )
        cols = list(values)
        with self.db.transaction():
            if existing:
                doc_id = existing["id"]
                self.db.execute(f"UPDATE documents SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
                                [values[c] for c in cols] + [doc_id])
                status = "updated"
            else:
                doc_id = self.db.insert(
                    f"INSERT INTO documents(url, {', '.join(cols)}) VALUES (?, {', '.join('?' for _ in cols)})",
                    [url] + [values[c] for c in cols],
                )
                status = "indexed"
            self.db.execute("DELETE FROM simhash_bands WHERE doc_id = ?", (doc_id,))
            if len(text) > 200:
                self.db.executemany("INSERT INTO simhash_bands(band, value, doc_id) VALUES (?, ?, ?)",
                                    [(b, v, doc_id) for b, v in bands(sh)])
            self.db.execute("DELETE FROM links WHERE src_doc_id = ?", (doc_id,))
            src_reg = dom
            self.db.executemany(
                "INSERT INTO links(src_doc_id, dst_hash, dst_url, anchor, nofollow, internal) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(src_doc_id, dst_hash) DO NOTHING",
                [(doc_id, url_hash(l.url), l.url, l.anchor[:200], 1 if l.nofollow else 0,
                  1 if domain_of(l.url) == src_reg else 0)
                 for l in ex.links],
            )
            self.db.execute("DELETE FROM images WHERE doc_id = ?", (doc_id,))
            self.db.executemany(
                "INSERT INTO images(doc_id, url, alt, width, height) VALUES (?, ?, ?, ?, ?) ON CONFLICT(doc_id, url) DO NOTHING",
                [(doc_id, im["url"], im.get("alt") or "", im.get("width"), im.get("height")) for im in ex.images[:30]],
            )
        doc_for_engine = dict(values, url=url, url_text=utext, anchor=anchor)
        self.engine.upsert(doc_id, tokens, doc_for_engine)
        return IndexOutcome(status, doc_id)

    def rebuild_all(self, progress=None) -> int:
        """Reconstruit l'index inversé à partir des documents stockés (sans nouvelle exploration).

        À utiliser après une évolution de l'analyse du texte ; intègre aussi les textes d'ancre des
        liens découverts après la première indexation d'une page."""
        n, last = 0, 0
        while True:
            rows = self.db.query("SELECT * FROM documents WHERE id > ? ORDER BY id LIMIT 200", (last,))
            if not rows:
                break
            for d in rows:
                last = d["id"]
                utext, anchor = url_text(d["url"]), self._anchors_for(d["url"])
                tokens = tokenize_fields(d["title"] or "", d["description"] or "", d["content"] or "", utext, anchor)
                self.engine.upsert(d["id"], tokens, dict(d, url_text=utext, anchor=anchor))
                n += 1
            if progress:
                progress(n)
        return n

    def remove_doc(self, doc_id: int) -> None:
        self.engine.delete(doc_id)
        with self.db.transaction():
            self.db.execute("DELETE FROM simhash_bands WHERE doc_id = ?", (doc_id,))
            self.db.execute("DELETE FROM links WHERE src_doc_id = ?", (doc_id,))
            self.db.execute("DELETE FROM images WHERE doc_id = ?", (doc_id,))
            self.db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    def remove_url(self, url: str) -> bool:
        row = self.db.query_one("SELECT id FROM documents WHERE url = ?", (url,))
        if not row:
            return False
        self.remove_doc(row["id"])
        return True
