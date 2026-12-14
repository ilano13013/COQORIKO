"""FineWeb-2 (HuggingFaceFW/fineweb-2, sous-ensemble fra_Latn) : 360 millions de pages web en français,
extraites de Common Crawl et nettoyées (texte principal seulement). Licence ODC-By 1.0 — à citer.

Rien n'est téléchargé en bloc : le service public de Hugging Face (datasets-server) renvoie les lignes par
paquets de 100 à des positions tirées au hasard. Chaque page devient un petit document HTML (titre déduit
de la première ligne ou de l'adresse, paragraphes) puis passe par le traitement normal du robot.
"""
from __future__ import annotations

import html
import json
import random
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable
from urllib.parse import unquote, urlsplit

API = "https://datasets-server.huggingface.co"
DATASET = "HuggingFaceFW/fineweb-2"
LICENCE = {"nom": "ODC-By 1.0", "url": "https://opendatacommons.org/licenses/by/1-0/",
           "mention": "FineWeb-2 (Hugging Face), à partir de Common Crawl"}

Get = Callable[[str], bytes]


def _default_get(ua: str, timeout: float = 60.0) -> Get:
    def get(url: str) -> bytes:
        delay = 3.0
        for attempt in range(6):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (hôte fixe)
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == 5:
                    raise
            time.sleep(delay)  # le service demande de patienter (index en chargement, limite de débit)
            delay = min(delay * 2, 60)
        raise RuntimeError("inaccessible")
    return get


_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_DATELINE = re.compile(r"^[A-ZÀ-Ý ,'-]{3,}[,.]?\s*\d|^\d{1,2}[/ .-]")


def _fold(w: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(c))


def _slug_words(url: str, min_words: int = 3, min_chars: int = 12) -> list[str]:
    path = [p for p in urlsplit(url).path.split("/") if p]
    for seg in reversed(path):
        seg = re.sub(r"\.(html?|php|aspx?)$", "", unquote(seg), flags=re.I)
        words = [w for w in re.split(r"[-_+.,]+", seg) if w]
        letters = [w for w in words if not w.isdigit()]
        if len(letters) >= min_words and sum(len(w) for w in letters) >= min_chars:
            return [_fold(w) for w in words if not re.fullmatch(r"\d{4,}|[0-9a-f]{8,}", w)]
    return []


def _span_in_text(text: str, words: list[str]) -> str | None:
    """Retrouve dans le texte la suite de mots de l'adresse, avec ses accents et sa casse d'origine.
    Comparaison lettre à lettre : « laffaire » (adresse) retrouve « l’affaire » (texte)."""
    toks = list(_WORD.finditer(text[:6000]))
    target = "".join(words)
    if not toks or not target:
        return None
    flat, starts, ends = "", {}, {}
    for i, t in enumerate(toks):
        starts[len(flat)] = i
        flat += _fold(t.group(0))
        ends[len(flat)] = i
    pos = flat.find(target)
    while pos >= 0:
        if pos in starts and pos + len(target) in ends:
            span = text[toks[starts[pos]].start():toks[ends[pos + len(target)]].end()]
            if "\n" not in span:
                return span
        pos = flat.find(target, pos + 1)
    return None


def title_of(text: str, url: str) -> str:
    """Titre plausible : celui que porte l'adresse (accents retrouvés dans le texte), sinon une première ligne
    qui ressemble à un titre, sinon le début du texte."""
    def from_slug(words: list[str]) -> str:
        t = _span_in_text(text, words) or " ".join(words)
        return (t[:1].upper() + t[1:])[:120]

    words = _slug_words(url)
    if words:
        return from_slug(words)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if 8 <= len(first) <= 110 and not first.endswith((".", ",", ";", ":")) and first.count(" ") <= 18 \
            and not _DATELINE.match(first) and not first[:1].islower():
        return first
    words = _slug_words(url, 1, 6)
    if words:
        return from_slug(words)
    first = re.sub(r"^[A-ZÀ-Ý][A-ZÀ-Ý ,'-]{2,}[,.]?\s*\d{1,2}\s+\w+\s+\d{4}\s*[-–—:]\s*", "", first)  # « VILLE, 14 AVRIL 2022 - »
    return (first[:90].rsplit(" ", 1)[0] + "…") if len(first) > 90 else (first or urlsplit(url).hostname or url)


def to_html(row: dict) -> bytes:
    text = row.get("text") or ""
    title = title_of(text, row.get("url") or "")
    paras = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if paras and paras[0] == title:
        paras = paras[1:]
    body = "\n".join(f"<p>{html.escape(p)}</p>" for p in paras)
    return (f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{html.escape(title)}</title></head>'
            f"<body><main><h1>{html.escape(title)}</h1>\n{body}\n</main></body></html>").encode("utf-8")


class FineWeb:
    def __init__(self, user_agent: str = "COQORIKO", get: Get | None = None, config: str = "fra_Latn"):
        self._get = get or _default_get(user_agent)
        self.config = config

    def _json(self, path: str, **params) -> dict:
        q = urllib.parse.urlencode({"dataset": DATASET, "config": self.config, **params})
        return json.loads(self._get(f"{API}/{path}?{q}"))

    def total(self) -> int:
        d = self._json("size")
        for sp in (d.get("size") or {}).get("splits") or []:
            if sp.get("split") == "train":
                return int(sp["num_rows"])
        raise RuntimeError("taille du jeu de données inconnue")

    def rows(self, offset: int, length: int = 100) -> list[dict]:
        d = self._json("rows", split="train", offset=offset, length=length)
        return [r["row"] for r in d.get("rows") or []]

    def sample(self, n: int, min_year: int = 2022, min_chars: int = 400, min_lang: float = 0.9,
               seed: int | None = None, max_requests: int | None = None,
               accept: Callable[[str], bool] | None = None, say: Callable[[str], None] = lambda _m: None,
               parallel: int = 4) -> list[dict]:
        """n pages tirées au hasard dans tout le jeu (paquets de 100, plusieurs à la fois), filtrées par année
        de collecte, longueur et fiabilité de la langue ; une seule page par site et par paquet (diversité)."""
        from concurrent.futures import ThreadPoolExecutor

        rnd = random.Random(seed)
        total = self.total()
        max_requests = max_requests or max(20, n // 5)
        out: list[dict] = []
        seen: set[str] = set()
        sent = 0
        with ThreadPoolExecutor(max(1, parallel)) as pool:
            while len(out) < n and sent < max_requests:
                k = min(parallel, max_requests - sent)
                offsets = [rnd.randrange(0, max(1, total - 100)) for _ in range(k)]
                sent += k
                for packet in pool.map(self._safe_rows, offsets):
                    hosts: set[str] = set()
                    for r in packet:
                        url = r.get("url") or ""
                        host = (urlsplit(url).hostname or "").lower()
                        try:
                            year = int((r.get("dump") or "CC-MAIN-0")[8:12])
                        except ValueError:
                            year = 0
                        if (year < min_year or len(r.get("text") or "") < min_chars
                                or (r.get("language_score") or 0) < min_lang
                                or not host or host in hosts or url in seen or (accept and not accept(url))):
                            continue
                        hosts.add(host)
                        seen.add(url)
                        out.append(r)
                if sent % 40 < k:
                    say(f"FineWeb-2 : {min(len(out), n)} pages retenues après {sent} paquets…")
        return out[:n]

    def _safe_rows(self, offset: int) -> list[dict]:
        try:
            return self.rows(offset)
        except Exception:  # un paquet en échec est simplement ignoré
            return []
