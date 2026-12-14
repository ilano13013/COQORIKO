"""Wikipédia interrogée en direct par l'API publique de Wikimédia (gratuite, contenus sous CC BY-SA 4.0).

Rien n'est stocké sur le disque : les réponses sont gardées quelques minutes en mémoire pour ménager
l'API, puis oubliées. Les requêtes partent du serveur COQORIKO (pas du navigateur) : Wikimédia reçoit
la recherche, mais ni l'adresse IP ni les cookies de l'internaute. Les vignettes passent par
/api/wiki/vignette pour la même raison.

API utilisées (documentation : https://api.wikimedia.org et https://www.mediawiki.org/wiki/API:REST_API) :
- recherche     : https://{lang}.wikipedia.org/w/rest.php/v1/search/page?q=…&limit=…
- résumé        : https://{lang}.wikipedia.org/api/rest_v1/page/summary/{titre}
- à la une      : https://{lang}.wikipedia.org/api/rest_v1/feed/featured/{AAAA}/{MM}/{JJ}
"""
from __future__ import annotations

import html
import json
import logging
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Any, Callable

log = logging.getLogger("coqoriko.wikipedia")

THUMB_HOST = "upload.wikimedia.org"
LICENCE = {"nom": "CC BY-SA 4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/deed.fr"}
_TAG = re.compile(r"<[^>]+>")
_MATCH = re.compile(r'<span class="searchmatch">(.*?)</span>', re.S)
_PAREN = re.compile(r"\s*\([^)]*\)\s*$")
_LINK = re.compile(r'<a [^>]*href="\./([^"#?]+)[^"]*"[^>]*>(.*?)</a>', re.S)

Fetch = Callable[[str, float], tuple[bytes, str]]


class _TTLCache:
    def __init__(self, size: int, ttl: float):
        self.size, self.ttl = size, ttl
        self._d: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        with self._lock:
            hit = self._d.get(key)
            if not hit or hit[0] < time.monotonic():
                return None
            self._d.move_to_end(key)
            return hit[1]

    def put(self, key: str, value: Any, ttl: float | None = None) -> None:
        with self._lock:
            self._d[key] = (time.monotonic() + (ttl or self.ttl), value)
            self._d.move_to_end(key)
            while len(self._d) > self.size:
                self._d.popitem(last=False)


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", s))


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub("", fragment or ""))).strip()


def segments(excerpt: str) -> list[dict]:
    """Extrait HTML de Wikipédia (<span class="searchmatch">) → segments {t, h} comme pour l'index local."""
    parts = _MATCH.split(excerpt or "")  # pairs : texte ordinaire ; impairs : mots trouvés
    out: list[dict] = []
    for i, part in enumerate(parts):
        t = re.sub(r"\s+", " ", html.unescape(_TAG.sub("", part)))
        if t.strip() or (t and out):
            out.append({"t": t, "h": bool(i % 2)})
    if out:
        out[0]["t"] = out[0]["t"].lstrip()
        last = out[-1]["t"].rstrip()
        out[-1]["t"] = last if last.endswith((".", "…", "!", "?")) else last + "…"
    return [o for o in out if o["t"]]


def _default_fetch(ua: str) -> Fetch:
    def fetch(url: str, timeout: float) -> tuple[bytes, str]:
        req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json, image/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (hôtes fixes, voir appelants)
            return r.read(4 * 1024 * 1024), r.headers.get("Content-Type", "")
    return fetch


