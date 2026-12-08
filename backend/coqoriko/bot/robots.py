"""Analyseur robots.txt conforme à la RFC 9309 (Robots Exclusion Protocol).

* Groupes par User-agent (correspondance insensible à la casse sur le jeton produit).
* Règles allow/disallow avec jokers ``*`` et ancre de fin ``$``.
* La règle la plus spécifique (la plus longue) l'emporte ; en cas d'égalité, ``allow`` l'emporte.
* ``Crawl-delay`` (extension non standard) est respecté, plafonné par la configuration.
* Lignes ``Sitemap``.
* Statut HTTP : 2xx → règles appliquées ; 4xx → exploration autorisée ; 5xx / erreur réseau →
  exploration interdite (on réessaiera plus tard), comme le recommande la RFC.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

MAX_ROBOTS_BYTES = 500 * 1024  # la RFC impose d'analyser au moins 500 Kio


@dataclass
class Rule:
    allow: bool
    pattern: str
    regex: re.Pattern

    @property
    def specificity(self) -> int:
        return len(self.pattern)


@dataclass
class Group:
    agents: list[str] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    crawl_delay: float | None = None


def _compile(pattern: str) -> re.Pattern:
    anchored = pattern.endswith("$")
    if anchored:
        pattern = pattern[:-1]
    rx = "".join(".*" if ch == "*" else re.escape(ch) for ch in pattern)
    return re.compile("^" + rx + ("$" if anchored else ""))


def _norm_path(p: str) -> str:
    # comparaison sur forme décodée pour les caractères non réservés
    try:
        return unquote(p)
    except Exception:
        return p


class RobotsTxt:
    def __init__(self, text: str = "", status: int = 200):
        self.status = status
        self.groups: list[Group] = []
        self.sitemaps: list[str] = []
        if 200 <= status < 300:
            self._parse(text[:MAX_ROBOTS_BYTES])

    def _parse(self, text: str) -> None:
        current: Group | None = None
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if key == "user-agent":
                if current is None or not last_was_agent:
                    current = Group()
                    self.groups.append(current)
                current.agents.append(value.lower())
                last_was_agent = True
                continue
            if key == "sitemap":
                if value:
                    self.sitemaps.append(value)
                continue
            last_was_agent = False
            if current is None:
                continue
            if key in ("allow", "disallow"):
                if not value:
                    continue  # "Disallow:" vide = tout autorisé
                if not value.startswith("/") and not value.startswith("*"):
                    value = "/" + value
                value = _norm_path(value)
                current.rules.append(Rule(key == "allow", value, _compile(value)))
            elif key == "crawl-delay":
                try:
                    current.crawl_delay = max(0.0, float(value))
                except ValueError:
                    pass

    def _groups_for(self, agent: str) -> list[Group]:
        agent = agent.lower().split("/")[0].strip()
        specific = [g for g in self.groups if any(a != "*" and a.split("/")[0].strip() == agent for a in g.agents)]
        if specific:
            return specific
        return [g for g in self.groups if "*" in g.agents]

    def can_fetch(self, agent_token: str, url: str) -> bool:
        if 400 <= self.status < 500:
            return True
        if self.status >= 500 or self.status < 200:
            return False
        p = urlsplit(url)
        path = _norm_path((p.path or "/") + ("?" + p.query if p.query else ""))
        if path == "/robots.txt":
            return True
        best: Rule | None = None
        for g in self._groups_for(agent_token):
            for r in g.rules:
                if r.regex.match(path):
                    if (
                        best is None
                        or r.specificity > best.specificity
                        or (r.specificity == best.specificity and r.allow and not best.allow)
                    ):
                        best = r
        return True if best is None else best.allow

    def crawl_delay(self, agent_token: str) -> float | None:
        delays = [g.crawl_delay for g in self._groups_for(agent_token) if g.crawl_delay is not None]
        return max(delays) if delays else None
