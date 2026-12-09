"""Correction orthographique, synonymes, autocomplétion et recherches associées.

Toutes les suggestions proviennent de données réellement présentes dans l'index
(vocabulaire, titres des documents) ou de ressources linguistiques identifiables
(fichier de synonymes versionné). Aucune tendance n'est inventée.
"""
from __future__ import annotations

import bisect
import re
import math
import logging
import threading
import time
from collections import defaultdict

from ..config import PACKAGE_DIR
from ..db import Database
from ..text import ALL_STOPWORDS, fold, normalize_term, words


log = logging.getLogger("coqoriko.query")


def _edit_distance(a: str, b: str, max_d: int) -> int:
    """Distance de Damerau-Levenshtein (transpositions adjacentes) bornée."""
    if abs(len(a) - len(b)) > max_d:
        return max_d + 1
    prev2 = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
            best = min(best, cur[j])
        if best > max_d:
            return max_d + 1
        prev2, prev = prev, cur
    return prev[-1]


def _deletes(word: str, d: int) -> set[str]:
    out = {word}
    frontier = {word}
    for _ in range(d):
        nxt = set()
        for w in frontier:
            for i in range(len(w)):
                nxt.add(w[:i] + w[i + 1:])
        out |= nxt
        frontier = nxt
    return out


class SpellChecker:
    """Correcteur de type SymSpell construit sur le vocabulaire de l'index."""

    def __init__(self, vocab: list[tuple[str, int]], max_distance: int = 2):
        self.max_d = max_distance
        self.freq: dict[str, int] = {}
        self.index: dict[str, list[str]] = defaultdict(list)
        for term, df in vocab:
            if not term.isalpha() or len(term) < 3 or len(term) > 25:
                continue
            self.freq[term] = df
            for d in _deletes(term, self._dist_for(term)):
                self.index[d].append(term)

    def _dist_for(self, w: str) -> int:
        return 1 if len(w) <= 7 else self.max_d

    def known(self, term: str) -> bool:
        return term in self.freq

    def correct(self, term: str) -> str | None:
        if term in self.freq or not term.isalpha() or len(term) < 3:
            return None
        md = self._dist_for(term)
        best, best_key = None, None
        for d in _deletes(term, md):
            for cand in self.index.get(d, ()):
                dist = _edit_distance(term, cand, md)
                if dist > md:
                    continue
                key = (dist, -self.freq[cand], cand)
                if best_key is None or key < best_key:
                    best, best_key = cand, key
        return best


def load_synonyms() -> dict[str, list[str]]:
    """Fichier ``data/synonyms_fr.txt`` : un groupe de synonymes par ligne, séparés par des virgules."""
    groups: dict[str, list[str]] = {}
    p = PACKAGE_DIR / "data" / "synonyms_fr.txt"
    if not p.exists():
        return groups
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        members = [normalize_term(w.strip()) for w in line.split(",") if w.strip()]
        members = [m for m in members if " " not in m]
        for m in members:
            groups.setdefault(m, [])
            groups[m].extend(x for x in members if x != m and x not in groups[m])
    return groups