class Wikipedia:
    def __init__(self, lang: str = "fr", user_agent: str = "COQORIKO", enabled: bool = True,
                 fetch: Fetch | None = None, timeout: float = 3.0):
        self.lang = re.sub(r"[^a-z-]", "", lang) or "fr"
        self.base = f"https://{self.lang}.wikipedia.org"
        self.enabled = enabled
        self.timeout = timeout
        self._fetch = fetch or _default_fetch(user_agent)
        self._json = _TTLCache(512, 900)
        self._thumbs = _TTLCache(256, 3600)
        self._pause_until = 0.0  # après un refus (429/5xx), on laisse l'API respirer une minute

    # ------------------------------------------------------------------ accès
    def _get_json(self, url: str, ttl: float | None = None) -> Any:
        hit = self._json.get(url)
        if hit is not None:
            return hit
        if not self.enabled or time.monotonic() < self._pause_until:
            return None
        try:
            body, _ = self._fetch(url, self.timeout)
            data = json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                self._json.put(url, {}, ttl)
                return {}
            log.warning("Wikipédia indisponible (%s) : pause d'une minute", e.code)
            self._pause_until = time.monotonic() + 60
            return None
        except Exception as e:  # réseau coupé, délai dépassé, réponse illisible
            log.warning("Wikipédia injoignable : %s", e)
            self._pause_until = time.monotonic() + 20
            return None
        self._json.put(url, data, ttl)
        return data

    def page_url(self, key: str) -> str:
        path = urllib.parse.quote(key.replace(" ", "_"), safe="_()-,.:'")
        return f"{self.base}/wiki/{path}"

    @staticmethod
    def thumb(src: str | None) -> str | None:
        if not src:
            return None
        if src.startswith("//"):
            src = "https:" + src
        u = urllib.parse.urlsplit(src)
        if u.scheme != "https" or u.hostname != THUMB_HOST:
            return None
        return "/api/wiki/vignette?src=" + urllib.parse.quote(src, safe="")

    # --------------------------------------------------------------- recherche
    def search(self, q: str, limit: int = 8) -> list[dict]:
        q = q.strip()[:300]
        if not q:
            return []
        url = f"{self.base}/w/rest.php/v1/search/page?" + urllib.parse.urlencode({"q": q, "limit": max(1, min(limit, 20))})
        data = self._get_json(url) or {}
        out = []
        for p in data.get("pages") or []:
            key = p.get("key") or p.get("title") or ""
            if not key:
                continue
            title = p.get("title") or key.replace("_", " ")
            th = p.get("thumbnail") or {}
            out.append({
                "url": self.page_url(key), "title": title, "description": p.get("description") or "",
                "snippet_segments": segments(p.get("excerpt") or ""), "thumbnail": self.thumb(th.get("url")),
                "matched_title": p.get("matched_title"), "domain": f"{self.lang}.wikipedia.org",
            })
        return out

    def summary(self, title: str) -> dict | None:
        url = f"{self.base}/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"), safe="")
        d = self._get_json(url) or {}
        if not d.get("extract") or d.get("type") == "disambiguation":
            return None
        th = d.get("originalimage") if (d.get("thumbnail") or {}).get("width", 0) < 240 else d.get("thumbnail")
        th = th or d.get("thumbnail") or {}
        page = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or self.page_url(d.get("title") or title)
        return {"title": d.get("title") or title, "description": d.get("description") or "", "extract": d.get("extract"),
                "url": page, "image": self.thumb(th.get("source")), "image_ratio": _ratio(th)}

    def lookup(self, q: str) -> dict:
        """Résultats Wikipédia + fiche d'identité quand le premier article correspond clairement à la recherche."""
        results = self.search(q, 8)
        panel = None
        if results:
            fq = _fold(q)
            for r in results[:2]:
                names = {_fold(r["title"]), _fold(_PAREN.sub("", r["title"])), _fold(r.get("matched_title") or "")}
                if fq and fq in names:
                    panel = self.summary(r["title"])
                    break
        return {"source": "Wikipédia", "licence": LICENCE, "results": results, "panel": panel}

    # ------------------------------------------------------------------ à la une
    def featured(self, day: time.struct_time | None = None) -> dict:
        day = day or time.gmtime()
        url = f"{self.base}/api/rest_v1/feed/featured/{day.tm_year:04d}/{day.tm_mon:02d}/{day.tm_mday:02d}"
        d = self._get_json(url, ttl=3600) or {}
        most = []
        for a in ((d.get("mostread") or {}).get("articles") or []):
            title = (a.get("titles") or {}).get("normalized") or a.get("normalizedtitle") or a.get("title", "").replace("_", " ")
            if not title or (a.get("namespace") or {}).get("id", 0) != 0 or title.startswith(("Spécial:", "Special:")):
                continue
            most.append({"title": title, "description": a.get("description") or "", "views": a.get("views"),
                         "image": self.thumb((a.get("thumbnail") or {}).get("source"))})
            if len(most) >= 8:
                break
        img = d.get("image") or {}
        image = None
        if img.get("thumbnail"):
            image = {"title": (img.get("title") or "").replace("Fichier:", "").replace("File:", ""),
                     "description": text_of((img.get("description") or {}).get("html") or (img.get("description") or {}).get("text") or ""),
                     "artist": text_of((img.get("artist") or {}).get("html") or (img.get("artist") or {}).get("text") or ""),
                     "licence": (img.get("license") or {}).get("type") or "",
                     "image": self.thumb((img.get("thumbnail") or {}).get("source")), "url": img.get("file_page") or ""}
        tfa = None
        if (d.get("tfa") or {}).get("extract"):
            t = d["tfa"]
            tfa = {"title": (t.get("titles") or {}).get("normalized") or t.get("normalizedtitle") or t.get("title", "").replace("_", " "),
                   "extract": t.get("extract"), "image": self.thumb((t.get("thumbnail") or {}).get("source"))}
        news = [{"text": text_of(n.get("story") or ""),
                 "links": [l for l in (m.group(1) for m in _LINK.finditer(n.get("story") or ""))][:3]}
                for n in (d.get("news") or [])[:4] if n.get("story")]
        for n in news:
            n["links"] = [urllib.parse.unquote(k).replace("_", " ") for k in n["links"]]
        onthisday = [{"year": e.get("year"), "text": e.get("text") or "",
                      "title": ((e.get("pages") or [{}])[0].get("titles") or {}).get("normalized")}
                     for e in (d.get("onthisday") or [])[:5]]
        return {"source": "Wikipédia", "licence": LICENCE, "date": f"{day.tm_mday:02d}/{day.tm_mon:02d}/{day.tm_year}",
                "lus": most, "image": image, "article": tfa, "actualites": news, "ce_jour": onthisday}

    # ------------------------------------------------------------------ vignettes
    def thumbnail_bytes(self, src: str) -> tuple[bytes, str] | None:
        u = urllib.parse.urlsplit(src)
        if u.scheme != "https" or u.hostname != THUMB_HOST or u.port not in (None, 443) or not u.path.startswith("/wikipedia/"):
            return None
        hit = self._thumbs.get(src)
        if hit is not None:
            return hit
        if not self.enabled:
            return None
        try:
            body, ctype = self._fetch(src, self.timeout + 2)
        except Exception as e:
            log.info("vignette indisponible : %s", e)
            return None
        if not ctype.startswith("image/") or ctype.startswith("image/svg"):
            return None
        self._thumbs.put(src, (body, ctype))
        return body, ctype


def _ratio(th: dict) -> float | None:
    w, h = th.get("width"), th.get("height")
    return round(w / h, 3) if w and h else None
