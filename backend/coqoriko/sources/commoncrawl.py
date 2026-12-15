"""Import de pages depuis Common Crawl (archive publique et gratuite du web, https://commoncrawl.org).

Au lieu d'attendre le robot (une page par seconde et par site), COQORIKO lit les pages qu'a déjà
archivées Common Crawl, puis les fait passer par exactement le même traitement que l'exploration :
robots.txt *actuel* du site (vérifié en direct), noindex, plafond par site, doublons, liens, langue.

Seuls les fichiers publics de data.commoncrawl.org sont utilisés, par requêtes partielles (Range) :
- l'index de second niveau (cluster.idx, trié par adresse) est parcouru par dichotomie : quelques Ko ;
- seuls les blocs d'index du site demandé sont lus (environ 200 Ko chacun) ;
- chaque page est extraite de son fichier WARC par une requête partielle (quelques dizaines de Ko).
Le serveur d'index interactif (index.commoncrawl.org) n'est pas nécessaire : il est souvent saturé.

Conditions d'utilisation : https://commoncrawl.org/terms-of-use — les droits sur les pages restent
à leurs auteurs ; COQORIKO n'en conserve que ce que conserve son propre robot (texte pour l'index et extrait).
"""
from __future__ import annotations

import gzip
import http.client
import json
import logging
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from typing import Callable, Iterator
from urllib.parse import urlsplit

log = logging.getLogger("coqoriko.commoncrawl")

DATA = "https://data.commoncrawl.org"
_CRAWL = re.compile(r"CC-MAIN-(\d{4})-(\d{2})")
HTML_TYPES = ("text/html", "application/xhtml+xml")

RangeFetch = Callable[[str, int | None, int | None], bytes]


def surt_host(host: str) -> str:
    """www.service-public.fr → fr,service-public (forme SURT utilisée par l'index de Common Crawl)."""
    host = host.strip().lower().rstrip(".")
    host = host.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return ",".join(reversed(host.split(".")))


@dataclass
class Record:
    url: str
    timestamp: str
    filename: str
    offset: int
    length: int
    languages: str = ""

    @property
    def depth(self) -> tuple[int, int, int]:
        u = urlsplit(self.url)
        return (len([p for p in u.path.split("/") if p]), 1 if u.query else 0, len(self.url))


@dataclass
class ArchivedPage:
    url: str
    status: int
    headers: dict
    body: bytes
    truncated: bool = False


class _KeepAlive:
    """Connexions HTTPS réutilisées (une par fil d'exécution et par hôte). Sans elles, chaque page de
    l'archive coûtait une poignée de main TLS complète : c'était l'essentiel du temps d'import."""

    def __init__(self, timeout: float):
        self.timeout = timeout
        self.local = threading.local()
        self.ctx = ssl.create_default_context()

    def _conn(self, host: str) -> http.client.HTTPSConnection:
        conns = self.local.__dict__.setdefault("conns", {})
        c = conns.get(host)
        if c is None:
            proxy = urllib.request.getproxies().get("https")
            if proxy and not urllib.request.proxy_bypass(host):
                p = urlsplit(proxy if "://" in proxy else "http://" + proxy)
                c = http.client.HTTPSConnection(p.hostname, p.port or 8080, timeout=self.timeout, context=self.ctx)
                c.set_tunnel(host, 443)
            else:
                c = http.client.HTTPSConnection(host, 443, timeout=self.timeout, context=self.ctx)
            conns[host] = c
        return c

    def drop(self, host: str) -> None:
        c = self.local.__dict__.get("conns", {}).pop(host, None)
        if c is not None:
            c.close()

    def get(self, url: str, headers: dict) -> tuple[int, bytes, dict]:
        u = urlsplit(url)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        host = u.hostname or ""
        for attempt in range(2):  # une connexion gardée ouverte a pu être fermée par le serveur entre-temps
            conn = self._conn(host)
            try:
                conn.request("GET", path, headers={**headers, "Connection": "keep-alive"})
                r = conn.getresponse()
                body = r.read()
                if (r.getheader("connection") or "").lower() == "close":
                    self.drop(host)
                return r.status, body, dict(r.getheaders())
            except (http.client.HTTPException, OSError):
                self.drop(host)
                if attempt == 1:
                    raise
        raise RuntimeError("inaccessible")