class Suggester:
    """Autocomplétion à partir des titres réellement indexés (n-grammes de 1 à 4 mots)."""

    def __init__(self, entries: dict[str, float]):
        items = sorted(((fold(k), k, w) for k, w in entries.items()), key=lambda x: x[0])
        self.keys = [i[0] for i in items]
        self.display = [i[1] for i in items]
        self.weight = [i[2] for i in items]

    @classmethod
    def from_db(cls, db: Database, limit_docs: int = 200_000) -> "Suggester":
        entries: dict[str, float] = defaultdict(float)
        rows = db.query("SELECT title, authority, quality FROM documents WHERE indexed_at IS NOT NULL AND title IS NOT NULL "
                        "AND spam_score < 0.3 ORDER BY authority DESC LIMIT ?", (limit_docs,))
        for r in rows:
            wgt = 1.0 + 5 * float(r["authority"] or 0) + float(r["quality"] or 0)
            for part in re.split(r"\s[|—–\-:·]\s|\s*[|—–]\s*", r["title"]):
                cls._add_grams(entries, [w.lower() for w in words(part) if len(w) < 30], wgt)
        return cls(entries)

    @staticmethod
    def _add_grams(entries: dict, toks: list[str], wgt: float) -> None:
        for i in range(len(toks)):
            if fold(toks[i]) in ALL_STOPWORDS:
                continue
            for n in range(1, 5):
                gram = toks[i:i + n]
                if len(gram) < n:
                    break
                if fold(gram[-1]) in ALL_STOPWORDS:
                    continue
                entries[" ".join(gram)] += wgt

    def suggest(self, prefix: str, limit: int = 8) -> list[str]:
        p = " ".join(fold(w) for w in words(prefix))
        if prefix.endswith(" ") and p:
            p += " "
        if len(p) < 1:
            return []
        lo = bisect.bisect_left(self.keys, p)
        hits = []
        for i in range(lo, min(lo + 5000, len(self.keys))):
            if not self.keys[i].startswith(p):
                break
            if self.keys[i] == p.strip():
                continue
            hits.append((self.weight[i] * (1.0 / (1 + 0.15 * len(self.keys[i]))), self.display[i]))
        hits.sort(reverse=True)
        out, seen = [], set()
        for _, d in hits:
            if d not in seen:
                seen.add(d)
                out.append(d)
            if len(out) >= limit:
                break
        return out


# Suffixes dérivationnels et flexionnels français (formes sans accents), du plus long au plus court.
_FAMILY_SUFFIXES = (
    "issements", "issement", "ements", "ement", "ations", "ation", "atrices", "atrice", "ateurs", "ateur",
    "euses", "euse", "eurs", "eur", "istes", "iste", "ismes", "isme", "iques", "ique", "ables", "able",
    "ibles", "ible", "ages", "age", "ees", "ee", "er", "ir", "es", "e",
)
_FAMILY_MIN_ROOT = 5


def family_key(term: str) -> str:
    """Clé de famille morphologique : « compost », « compostage », « composter » → « compost ».

    Volontairement prudente (racine d'au moins 5 lettres) ; elle ne sert qu'à **ajouter** des
    variantes, pondérées comme des synonymes, jamais à remplacer le terme de la requête.
    """
    for suf in _FAMILY_SUFFIXES:
        if term.endswith(suf) and len(term) - len(suf) >= _FAMILY_MIN_ROOT:
            return term[: -len(suf)]
    return term


def build_families(vocab: list[tuple[str, int]], min_df: int = 1) -> dict[str, list[str]]:
    groups: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for term, df in vocab:
        if df >= min_df and term.isalpha() and len(term) >= _FAMILY_MIN_ROOT:
            groups[family_key(term)].append((df, term))
    return {k: [t for _, t in sorted(v, reverse=True)] for k, v in groups.items() if len(v) > 1}


