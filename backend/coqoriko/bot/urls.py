"""Normalisation des URL et détection des pièges d'exploration."""
from __future__ import annotations

import posixpath
import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id", "gclid", "fbclid", "msclkid",
    "dclid", "yclid", "mc_cid", "mc_eid", "_ga", "_gl", "igshid", "ref_src", "xtor",
}
# Paramètres d'affichage : même contenu, autre présentation (« ?limit=60 » d'une liste d'actualités).
DISPLAY_PARAMS = {"limit", "per_page", "perpage", "items_per_page", "page_size", "pagesize", "sort", "order", "orderby",
                  "sort_by", "sortby", "view", "display", "layout"}
SESSION_PARAMS = {"phpsessid", "jsessionid", "sid", "sessionid", "session_id", "aspsessionid", "cfid", "cftoken"}
SKIP_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp", ".tif", ".tiff", ".avif",
    ".mp3", ".mp4", ".avi", ".mov", ".mkv", ".webm", ".wav", ".ogg", ".flac", ".m4a",
    ".zip", ".gz", ".tgz", ".rar", ".7z", ".tar", ".bz2", ".xz", ".dmg", ".exe", ".msi", ".iso", ".apk", ".deb", ".rpm",
    ".css", ".js", ".mjs", ".json", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".pdf",
}
MAX_URL_LENGTH = 2048
_SAFE_PATH = "/:@!$&'()*+,;=-._~%"
_SAFE_QUERY = "/?:@!$'()*+,;=-._~%"


def normalize_url(url: str, base: str | None = None) -> str | None:
    """Renvoie une forme canonique de l'URL, ou None si elle n'est pas explorable."""
    if not url:
        return None
    url = url.strip()
    if base:
        try:
            url = urljoin(base, url)
        except ValueError:
            return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return None
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    netloc = host if ":" not in host else f"[{host}]"
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc += f":{port}"
    path = parts.path or "/"
    path = quote(unquote(path), safe=_SAFE_PATH)
    trailing = path.endswith("/")
    path = posixpath.normpath(path)
    if path in (".", "//"):
        path = "/"
    if not path.startswith("/"):
        path = "/" + path
    if trailing and not path.endswith("/"):
        path += "/"
    query_items = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS and k.lower() not in SESSION_PARAMS and k.lower() not in DISPLAY_PARAMS
    ]
    query_items.sort()
    query = urlencode(query_items, safe=_SAFE_QUERY.replace("&", "").replace("=", ""))
    # ;jsessionid=… dans le chemin
    path = re.sub(r";(jsessionid|phpsessid|sid)=[^/?#]*", "", path, flags=re.I)
    out = urlunsplit((scheme, netloc, path, query, ""))
    if len(out) > MAX_URL_LENGTH:
        return None
    return out


def domain_of(url: str) -> str:
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    if p.port and p.port not in (80, 443):
        return f"{host}:{p.port}"
    return host


def registrable_domain(host: str) -> str:
    """Approximation du domaine enregistrable (sans liste publique des suffixes complète)."""
    host = host.split(":")[0]
    parts = host.split(".")
    if len(parts) <= 2 or re.fullmatch(r"[\d.]+", host):
        return host
    second_level = {"co", "com", "gouv", "org", "net", "ac", "edu", "gov", "asso", "nom", "presse", "tm"}
    if parts[-2] in second_level and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def has_skipped_extension(url: str) -> bool:
    path = urlsplit(url).path.lower()
    ext = posixpath.splitext(path)[1]
    return ext in SKIP_EXTENSIONS


_INTERNAL_SEARCH = re.compile(r"/(recherche|rechercher|search|suche|buscar|cerca)/?$", re.I)


def trap_reason(url: str, max_depth_segments: int = 15) -> str | None:
    """Heuristiques de détection des pièges d'exploration (espaces d'URL infinis)."""
    if len(url) > MAX_URL_LENGTH:
        return "url-trop-longue"
    p = urlsplit(url)
    segs = [s for s in p.path.split("/") if s]
    if len(segs) > max_depth_segments:
        return "chemin-trop-profond"
    counts: dict[str, int] = {}
    for s in segs:
        counts[s] = counts.get(s, 0) + 1
        if counts[s] >= 3:
            return "segments-repetes"
    if len(parse_qsl(p.query)) > 8:
        return "trop-de-parametres"
    # Pages de résultats du moteur interne d'un site : générées à la demande, sans contenu propre
    if p.query and _INTERNAL_SEARCH.search(p.path):
        return "recherche-interne"
    # calendriers infinis : années très éloignées
    year_now = datetime.now(timezone.utc).year
    for m in re.finditer(r"(?<!\d)(1[0-9]{3}|2[0-9]{3})(?!\d)", p.path + "?" + p.query):
        y = int(m.group(1))
        if y > year_now + 2 or y < 1900:
            if re.search(r"(calend|agenda|date|year|annee|month|mois|day|jour|event)", url, re.I):
                return "calendrier-infini"
    if re.search(r"(\d{4,}[-/]){6,}", p.path):
        return "motif-numerique-repete"
    return None