def _default_range(ua: str, timeout: float) -> RangeFetch:
    pool = _KeepAlive(timeout)

    def fetch(url: str, start: int | None, end: int | None) -> bytes:
        if url.startswith("https://"):
            return _fetch_keepalive(url, start, end)
        return _fetch_urllib(url, start, end)

    def _fetch_keepalive(url: str, start: int | None, end: int | None) -> bytes:
        headers = {"User-Agent": ua}
        if start is not None:
            headers["Range"] = f"bytes={start}-{'' if end is None else end}"
        delay = 2.0
        for attempt in range(6):
            try:
                status, body, hdrs = pool.get(url, headers)
            except (http.client.HTTPException, OSError):
                if attempt == 5:
                    raise
            else:
                if status in (200, 206):
                    return body
                if status == 416:
                    return b""
                if 300 <= status < 400:
                    return _fetch_urllib(url, start, end)  # redirection : cas rare, laissé à urllib
                if status not in (429, 500, 502, 503, 504) or attempt == 5:
                    raise urllib.error.HTTPError(url, status, f"HTTP {status}", hdrs, None)  # type: ignore[arg-type]
            time.sleep(delay)  # Common Crawl demande de ralentir (503 « Slow Down ») : on patiente
            delay = min(delay * 2, 60)
        raise RuntimeError("inaccessible")

    def _fetch_urllib(url: str, start: int | None, end: int | None) -> bytes:
        headers = {"User-Agent": ua}
        if start is not None:
            headers["Range"] = f"bytes={start}-{'' if end is None else end}"
        delay = 2.0
        for attempt in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:  # noqa: S310
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code == 416:
                    return b""
                if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                    raise
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError):
                if attempt == 5:
                    raise
            time.sleep(delay)
            delay = min(delay * 2, 60)
        raise RuntimeError("inaccessible")
    return fetch


