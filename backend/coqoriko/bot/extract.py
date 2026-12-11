"""Extraction documentaire : texte principal, métadonnées, directives robots, liens,
images, vidéos, données structurées Schema.org (JSON-LD), dates de publication.

Le contenu récupéré est considéré comme NON FIABLE : il est seulement analysé
(jamais exécuté), les tailles sont bornées et le JSON-LD est décodé sans évaluation.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import lxml.html
from lxml import etree

from ..text import detect_language
from .urls import normalize_url

_BOILERPLATE_TAGS = ["script", "style", "noscript", "template", "svg", "canvas", "iframe", "object", "embed",
                     "form", "button", "select", "input", "textarea", "nav", "footer", "aside", "header"]
_BOILERPLATE_WORDS = {"nav", "navbar", "navigation", "menu", "footer", "sidebar", "cookie", "cookies", "consent",
                      "banner", "breadcrumb", "share", "social", "newsletter", "advert", "ads", "promo", "popup",
                      "modal", "related", "comment", "comments"}


def _in_template(a, memo: dict) -> bool:
    """Vrai si le lien est dans un menu, un en-tête, un pied de page ou une barre latérale (hors <main>/<article>)."""
    chain = []
    el = a.getparent()
    verdict = False
    while el is not None:
        if el in memo:
            verdict = memo[el]
            break
        chain.append(el)
        tag = el.tag.lower() if isinstance(el.tag, str) else ""
        if tag in ("main", "article", "body"):
            verdict = False
            break
        if tag in ("nav", "header", "footer", "aside") or _is_boilerplate_hint(el):
            verdict = True
            break
        el = el.getparent()
    for e in chain:
        memo[e] = verdict
    return verdict


def _is_boilerplate_hint(el) -> bool:
    """Indices de gabarit dans id/role/class. Les modificateurs BEM sont ignorés :
    « fr-breadcrumb__list » → gabarit ; « full-layout--no-banner » (modificateur) → non."""
    role = (el.get("role") or "").lower()
    if role in ("navigation", "banner", "contentinfo", "complementary", "search"):
        return True
    names = (el.get("class") or "").split() + (el.get("id") or "").split()
    for name in names:
        base = name.lower().split("--", 1)[0]
        if any(part in _BOILERPLATE_WORDS for part in re.split(r"[-_]+", base)):
            return True
    return False


_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n{3,}")
_BLOCK_TAGS = {"p", "div", "section", "article", "main", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
               "br", "tr", "table", "blockquote", "pre", "dd", "dt", "dl", "figure", "figcaption", "td", "th"}
MAX_TEXT_CHARS = 200_000
MAX_LINKS = 1000
MAX_IMAGES = 100
VIDEO_HOSTS = ("youtube.com", "youtube-nocookie.com", "youtu.be", "vimeo.com", "dailymotion.com", "peertube", "arte.tv",
               "francetv.fr", "ina.fr")


@dataclass
class Link:
    url: str
    anchor: str
    nofollow: bool
    nav: bool = False  # lien de gabarit (menu, en-tête, pied de page, barre latérale)


@dataclass
class Extracted:
    url: str
    title: str = ""
    description: str = ""
    text: str = ""
    lang: str | None = None
    canonical: str | None = None
    headings: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    images: list[dict] = field(default_factory=list)
    videos: list[dict] = field(default_factory=list)
    structured: list[dict] = field(default_factory=list)
    schema_types: list[str] = field(default_factory=list)
    published_at: float | None = None
    modified_at: float | None = None
    noindex: bool = False
    nofollow: bool = False
    nosnippet: bool = False
    favicon: str | None = None
    og_type: str | None = None
    category: str = "web"
    word_count: int = 0
    paragraphs: int = 0


def parse_robots_directives(value: str, bot_token: str = "coqorikobot") -> set[str]:
    """Analyse X-Robots-Tag / meta robots → ensemble de directives applicables."""
    out: set[str] = set()
    for part in value.split(","):
        part = part.strip().lower()
        if ":" in part:
            agent, d = part.split(":", 1)
            if agent.strip() not in ("coqorikobot", bot_token):
                if agent.strip() in ("noindex", "nofollow", "none", "nosnippet", "max-snippet", "unavailable_after"):
                    out.add(part)  # pas un agent : directive avec valeur
                continue
            part = d.strip()
        if part == "none":
            out.update({"noindex", "nofollow"})
        elif part:
            out.add(part)
    return out


def parse_date(value) -> float | None:
    if not value or not isinstance(value, str):
        return None
    v = value.strip()[:64]
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(v)
        except (TypeError, ValueError, IndexError):
            m = re.match(r"(\d{4})-(\d{2})-(\d{2})", v)
            if not m:
                return None
            try:
                dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ts = dt.timestamp()
    # dates absurdes rejetées (plus de 2 jours dans le futur)
    if ts > datetime.now(timezone.utc).timestamp() + 2 * 86400 or ts < 0:
        return None
    return ts


def _text_of(el) -> str:
    parts: list[str] = []

    def walk(node):
        if not isinstance(node.tag, str):
            if node.tail:
                parts.append(node.tail)
            return
        tag = node.tag.lower()
        if tag in _BLOCK_TAGS:
            parts.append("\n")
        if node.text:
            parts.append(node.text)
        for c in node:
            walk(c)
        if tag in _BLOCK_TAGS:
            parts.append("\n")
        if node.tail:
            parts.append(node.tail)

    walk(el)
    txt = "".join(parts)
    lines = [_WS.sub(" ", ln).strip() for ln in txt.split("\n")]
    txt = "\n".join(ln for ln in lines if ln)
    return _NL.sub("\n\n", txt)[:MAX_TEXT_CHARS]


def _clean_inline(s: str | None, limit: int = 500) -> str:
    return _WS.sub(" ", (s or "").replace("\n", " ")).strip()[:limit]


def _walk_jsonld(obj, out: list[dict], depth: int = 0):
    if depth > 6:
        return
    if isinstance(obj, list):
        for o in obj[:50]:
            _walk_jsonld(o, out, depth + 1)
    elif isinstance(obj, dict):
        if "@type" in obj:
            out.append(obj)
        if "@graph" in obj:
            _walk_jsonld(obj["@graph"], out, depth + 1)


def _types(obj: dict) -> list[str]:
    t = obj.get("@type")
    if isinstance(t, str):
        return [t]
    if isinstance(t, list):
        return [x for x in t if isinstance(x, str)]
    return []


def extract(html: str | bytes, url: str, headers_robots: str = "", bot_token: str = "coqorikobot",
            content_language: str | None = None) -> Extracted:
    ex = Extracted(url=url)
    try:
        doc = lxml.html.document_fromstring(html)
    except (etree.ParserError, ValueError):
        return ex
    base = url
    base_el = doc.find(".//base[@href]")
    if base_el is not None:
        b = normalize_url(base_el.get("href", ""), url)
        if b:
            base = b

    directives = parse_robots_directives(headers_robots, bot_token) if headers_robots else set()
    metas: dict[str, str] = {}
    for m in doc.iter("meta"):
        name = (m.get("name") or m.get("property") or m.get("http-equiv") or "").strip().lower()
        content = m.get("content")
        if not name or content is None:
            continue
        if name in ("robots", bot_token):
            directives |= parse_robots_directives(content, bot_token)
        metas.setdefault(name, content)
    ex.noindex = "noindex" in directives
    ex.nofollow = "nofollow" in directives
    ex.nosnippet = "nosnippet" in directives or "max-snippet:0" in directives

    title_el = doc.find(".//title")
    ex.title = _clean_inline(title_el.text_content() if title_el is not None else "", 300)
    if not ex.title:
        ex.title = _clean_inline(metas.get("og:title"), 300)
    ex.description = _clean_inline(metas.get("description") or metas.get("og:description"), 500)
    kw = metas.get("keywords")
    if kw:
        ex.keywords = [k.strip()[:50] for k in kw.split(",") if k.strip()][:20]
    ex.og_type = (metas.get("og:type") or "").lower() or None

    for link in doc.iter("link"):
        rel = (link.get("rel") or "").lower().split()
        href = link.get("href")
        if not href:
            continue
        if "canonical" in rel and ex.canonical is None:
            ex.canonical = normalize_url(href, base)
        if ("icon" in rel or "shortcut" in rel) and ex.favicon is None:
            ex.favicon = normalize_url(href, base)

    html_el = doc.getroot() if hasattr(doc, "getroot") else doc
    lang_hint = (doc.get("lang") or doc.get("xml:lang") or content_language or "").strip() or None

    # Données structurées JSON-LD
    for s in doc.iter("script"):
        if (s.get("type") or "").lower() != "application/ld+json":
            continue
        raw = (s.text or "")[:200_000]
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        found: list[dict] = []
        _walk_jsonld(data, found)
        for obj in found[:30]:
            types = _types(obj)
            ex.schema_types.extend(types)
            slim = {k: obj[k] for k in ("@type", "headline", "name", "datePublished", "dateModified", "author",
                                         "description", "duration", "uploadDate", "thumbnailUrl", "contentUrl",
                                         "embedUrl", "offers", "address", "telephone") if k in obj}
            ex.structured.append(json.loads(json.dumps(slim, default=str)[:5000]) if len(json.dumps(slim, default=str)) <= 5000 else {"@type": types})
            if ex.published_at is None:
                ex.published_at = parse_date(obj.get("datePublished") or obj.get("uploadDate"))
            if ex.modified_at is None:
                ex.modified_at = parse_date(obj.get("dateModified"))
            if "VideoObject" in types:
                ex.videos.append({
                    "url": normalize_url(str(obj.get("contentUrl") or obj.get("embedUrl") or ""), base) or url,
                    "title": _clean_inline(str(obj.get("name") or ""), 200),
                    "duration": str(obj.get("duration") or "")[:20],
                    "thumbnail": normalize_url(str(obj.get("thumbnailUrl") if isinstance(obj.get("thumbnailUrl"), str) else ""), base),
                })

    if ex.published_at is None:
        ex.published_at = parse_date(metas.get("article:published_time") or metas.get("date") or metas.get("dc.date"))
    if ex.modified_at is None:
        ex.modified_at = parse_date(metas.get("article:modified_time") or metas.get("og:updated_time"))
    if ex.published_at is None:
        t = doc.find(".//time[@datetime]")
        if t is not None:
            ex.published_at = parse_date(t.get("datetime"))

    # Liens (avant suppression du gabarit : les menus contiennent des liens utiles)
    seen = set()
    memo: dict = {}
    if not ex.nofollow:
        for a in doc.iter("a"):
            href = a.get("href")
            if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
                continue
            u = normalize_url(href, base)
            if not u or u in seen:
                continue
            seen.add(u)
            rel = (a.get("rel") or "").lower()
            ex.links.append(Link(u, _clean_inline(a.text_content(), 200), "nofollow" in rel or "ugc" in rel or "sponsored" in rel,
                                 _in_template(a, memo)))
            if len(ex.links) >= MAX_LINKS:
                break

    # Images
    og_img = metas.get("og:image")
    if og_img:
        u = normalize_url(og_img, base)
        if u:
            ex.images.append({"url": u, "alt": ex.title[:200], "width": None, "height": None})
    for img in doc.iter("img"):
        src = img.get("src") or img.get("data-src")
        if not src or src.startswith("data:"):
            continue
        u = normalize_url(src, base)
        if not u:
            continue

        def _int(v):
            try:
                return int(str(v).strip().rstrip("px"))
            except (TypeError, ValueError):
                return None

        w, h = _int(img.get("width")), _int(img.get("height"))
        if (w is not None and w < 50) or (h is not None and h < 50):
            continue  # icônes, pixels espions
        ex.images.append({"url": u, "alt": _clean_inline(img.get("alt"), 200), "width": w, "height": h})
        if len(ex.images) >= MAX_IMAGES:
            break

    # Vidéos
    for v in doc.iter("video"):
        src = v.get("src")
        if not src:
            srcel = v.find(".//source[@src]")
            src = srcel.get("src") if srcel is not None else None
        if src:
            u = normalize_url(src, base)
            if u:
                ex.videos.append({"url": u, "title": _clean_inline(v.get("title") or ex.title, 200),
                                  "thumbnail": normalize_url(v.get("poster") or "", base)})
    for fr in doc.iter("iframe"):
        src = fr.get("src") or ""
        if any(h in src for h in VIDEO_HOSTS):
            u = normalize_url(src, base)
            if u:
                ex.videos.append({"url": u, "title": _clean_inline(fr.get("title") or ex.title, 200), "thumbnail": None})
    og_video = metas.get("og:video") or metas.get("og:video:url")
    if og_video:
        u = normalize_url(og_video, base)
        if u:
            ex.videos.append({"url": u, "title": ex.title, "thumbnail": normalize_url(og_img or "", base)})
    dedup_v, vs = set(), []
    for v in ex.videos:
        if v["url"] not in dedup_v:
            dedup_v.add(v["url"])
            vs.append(v)
    ex.videos = vs[:20]

    # Titres de section
    for lvl in ("h1", "h2", "h3"):
        for h in doc.iter(lvl):
            t = _clean_inline(h.text_content(), 200)
            if t:
                ex.headings.append(t)
    ex.headings = ex.headings[:50]
    if not ex.title and ex.headings:
        ex.title = ex.headings[0]

    # Contenu principal : suppression du gabarit
    body = doc.find(".//body")
    root = body if body is not None else doc
    for el in list(root.iter(*_BOILERPLATE_TAGS)):
        if el.getparent() is not None:
            el.drop_tree()
    total_len = len(root.text_content()) or 1
    for el in list(root.iter()):
        if not isinstance(el.tag, str) or el.getparent() is None:
            continue
        if el.tag.lower() in ("main", "article", "body"):
            continue
        if _is_boilerplate_hint(el):
            # garde-fou : un indice de nom ne suffit pas à supprimer l'essentiel de la page
            if len(el.text_content()) > 0.5 * total_len and total_len > 2000:
                continue
            el.drop_tree()
        elif (el.get("hidden") is not None or el.get("aria-hidden") == "true"
              or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", el.get("style") or "", re.I)):
            el.drop_tree()
    main = root.find(".//main")
    if main is None:
        arts = root.findall(".//article")
        main = arts[0] if len(arts) == 1 else None
    ex.text = _text_of(main if main is not None and len(main.text_content()) > 200 else root)
    ex.paragraphs = len(root.findall(".//p"))
    ex.word_count = len(ex.text.split())
    ex.lang = detect_language(ex.title + "\n" + ex.text, lang_hint)

    # Catégorie de contenu
    types = set(ex.schema_types)
    if types & {"NewsArticle", "ReportageNewsArticle", "AnalysisNewsArticle"} or (
        ex.og_type == "article" and ex.published_at and types & {"Article", "BlogPosting", "NewsArticle"}
    ):
        ex.category = "news"
    elif types & {"Article", "BlogPosting", "TechArticle", "ScholarlyArticle"} or ex.og_type == "article":
        ex.category = "article"
    elif types & {"Product", "Offer"}:
        ex.category = "product"
    elif types & {"Recipe"}:
        ex.category = "recipe"
    elif types & {"VideoObject"} or ex.og_type in ("video", "video.other", "video.movie"):
        ex.category = "video"
    elif types & {"LocalBusiness", "Restaurant", "Place"}:
        ex.category = "local"
    return ex
