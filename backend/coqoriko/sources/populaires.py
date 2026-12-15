"""Sites populaires : les hôtes les plus liés du web, d'après le graphe des liens de Common Crawl.

Common Crawl publie chaque trimestre un classement des hôtes par centralité harmonique (le nombre et la
proximité des sites qui les citent). Le fichier est trié du plus cité au moins cité : il suffit d'en lire
le début (quelques Mo, par requêtes « Range ») pour obtenir les dizaines de milliers d'hôtes les plus connus.

COQORIKO s'en sert pour explorer la page d'accueil de ces sites : sans elles, une recherche par nom de
site (« outlook », « leboncoin ») ne trouve rien tant que le robot n'est pas passé par hasard sur le site.

Source : https://data.commoncrawl.org/projects/hyperlinkgraph/ — données ouvertes (conditions d'utilisation
de Common Crawl). Le classement mesure la notoriété dans le graphe des liens, pas la qualité.
"""
from __future__ import annotations

import re
import time
import zlib
from typing import Callable, Iterator

from .commoncrawl import DATA, CommonCrawl

MOIS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
CHUNK = 1 << 20  # 1 Mo compressé ≈ 37 000 hôtes

# Hôtes techniques (polices, statistiques, publicité, CDN, API…) : pas de page d'accueil utile.
_TECH_LABELS = {
    "cdn", "cdns", "static", "statics", "assets", "asset", "img", "imgs", "images", "image", "media", "fonts", "font",
    "api", "apis", "ajax", "js", "css", "ads", "ad", "adserver", "pixel", "pixels", "tracking", "track", "tag", "tags",
    "analytics", "stats", "stat", "metrics", "telemetry", "beacon", "collect", "s3", "storage", "files", "download",
    "downloads", "dl", "upload", "uploads", "embed", "widget", "widgets", "player", "platform", "connect", "login",
    "auth", "accounts", "account", "sso", "oauth", "safelinks", "smetrics", "sstats", "secure", "lh3", "lh4", "lh5",
    "lh6", "i", "s", "t", "e", "x", "cf", "edge", "mail", "email", "smtp", "pop", "imap", "ws", "wss", "rss", "feeds",
    "feed", "go", "click", "clicks", "link", "links", "redirect", "r", "l", "u", "googleusercontent",
}
_TECH_SUFFIX = (
    ".googleapis.com", ".gstatic.com", ".googleusercontent.com", ".googlesyndication.com", ".doubleclick.net",
    ".googletagmanager.com", ".google-analytics.com", ".amazonaws.com", ".cloudfront.net", ".akamaihd.net",
    ".akamaized.net", ".fastly.net", ".azureedge.net", ".windows.net", ".cloudflare.com", ".fbcdn.net",
    ".cdninstagram.com", ".twimg.com", ".ytimg.com", ".wp.com", ".gravatar.com", ".jsdelivr.net", ".unpkg.com",
    ".bootstrapcdn.com", ".typekit.net", ".addthis.com", ".sharethis.com", ".hotjar.com", ".sharepoint.com", ".blogspot.com", ".wordpress.com", ".tumblr.com", ".github.io", ".herokuapp.com",
    ".netlify.app", ".vercel.app", ".goo.gl", ".web.app", ".firebaseapp.com", ".appspot.com", ".azurewebsites.net",
)
_TECH_EXACT = {"googletagmanager.com", "google-analytics.com", "doubleclick.net", "gstatic.com",
               "googleapis.com", "facebook.net", "w3.org", "schema.org", "ogp.me", "creativecommons.org", "t.co",
               "bit.ly", "goo.gl", "tinyurl.com", "gmpg.org", "wa.me", "forms.gle", "code.jquery.com", "doi.org", "ow.ly", "buff.ly", "lnkd.in", "fb.me", "amzn.to", "youtu.be"}
_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")


def graph_candidates(now: float | None = None, months_back: int = 24) -> list[str]:
    """Noms possibles des graphes trimestriels, du plus récent au plus ancien
    (« cc-main-2026-sep-oct-nov », « cc-main-2025-26-dec-jan-feb »)."""
    t = time.gmtime(now or time.time())
    y, m = t.tm_year, t.tm_mon - 1  # mois 0..11
    out = []
    for back in range(months_back):
        k = y * 12 + m - back - 2  # premier mois d'un trimestre qui se termine au plus tard ce mois-ci
        sy, sm = divmod(k, 12)
        ms = [MOIS[(sm + i) % 12] for i in range(3)]
        if sm + 2 >= 12:
            out.append(f"cc-main-{sy}-{str(sy + 1)[2:]}-{'-'.join(ms)}")
        out.append(f"cc-main-{sy}-{'-'.join(ms)}")
    return list(dict.fromkeys(out))


def ranks_url(graph: str) -> str:
    return f"{DATA}/projects/hyperlinkgraph/{graph}/host/{graph}-host-ranks.txt.gz"


def latest_graph(cc: CommonCrawl, now: float | None = None) -> str:
    for g in graph_candidates(now):
        try:
            if cc._get(ranks_url(g), 0, 1):
                return g
        except Exception:  # 404 : ce trimestre n'existe pas (encore)
            continue
    raise RuntimeError("aucun graphe des liens Common Crawl trouvé")


def is_useful(host: str) -> bool:
    """Exclut les hôtes techniques, les raccourcisseurs et les hébergements de pages personnelles."""
    if not _HOST_RE.match(host) or host in _TECH_EXACT or host.endswith(_TECH_SUFFIX):
        return False
    labels = host.split(".")
    if len(labels) > 4:
        return False
    first = labels[0]
    if first in _TECH_LABELS or re.match(r"^(cdn|static|img|api|ads?|track|pixel|stats?)[0-9-]", first):
        return False
    if re.search(r"\d{3,}", first) or len(first) > 40:
        return False
    return True


def iter_hosts(cc: CommonCrawl, graph: str, max_bytes: int = 64 * CHUNK) -> Iterator[tuple[int, str]]:
    """(rang, hôte) dans l'ordre du classement, en lisant le fichier compressé par morceaux."""
    url = ranks_url(graph)
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    pos, buf = 0, b""
    while pos < max_bytes:
        raw = cc._get(url, pos, pos + CHUNK - 1)
        if not raw:
            break
        pos += len(raw)
        buf += d.decompress(raw)
        lines = buf.split(b"\n")
        buf = lines.pop()
        for ln in lines:
            if not ln or ln.startswith(b"#"):
                continue
            parts = ln.decode("ascii", "replace").split("\t")
            if len(parts) < 5:
                continue
            yield int(parts[0]), ".".join(reversed(parts[4].split(".")))
        if len(raw) < CHUNK:
            break


def top_hosts(cc: CommonCrawl, n: int, graph: str | None = None, tld: str | None = None,
              say: Callable[[str], None] = print) -> list[str]:
    """Les ``n`` hôtes utiles les mieux classés (``tld`` : par exemple « fr » pour ne garder que les .fr).
    Un seul hôte par site : « www.exemple.fr » et « exemple.fr » ne comptent qu'une fois."""
    graph = graph or latest_graph(cc)
    say(f"Sites populaires : classement {graph} (graphe des liens Common Crawl)…")
    out: list[str] = []
    seen: set[str] = set()
    for _, host in iter_hosts(cc, graph):
        if tld and not host.endswith("." + tld):
            continue
        base = host[4:] if host.startswith("www.") else host
        if base in seen or not is_useful(host):
            continue
        seen.add(base)
        out.append(host)
        if len(out) >= n:
            break
    return out
