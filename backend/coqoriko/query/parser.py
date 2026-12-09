"""Analyse des requêtes : opérateurs avancés, expressions exactes, exclusions.

Opérateurs pris en charge : ``site:``, ``filetype:``, ``before:``, ``after:``, ``intitle:``,
``inurl:``, ``lang:``, ``"expression exacte"``, ``-mot``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..text import ALL_STOPWORDS, analyze, fold, normalize_term, signed_tokens, words

_TOKEN = re.compile(r'(-?)(?:(\w+):)?("([^"]*)"?|\S+)', re.UNICODE)
OPERATORS = {"site", "filetype", "before", "after", "intitle", "inurl", "lang"}


@dataclass
class QueryPlan:
    raw: str
    text: str = ""  # requête libre sans opérateurs
    terms: list[str] = field(default_factory=list)  # termes d'index obligatoires (normalisés)
    optional_terms: list[str] = field(default_factory=list)  # mots vides conservés, etc.
    signed_terms: list[str] = field(default_factory=list)  # « utc-10 » : renforce sans être exigé
    surface: list[str] = field(default_factory=list)  # mots tels que saisis (pour correction / surlignage)
    phrases: list[str] = field(default_factory=list)  # expressions exactes (texte replié)
    excluded: list[str] = field(default_factory=list)
    excluded_phrases: list[str] = field(default_factory=list)
    site: list[str] = field(default_factory=list)
    excluded_sites: list[str] = field(default_factory=list)
    filetype: str | None = None
    before: float | None = None
    after: float | None = None
    intitle: list[str] = field(default_factory=list)
    inurl: list[str] = field(default_factory=list)
    lang: str | None = None

    @property
    def has_filters(self) -> bool:
        return bool(self.site or self.excluded_sites or self.filetype or self.before or self.after
                    or self.intitle or self.inurl or self.lang or self.excluded or self.excluded_phrases)

    @property
    def all_terms(self) -> list[str]:
        return list(dict.fromkeys(self.terms + self.intitle))


def _parse_date(v: str) -> float | None:
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
    return None


def parse_query(q: str) -> QueryPlan:
    q = (q or "").strip()[:500]
    plan = QueryPlan(raw=q)
    free: list[str] = []
    for m in _TOKEN.finditer(q):
        neg, op, whole, quoted = m.group(1), (m.group(2) or "").lower(), m.group(3), m.group(4)
        value = quoted if quoted is not None else whole
        if op and op not in OPERATORS:
            # "http://…" ou "mot:mot" : traité comme texte libre
            value = f"{m.group(2)}:{value}"
            op = ""
        if op == "site":
            v = value.lower().strip().lstrip("*.").rstrip("/")
            v = re.sub(r"^https?://", "", v)
            (plan.excluded_sites if neg else plan.site).append(v)
        elif op == "filetype":
            plan.filetype = value.lower().lstrip(".")
        elif op == "before":
            plan.before = _parse_date(value)
        elif op == "after":
            plan.after = _parse_date(value)
        elif op == "intitle":
            plan.intitle.extend(analyze(value))
            free.append(value)
        elif op == "inurl":
            plan.inurl.append(value.lower())
        elif op == "lang":
            plan.lang = value.lower()[:2]
        elif quoted is not None:
            phrase = " ".join(fold(w) for w in words(value))
            if not phrase:
                continue
            if neg:
                plan.excluded_phrases.append(phrase)
            else:
                plan.phrases.append(phrase)
                free.append(value)
        elif neg and len(whole) > 1:
            plan.excluded.extend(analyze(value, keep_stopwords=True))
        else:
            free.append(value)
    plan.text = " ".join(free)
    plan.surface = words(plan.text)
    content = [normalize_term(w) for w in plan.surface if fold(w) not in ALL_STOPWORDS]
    stop = [normalize_term(w) for w in plan.surface if fold(w) in ALL_STOPWORDS]
    if not content and stop:
        content, stop = stop, []  # requête uniquement composée de mots vides (« the who »)
    plan.terms = list(dict.fromkeys(content))
    plan.optional_terms = list(dict.fromkeys(stop))
    plan.signed_terms = list(dict.fromkeys(signed_tokens(plan.text)))
    return plan