class CommonCrawl:
    def __init__(self, user_agent: str = "COQORIKO", fetch: RangeFetch | None = None, timeout: float = 60.0):
        self._get = fetch or _default_range(user_agent, timeout)
        self._sizes: dict[str, int] = {}

    # ------------------------------------------------------------------ collections
    def latest_crawls(self, n: int = 1) -> list[str]:
        page = self._get(f"{DATA}/crawl-data/index.html", None, None).decode("utf-8", "replace")
        names = sorted({m.group(0) for m in _CRAWL.finditer(page)}, reverse=True)
        return names[:n]

    # ------------------------------------------------------------------ index
    def _cluster(self, crawl: str) -> str:
        return f"{DATA}/cc-index/collections/{crawl}/indexes/cluster.idx"

    def _size(self, url: str) -> int:
        if url not in self._sizes:
            # dichotomie pour trouver la taille sans HEAD : on demande au-delà de la fin
            lo, hi = 0, 1 << 34
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if self._get(url, mid, mid):
                    lo = mid
                else:
                    hi = mid
            self._sizes[url] = hi
        return self._sizes[url]

    def _lines_from(self, url: str, pos: int, size: int, chunk: int = 65536) -> Iterator[str]:
        """Lignes complètes du fichier distant à partir de la première qui commence après `pos` (ou en `pos` = 0)."""
        first = pos == 0
        buf = b""
        while pos < size:
            data = self._get(url, pos, min(size, pos + chunk) - 1)
            if not data:
                break
            pos += len(data)
            buf += data
            if not first:
                cut = buf.find(b"\n")
                if cut < 0:
                    continue
                buf, first = buf[cut + 1:], True
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                yield ln.decode("utf-8", "replace")
        if buf.strip() and first:
            yield buf.decode("utf-8", "replace")

    def blocks(self, crawl: str, prefix: str) -> Iterator[tuple[str, int, int]]:
        """Blocs de l'index (fichier cdx, position, longueur) pouvant contenir des clés commençant par `prefix`."""
        url = self._cluster(crawl)
        size = self._size(url)
        lo, hi = 0, size
        while hi - lo > 262144:
            mid = (lo + hi) // 2
            line = next(self._lines_from(url, mid, size), "")
            if line and line.split(" ", 1)[0] < prefix:
                lo = mid
            else:
                hi = mid
        prev = None
        end = prefix + "\x7f"
        for line in self._lines_from(url, lo, size):
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            key = parts[0].split(" ", 1)[0]
            block = (parts[1], int(parts[2]), int(parts[3]))
            if key < prefix:
                prev = block
                continue
            if prev:
                yield prev
                prev = None
            if key > end:
                return
            yield block
        if prev:
            yield prev

    def records(self, host: str, limit: int, crawl: str | None = None, lang: str | None = "fra",
                subdomains: bool = False, normalize: Callable[[str], str | None] | None = None,
                max_blocks: int = 60) -> list[Record]:
        """Pages HTML (statut 200) archivées pour un site, dans la langue voulue, sans doublon d'adresse.
        Les blocs lus sont répartis sur tout le site (l'index est trié par ordre alphabétique des adresses)."""
        crawl = crawl or self.latest_crawls(1)[0]
        base = surt_host(host)
        blocks = list(self.blocks(crawl, base))
        need = min(len(blocks), max_blocks, max(6, limit // 150 + 2))
        if need < len(blocks):
            last = len(blocks) - 1  # premier et dernier blocs inclus, les autres répartis entre eux
            blocks = [blocks[round(i * last / (need - 1))] for i in range(need)]
        found: dict[str, Record] = {}
        for fname, off, length in blocks:
            raw = self._get(f"{DATA}/cc-index/collections/{crawl}/indexes/{fname}", off, off + length - 1)
            for line in gzip.decompress(raw).decode("utf-8", "replace").splitlines():
                key, _, rest = line.partition(" ")
                if not (key.startswith(base + ")") or (subdomains and key.startswith(base + ","))):
                    continue
                ts, _, js = rest.partition(" ")
                try:
                    d = json.loads(js)
                except ValueError:
                    continue
                mime = (d.get("mime-detected") or d.get("mime") or "").lower()
                if d.get("status") != "200" or mime not in HTML_TYPES or "robots.txt" in key:
                    continue
                langs = d.get("languages") or ""
                if lang and langs and lang not in langs.split(","):
                    continue
                url = (normalize(d["url"]) if normalize else d["url"]) or ""
                if not url:
                    continue
                r = Record(d["url"], ts, d["filename"], int(d["offset"]), int(d["length"]), langs)
                old = found.get(url)
                if not old or old.timestamp < r.timestamp:
                    found[url] = r
        ranked = sorted(found.values(), key=lambda r: r.depth[:2])  # tri stable : ordre alphabétique conservé
        if len(ranked) <= limit:
            return ranked
        # un tiers au plus de pages de premier niveau (accueil, rubriques), le reste réparti sur tout le site ;
        # jamais « les plus courtes » : sur un site plat comme Wikipédia, ce seraient des articles sans intérêt
        shallow = [r for r in ranked if r.depth[0] <= 1 and not r.depth[1]]
        deep = [r for r in ranked if not (r.depth[0] <= 1 and not r.depth[1])]
        n_shallow = min(len(shallow), max(limit // 3, limit - len(deep)))
        return _spread(shallow, n_shallow) + _spread(deep, limit - n_shallow)

    # ------------------------------------------------------------------ pages
    def page(self, rec: Record) -> ArchivedPage:
        raw = self._get(f"{DATA}/{rec.filename}", rec.offset, rec.offset + rec.length - 1)
        return parse_warc(zlib.decompress(raw, 16 + zlib.MAX_WBITS), rec.url)


def _spread(items: list, n: int) -> list:
    """n éléments répartis régulièrement dans la liste (premier et dernier compris)."""
    if n <= 0 or not items:
        return []
    if n >= len(items):
        return list(items)
    if n == 1:
        return [items[0]]
    last = len(items) - 1
    return [items[round(i * last / (n - 1))] for i in range(n)]


def _dechunk(body: bytes) -> bytes:
    out, pos = bytearray(), 0
    while True:
        nl = body.find(b"\r\n", pos)
        if nl < 0:
            return bytes(out) or body
        try:
            n = int(body[pos:nl].split(b";")[0].strip() or b"0", 16)
        except ValueError:
            return body  # pas réellement découpé
        if n == 0:
            return bytes(out)
        out += body[nl + 2:nl + 2 + n]
        pos = nl + 2 + n + 2


def parse_warc(rec: bytes, url: str) -> ArchivedPage:
    """Enregistrement WARC « response » → statut, en-têtes HTTP (en minuscules) et corps."""
    whead, _, rest = rec.partition(b"\r\n\r\n")
    target = url
    truncated = False
    for ln in whead.split(b"\r\n")[1:]:
        k, _, v = ln.decode("latin-1").partition(":")
        if k.strip().lower() == "warc-target-uri":
            target = v.strip()
        elif k.strip().lower() == "warc-truncated":
            truncated = True
    hhead, _, body = rest.partition(b"\r\n\r\n")
    lines = hhead.decode("latin-1").split("\r\n")
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        status = 0
    headers: dict[str, str] = {}
    for ln in lines[1:]:
        k, _, v = ln.partition(":")
        if k:
            headers[k.strip().lower()] = v.strip()
    if body.endswith(b"\r\n\r\n"):
        body = body[:-4]
    if "chunked" in headers.get("transfer-encoding", "").lower():
        body = _dechunk(body)
    if headers.get("content-encoding", "").lower() in ("gzip", "x-gzip") and body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    for k in ("transfer-encoding", "content-encoding", "content-length"):
        headers.pop(k, None)
    return ArchivedPage(target, status, headers, body, truncated)