class LanguageResources:
    """Ressources linguistiques reconstruites périodiquement à partir de l'index."""

    def __init__(self, db: Database, engine, refresh_s: int = 300):
        self.db = db
        self.engine = engine
        self.refresh_s = refresh_s
        self._ts = 0.0
        self._lock = threading.Lock()
        self._build_lock = threading.Lock()
        self._building = False
        self.spell: SpellChecker | None = None
        self.suggester: Suggester | None = None
        self.synonyms = load_synonyms()
        self.families: dict[str, list[str]] = {}

    def _build(self) -> None:
        vocab = self.engine.vocabulary()
        # Sur un gros index, les mots vus dans un seul document sont surtout des coquilles :
        # ils ne servent pas de cible de correction (et le correcteur se construit 3× plus vite).
        spell_vocab = [x for x in vocab if x[1] >= 2] if len(vocab) > 20_000 else vocab
        spell, families, suggester = SpellChecker(spell_vocab), build_families(vocab), Suggester.from_db(self.db)
        with self._lock:  # remplacement atomique : les requêtes en cours gardent l'ancienne version
            self.spell, self.families, self.suggester = spell, families, suggester
            self._ts = time.time()

    def refresh(self, force: bool = False) -> None:
        """Première construction : synchrone. Ensuite, reconstruction en arrière-plan quand les
        ressources ont plus de ``refresh_s`` secondes, sans jamais bloquer une requête."""
        if force or self.spell is None:
            with self._build_lock:
                if force or self.spell is None:
                    self._build()
            return
        if time.time() - self._ts < self.refresh_s or self._building:
            return
        with self._lock:
            if self._building:
                return
            self._building = True

        def run():
            try:
                with self._build_lock:
                    self._build()
            except Exception:  # une erreur de reconstruction ne doit pas interrompre le service
                log.exception("reconstruction des ressources linguistiques")
            finally:
                self._building = False

        threading.Thread(target=run, name="coqoriko-lang-refresh", daemon=True).start()

    def correct_query(self, surface: list[str]) -> tuple[str | None, list[str]]:
        """Renvoie (requête corrigée affichable, termes corrigés) ou (None, [])."""
        self.refresh()
        assert self.spell is not None
        if not self.spell.freq:
            return None, []
        changed = False
        out_words, out_terms = [], []
        for w in surface:
            f = fold(w)
            if f in ALL_STOPWORDS or w.isdigit():
                out_words.append(w)
                continue
            t = normalize_term(w)
            if (self.spell.known(t) or any(self.spell.known(x) for x in self.synonyms.get(t, []))
                    or (len(t) >= _FAMILY_MIN_ROOT and family_key(t) in self.families)):
                out_words.append(w)
                out_terms.append(t)
                continue
            c = self.spell.correct(t)
            if c:
                changed = True
                out_words.append(c)
                out_terms.append(c)
            else:
                out_words.append(w)
                out_terms.append(t)
        return (" ".join(out_words), out_terms) if changed else (None, [])

    def expand(self, terms: list[str], variants: int = 3) -> dict[str, str]:
        """Synonymes et variantes morphologiques présentes dans l'index : {terme_ajouté: terme_d_origine}."""
        out = {}
        for t in terms:
            for s in self.synonyms.get(t, [])[:4]:
                if s not in terms:
                    out[s] = t
            if variants and len(t) >= _FAMILY_MIN_ROOT:
                fam = self.families.get(family_key(t), [])
                for v in [x for x in fam if x != t and x not in terms][:variants]:
                    out.setdefault(v, t)
        return out

    def suggest(self, prefix: str, limit: int = 8) -> list[str]:
        self.refresh()
        return self.suggester.suggest(prefix, limit) if self.suggester else []

    def related(self, query: str, titles: list[str], limit: int = 6) -> list[str]:
        """Recherches associées : n-grammes fréquents dans les titres des meilleurs résultats,
        combinés aux mots de la requête."""
        qf = {fold(w) for w in words(query)}
        counts: dict[str, float] = defaultdict(float)
        for rank, t in enumerate(titles):
            toks = [w.lower() for w in words(t)]
            for n in (1, 2):
                for i in range(len(toks) - n + 1):
                    gram = toks[i:i + n]
                    fg = [fold(g) for g in gram]
                    if any(g in ALL_STOPWORDS or g in qf or len(g) < 3 or g.isdigit() for g in fg):
                        continue
                    counts[" ".join(gram)] += 1.0 / math.log2(rank + 2)
        base = " ".join(w for w in words(query))
        ranked = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
        out = []
        for g, c in ranked:
            if c < 0.6:
                continue
            out.append(f"{base} {g}")
            if len(out) >= limit:
                break
        return out
