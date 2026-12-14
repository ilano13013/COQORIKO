"""COQORIKO Search — orchestration d'une recherche :
analyse → correction → expansion → rappel (index) → filtres → classement (Rank) → extraits.
"""
from __future__ import annotations

import dataclasses
import json
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .espaces import domain_sql, host_matches
from .press import PRESS_SNIPPET_CHARS, is_press
from .db import Database
from .index.engine import IndexEngine
from .metrics import SearchMetrics
from .query.intent import detect_intent
from .query.language import LanguageResources
from .query.parser import QueryPlan, parse_query
from .rank.ranker import Scored, bm25f, diversify, freshness, merge_weights, url_depth_score
from .settings_store import get_setting
from .text import ALL_STOPWORDS, analyze, fold, folded_words, normalize_term, split_sentences, stem, strip_reference_marks, words

META_COLS = ("id, url, canonical_url, domain, title, description, lang, country, published_at, modified_at, crawled_at, "
             "content_type, category, authority, quality, spam_score, len_title, len_desc, len_body, len_url, len_anchor, "
             "nosnippet, images, videos")
TIME_RANGES = {"day": 1, "week": 7, "month": 31, "year": 366}
FILETYPE_CT = {"html": "text/html", "htm": "text/html", "pdf": "application/pdf"}
MAX_CANDIDATES_META = 2000
STAGE2 = 60
SNIPPET_CHARS = 60_000  # zone du document où chercher l'extrait
STAGE2_CHARS = 12_000  # début du texte analysé pour la phrase et la proximité (≈ 2 000 mots)


@dataclass
class SearchResponse:
    query: str
    results: list[dict] = field(default_factory=list)
    total: int = 0
    page: int = 1
    per_page: int = 10
    took_ms: float = 0.0
    corrected_query: str | None = None
    suggested_query: str | None = None
    intent: dict = field(default_factory=dict)
    related: list[str] = field(default_factory=list)
    vertical: str = "web"
    total_is_estimate: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _highlight_segments(text: str, qterms: set[str]) -> list[dict]:
    """Découpe le texte en segments {t, h} — le frontend affiche sans HTML (pas de risque XSS)."""
    segs: list[dict] = []
    last = 0
    for m in re.finditer(r"[^\W_]+", text):
        if normalize_term(m.group(0)) in qterms:
            if m.start() > last:
                segs.append({"t": text[last:m.start()], "h": False})
            segs.append({"t": m.group(0), "h": True})
            last = m.end()
    if last < len(text):
        segs.append({"t": text[last:], "h": False})
    merged: list[dict] = []
    for s in segs:
        if merged and merged[-1]["h"] == s["h"]:
            merged[-1]["t"] += s["t"]
        else:
            merged.append(dict(s))
    return merged


_ACCENTS = str.maketrans({**{c: b for c, b in zip("àâäáãåçéèêëíìîïñóòôöõúùûüýÿ", "aaaaaaceeeeiiiinooooouuuuyy")},
                          "œ": "oe", "æ": "ae", "’": "'"})


def _fast_fold(text: str) -> str:
    """Minuscules sans accents, en C (str.translate) : préfiltre rapide, pas une normalisation complète."""
    return text.lower().translate(_ACCENTS)


def make_snippet(content: str, description: str, qterms: set[str], max_len: int = 280) -> tuple[str, list[dict]]:
    best, best_score = "", -1.0
    prefixes = {t[:4] for t in qterms if t}
    n_q = len(qterms)
    sents: list[tuple[int, str]] = []
    # Une seule passe de nettoyage sur le texte, et seulement les 600 premières phrases (+1 pour l'aperçu
    # de la suivante) : découper un article entier coûtait ≈ 10 ms par résultat.
    for li, line in enumerate(strip_reference_marks(content[:60000]).split("\n") if content else []):
        if len(sents) > 600:
            break
        for x in split_sentences(line):
            sents.append((li, x))
    for i, (li, s) in enumerate(sents[:600]):
        if len(s) < 25 or (len(s) < 90 and not re.search(r"[.!?…:;]$", s) and s == s.strip() and i < len(sents) - 1
                           and sents[i + 1][0] != li):
            continue  # titres de section : on préfère une phrase complète
        if i >= 5 and prefixes:
            ff = _fast_fold(s)
            if not any(p in ff for p in prefixes):
                continue  # aucun terme de la requête possible dans cette phrase
        toks = {normalize_term(w) for w in words(s)}
        hit = len(toks & qterms)
        score = hit + (0.3 if i < 5 else 0) - (0.002 * len(s) if len(s) > max_len else 0) - (0.6 if len(s) < 60 else 0)
        if score > best_score:
            best, best_score = s, score
            if i + 1 < len(sents) and len(s) < 120 and sents[i + 1][0] == li:
                best = s + " " + sents[i + 1][1]
        if n_q and hit >= n_q and i >= 5 and len(s) >= 60:
            break  # phrase complète contenant tous les termes : une suivante ne peut pas faire mieux
    if best_score <= 0.3 and description:
        best = description
    if not best:
        best = description or (content[:max_len] if content else "")
    best = re.sub(r"(\s*\.\s*){2,}", ". ", best).strip(" .")
    if len(best) > max_len:
        cut = best[:max_len]
        best = cut[: cut.rfind(" ")] + " …" if " " in cut else cut + "…"
    return best, _highlight_segments(best, qterms)


_SITE_SUFFIX = re.compile(r"\s+[—–|·-]\s+[^—–|·]*$")


def _title_match(title: str, match_terms: tuple[list[str], dict[str, str]]) -> float:
    """Part du titre couverte par la requête × part de la requête présente dans le titre.

    « République » pour « république » vaut 1 ; « Seconde République (Espagne) » 1/3 ; le nom du site
    en fin de titre (« — Wikipédia », « | Insee ») est ignoré."""
    required, syn = match_terms  # termes saisis ; variante ou synonyme -> terme saisi
    main = title
    for _ in range(2):  # « Titre | Rubrique | Site »
        main = _SITE_SUFFIX.sub("", main) or main
    toks = set(analyze(main))
    if not toks or not required:
        return 0.0
    covered = {t for t in required if t in toks} | {syn[s] for s in toks if s in syn}
    precision = sum(1 for t in toks if t in required or t in syn) / len(toks)
    return precision * len(covered) / len(required)


def _merge_split(tokens: list[str], targets: set[str]) -> list[str]:
    """Soude deux mots consécutifs quand leur concaténation est un mot de la requête."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        if i + 1 < len(tokens) and tokens[i] + tokens[i + 1] in targets:
            out.append(tokens[i] + tokens[i + 1])
            i += 2
        else:
            out.append(tokens[i])
            i += 1
    return out


def _proximity(tokens: list[str], terms: list[str]) -> float:
    pos = {t: [] for t in terms}
    for i, t in enumerate(tokens):
        if t in pos:
            pos[t].append(i)
    present = [t for t in terms if pos[t]]
    if len(present) < 2:
        return 0.0
    events = sorted((p, t) for t in present for p in pos[t])
    need = len(present)
    count: dict[str, int] = {}
    have = 0
    best = 10**9
    j = 0
    for i in range(len(events)):
        t = events[i][1]
        count[t] = count.get(t, 0) + 1
        if count[t] == 1:
            have += 1
        while have == need:
            best = min(best, events[i][0] - events[j][0] + 1)
            tj = events[j][1]
            count[tj] -= 1
            if count[tj] == 0:
                have -= 1
            j += 1
    return min(1.0, need / best) if best < 10**9 else 0.0


class SearchService:
    def __init__(self, db: Database, engine: IndexEngine, lang: LanguageResources, metrics: SearchMetrics | None = None):
        self.db = db
        self.engine = engine
        self.lang = lang
        self.metrics = metrics
        self._sites_cache: tuple[float, set[str]] = (0.0, set())
        # Cache de résultats en mémoire (LRU + durée de vie courte). Il ne contient que des
        # réponses déjà publiques, jamais associées à un utilisateur.
        self._cache: "OrderedDict[tuple, tuple[float, SearchResponse]]" = OrderedDict()
        self._cache_lock = threading.Lock()
        self.cache_ttl = 60.0
        self.cache_size = 2000

    def weights(self, override: dict | None = None) -> dict[str, float]:
        w = merge_weights(get_setting(self.db, "rank.weights", {}))
        if override:
            w = merge_weights({**w, **override})
        return w

    def known_sites(self) -> set[str]:
        ts, sites = self._sites_cache
        if time.time() - ts > 300:
            sites = {r["domain"] for r in self.db.query("SELECT DISTINCT domain FROM documents LIMIT 100000")}
            self._sites_cache = (time.time(), sites)
        return sites

    # ------------------------------------------------------------------
    def _docs_meta(self, ids: list[int]) -> dict[int, dict]:
        out: dict[int, dict] = {}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in self.db.query(f"SELECT {META_COLS} FROM documents WHERE id IN ({self.db.in_clause(chunk)})", chunk):
                out[r["id"]] = r
        return out

    def _contents(self, ids: list[int], max_chars: int | None = None) -> dict[int, str]:
        out: dict[int, str] = {}
        col = f"substr(content, 1, {int(max_chars)}) AS content" if max_chars else "content"
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            for r in self.db.query(f"SELECT id, {col} FROM documents WHERE id IN ({self.db.in_clause(chunk)})", chunk):
                out[r["id"]] = r["content"] or ""
        return out

    def _passes_filters(self, d: dict, plan: QueryPlan, lang: str | None, since: float | None) -> bool:
        dom = d["domain"].split(":")[0]
        url_l = d["url"].lower()
        if plan.site:
            ok = False
            for s in plan.site:
                host, _, path = s.partition("/")
                if (dom == host or dom.endswith("." + host) or d["domain"] == host) and (not path or ("/" + path) in url_l):
                    ok = True
            if not ok:
                return False
        for s in plan.excluded_sites:
            if dom == s or dom.endswith("." + s):
                return False
        if plan.filetype:
            ft = plan.filetype
            path = urlsplit(d["url"]).path.lower()
            ct = FILETYPE_CT.get(ft)
            if not (path.endswith("." + ft) or (ct and (d.get("content_type") or "").startswith(ct))):
                return False
        date = d.get("published_at") or d.get("modified_at")
        if plan.before and not (date and date < plan.before):
            return False
        if plan.after and not (date and date >= plan.after):
            return False
        if since and not (date and date >= since):
            return False
        want_lang = plan.lang or lang
        if want_lang and d.get("lang") and d["lang"] != want_lang:
            return False
        for frag in plan.inurl:
            if frag not in fold(url_l):
                return False
        return True

    def search(self, q: str, page: int = 1, per_page: int = 10, lang: str | None = None, time_range: str | None = None,
               vertical: str = "web", explain: bool = False, weights: dict | None = None, record: bool = True,
               sort: str = "relevance", restrict: tuple[str, ...] | None = None) -> SearchResponse:
        """``restrict`` : hôtes autorisés (moteur pour votre site) ; sous-domaines compris."""
        restrict = tuple(restrict) if restrict else None
        if explain or weights or not self.cache_ttl:
            return self._search(q, page, per_page, lang, time_range, vertical, explain, weights, record, sort, restrict)
        t0 = time.perf_counter()
        key = (q.strip(), page, per_page, lang, time_range, vertical, sort, restrict, self.engine.stats().n_docs)
        now = time.monotonic()
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < self.cache_ttl:
                self._cache.move_to_end(key)
                resp = dataclasses.replace(hit[1], took_ms=round((time.perf_counter() - t0) * 1000, 2))
                if record and self.metrics:
                    self.metrics.record(resp.took_ms, resp.total == 0)
                return resp
        resp = self._search(q, page, per_page, lang, time_range, vertical, explain, weights, record, sort, restrict)
        with self._cache_lock:
            self._cache[key] = (now, resp)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return resp

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def _search(self, q: str, page: int, per_page: int, lang: str | None, time_range: str | None,
                vertical: str, explain: bool, weights: dict | None, record: bool, sort: str,
                restrict: tuple[str, ...] | None = None) -> SearchResponse:
        t0 = time.perf_counter()
        page = max(1, min(int(page or 1), 50))
        per_page = max(1, min(int(per_page or 10), 50))
        resp = SearchResponse(query=q, page=page, per_page=per_page, vertical=vertical)
        plan = parse_query(q)
        if not (plan.terms or plan.phrases or plan.site or plan.intitle):
            resp.took_ms = round((time.perf_counter() - t0) * 1000, 2)
            return resp
        w = self.weights(weights)
        intent = detect_intent(plan.text or q, self.known_sites())
        resp.intent = {"principale": intent.primary, "scores": intent.scores}
        if intent.navigational_target:
            resp.intent["site"] = intent.navigational_target

        scored, total = self._rank(plan, w, intent, lang, time_range, vertical, explain, sort, restrict)
        # Correction orthographique
        corrected, cterms = self.lang.correct_query(plan.surface)
        if corrected:
            known_syn = all(self.lang.spell and (self.lang.spell.known(t) or any(
                self.lang.spell.known(s) for s in self.lang.synonyms.get(t, []))) for t in plan.terms)
            if total == 0:
                plan2 = parse_query(q.replace(plan.text, corrected) if plan.text else corrected)
                s2, t2 = self._rank(plan2, w, intent, lang, time_range, vertical, explain, sort, restrict)
                if t2 > 0:
                    scored, total, plan = s2, t2, plan2
                    resp.corrected_query = plan2.raw
            elif not known_syn:
                resp.suggested_query = q.replace(plan.text, corrected) if plan.text else corrected

        resp.total = total
        resp.total_is_estimate = total >= MAX_CANDIDATES_META
        start = (page - 1) * per_page
        page_items = scored[start:start + per_page]
        # termes significatifs uniquement : les mots vides optionnels (« du », « de »…) ne choisissent
        # ni ne colorent les extraits
        qterms = set(plan.terms) | set(plan.intitle) | set(self.lang.expand(plan.terms))
        if not qterms:
            qterms = set(plan.optional_terms)
        for ph in plan.phrases:
            qterms |= set(analyze(ph, keep_stopwords=True))
        if vertical == "images":
            resp.results, resp.total = self._image_results(scored[:100], qterms, start, per_page)
        elif vertical == "videos":
            resp.results, resp.total = self._video_results(scored, start, per_page)
        else:
            contents = self._contents([s.doc_id for s in page_items], SNIPPET_CHARS)
            for s in page_items:
                d = s.doc
                press = is_press(d["domain"])
                if d.get("nosnippet") or (press and PRESS_SNIPPET_CHARS == 0):
                    snippet, segs = "", []
                else:  # presse : très court extrait seulement (droit voisin, voir press.py)
                    snippet, segs = make_snippet(contents.get(s.doc_id, ""), d.get("description") or "", qterms,
                                                 **({"max_len": PRESS_SNIPPET_CHARS} if press else {}))
                item = {
                    "id": s.doc_id, "url": d["url"], "domain": d["domain"], "title": d.get("title") or d["url"],
                    "title_segments": _highlight_segments(d.get("title") or d["url"], qterms),
                    "snippet": snippet, "snippet_segments": segs, "lang": d.get("lang"),
                    "published_at": d.get("published_at"), "category": d.get("category"),
                    # date affichée : publication pour l'actualité, sinon dernière modification connue
                    "date": (d.get("published_at") if d.get("category") == "news"
                             else d.get("modified_at") or d.get("published_at")),
                    "crawled_at": d.get("crawled_at"),
                }
                if explain:
                    item["score"] = round(s.score, 4)
                    item["features"] = s.features
                resp.results.append(item)
            if page == 1 and scored:
                resp.related = self.lang.related(plan.text or q, [re.split(r"\s[|—–]\s|\s\|", s.doc.get("title") or "")[0]
                                                                  for s in scored[:10] if (s.doc.get("spam_score") or 0) < 0.3])
        resp.took_ms = round((time.perf_counter() - t0) * 1000, 2)
        if record and self.metrics:
            self.metrics.record(resp.took_ms, resp.total == 0)
        return resp

    # ------------------------------------------------------------------
    def _rank(self, plan: QueryPlan, w: dict, intent, lang, time_range, vertical, explain, sort,
              restrict: tuple[str, ...] | None = None) -> tuple[list[Scored], int]:
        st = self.engine.stats()
        if st.n_docs == 0:
            return [], 0
        phrase_terms = [t for ph in plan.phrases for t in analyze(ph)]
        required = list(dict.fromkeys(plan.terms + phrase_terms + plan.intitle))
        syn = self.lang.expand(required)  # synonyme -> terme d'origine
        term_weights = {t: 1.0 for t in required}
        for s_, orig in syn.items():
            term_weights[s_] = w["synonym_factor"]
        for t in plan.optional_terms:
            term_weights.setdefault(t, 0.15)
        for t in plan.signed_terms:
            term_weights.setdefault(t, 1.0)  # nombre signé : distingue « utc-10 » de « utc+10 », sans être exigé
        lookup = list(term_weights)
        match_terms = (required, syn)
        if not lookup and plan.site:
            # requête « site:exemple.fr » seule : on liste les documents du site par autorité
            cond, params = domain_sql((plan.site[0].partition("/")[0],))
            if restrict:
                rcond, rparams = domain_sql(restrict)
                cond, params = f"{cond} AND {rcond}", params + rparams
            rows = self.db.query(f"SELECT id FROM documents WHERE {cond} ORDER BY authority DESC LIMIT 1000", params)
            from .index.engine import Candidate
            cands = {r["id"]: Candidate(r["id"]) for r in rows}
        else:
            cands = self.engine.candidates(lookup, raw_query=plan.text, **({"domains": restrict} if restrict else {}))
        if not cands:
            return [], 0
        # Exclusions
        if plan.excluded:
            excl = self.engine.candidates(plan.excluded, per_term_limit=100_000)
            for i in excl:
                cands.pop(i, None)
        # Couverture : chaque terme requis doit être satisfait (terme ou synonyme)
        def covered(c) -> float:
            if not required or c.engine_score is not None:
                return 1.0
            n = 0
            for t in required:
                if t in c.postings or any(o == t and s_ in c.postings for s_, o in syn.items()):
                    n += 1
            return n / len(required)

        cov = {i: covered(c) for i, c in cands.items()}
        strict = [i for i, v in cov.items() if v >= 1.0]
        pool = strict
        if len(strict) < 10 and len(required) >= 3 and not plan.phrases:
            pool = [i for i, v in cov.items() if v >= math.ceil(0.6 * len(required)) / len(required)]
        if plan.intitle:
            pool = [i for i in pool if all(cands[i].postings.get(t) and cands[i].postings[t].tf_title > 0 for t in plan.intitle)]
        if not pool:
            return [], 0
        dfs = self.engine.doc_freqs(lookup)
        # Pré-classement BM25 pour borner le chargement des métadonnées
        pre = []
        for i in pool:
            c = cands[i]
            if c.engine_score is not None:
                pre.append((c.engine_score, i))
            else:
                approx = sum(term_weights.get(t, 0) * (p.tf_title * 3 + p.tf_anchor * 2 + p.tf_url * 1.5 + p.tf_desc
                                                        + math.log1p(p.tf_body)) for t, p in c.postings.items())
                pre.append((approx, i))
        pre.sort(reverse=True)
        ids = [i for _, i in pre[:MAX_CANDIDATES_META]]
        meta = self._docs_meta(ids)
        since = time.time() - TIME_RANGES[time_range] * 86400 if time_range in TIME_RANGES else None
        half_life = 3.0 if intent.primary == "actualite" or vertical == "news" else 365.0
        fresh_w = w["freshness"] * (5 if intent.primary == "actualite" else 1)
        items: list[Scored] = []
        for i in ids:
            d = meta.get(i)
            if not d or not self._passes_filters(d, plan, lang, since):
                continue
            if restrict and not host_matches(d["domain"], restrict):
                continue
            if vertical == "news" and d.get("category") not in ("news", "article"):
                continue
            if vertical == "videos" and (not d.get("videos") or d["videos"] == "[]"):
                continue
            if vertical == "images" and (not d.get("images") or d["images"] == "[]"):
                continue
            c = cands[i]
            raw = bm25f(c, d, term_weights, dfs, st, w) if c.engine_score is None else c.engine_score
            f = {
                "bm25_raw": raw,
                "coverage": cov.get(i, 1.0),
                "title": (sum(1 for t in required if c.postings.get(t) and c.postings[t].tf_title) / len(required))
                if required and c.engine_score is None else 0.0,
                "authority": float(d.get("authority") or 0),
                "quality": float(d.get("quality") or 0),
                "freshness": freshness(d, half_life),
                "spam": float(d.get("spam_score") or 0),
                "url_depth": url_depth_score(d["url"]),
                "navigational": 0.0,
                "title_match": _title_match(d.get("title") or "", match_terms) if required else 0.0,
            }
            if intent.navigational_target:
                tgt = intent.navigational_target
                dom = d["domain"].replace("www.", "")
                if dom == tgt or dom.startswith(tgt.split(".")[0] + ".") or d["domain"] == tgt:
                    f["navigational"] = 0.5 + 0.5 * url_depth_score(d["url"])
            items.append(Scored(i, 0.0, f, d))
        if not items:
            return [], 0
        max_bm = max(s.features["bm25_raw"] for s in items) or 1.0
        for s in items:
            s.features["bm25"] = s.features["bm25_raw"] / max_bm
            s.score = self._combine(s.features, w, fresh_w)
        items.sort(key=lambda s: s.score, reverse=True)

        # Étape 2 : expression exacte et proximité sur les meilleurs candidats
        top = items[:STAGE2]
        multi = len(required) >= 2 or plan.phrases
        if multi or plan.phrases:
            # Un opérateur "phrase exacte" exige le texte complet ; sinon le début du document suffit.
            contents = self._contents([s.doc_id for s in top], None if (plan.phrases or plan.excluded_phrases) else STAGE2_CHARS)
            query_phrase = " ".join(fold(x) for x in words(plan.text)) if len(plan.surface) >= 2 else ""
            query_words = {x for x in query_phrase.split() if len(x) >= 5}
            # « plateforme » → « pl ateforme », « pla teforme »… : formes en deux parties à rechercher
            split_forms = [f"{x[:k]} {x[k:]}" for x in query_words for k in range(2, len(x) - 1)]
            keep: list[Scored] = []
            for s in top:
                body = contents.get(s.doc_id, "")
                ftitle = " ".join(fold(x) for x in words(s.doc.get("title") or ""))
                full_needed = bool(plan.phrases or plan.excluded_phrases)
                folded = folded_words(body if full_needed else body[:STAGE2_CHARS])
                fbody = " ".join(folded)
                if full_needed:
                    if any(ph not in fbody and ph not in ftitle for ph in plan.phrases):
                        continue
                    if any(ph in fbody or ph in ftitle for ph in plan.excluded_phrases):
                        continue
                terms = [stem(f) for f in folded[:6000] if len(f) <= 40 and f not in ALL_STOPWORDS][:5000]
                variants = [(ftitle, fbody, terms)]
                if split_forms and any(f in fbody or f in ftitle for f in split_forms):
                    # Un mot de la requête peut figurer en deux parties (« plate-forme » pour « plateforme ») :
                    # expression et proximité sont alors aussi évaluées sur le texte aux parties soudées.
                    jf = _merge_split(folded, query_words)
                    variants.append((" ".join(_merge_split(ftitle.split(), query_words)), " ".join(jf),
                                     [stem(f) for f in jf[:6000] if len(f) <= 40 and f not in ALL_STOPWORDS][:5000]))
                ph = prox = 0.0
                for vt, vb, vterms in variants:
                    if query_phrase:
                        if query_phrase in vt:
                            ph = max(ph, 1.0)
                        elif query_phrase in vb:
                            ph = max(ph, 0.6)
                    if len(required) >= 2:
                        prox = max(prox, _proximity(vterms, required))
                if plan.phrases:
                    ph = max(ph, 0.8)
                s.features["phrase"] = ph
                s.features["proximity"] = prox
                s.score = self._combine(s.features, w, fresh_w)
                keep.append(s)
            items = keep + ([] if plan.phrases else items[STAGE2:])
            items.sort(key=lambda s: s.score, reverse=True)
        if vertical == "news" and sort == "date":
            items.sort(key=lambda s: s.doc.get("published_at") or 0, reverse=True)
        else:
            items = diversify(items, w["diversity_decay"])
        for s in items:
            s.features = {k: round(v, 4) for k, v in s.features.items()}
        return items, len(items)

    @staticmethod
    def _combine(f: dict, w: dict, fresh_w: float) -> float:
        return (w["bm25"] * f.get("bm25", 0) + w["coverage"] * f.get("coverage", 0) + w["title"] * f.get("title", 0)
                + w["phrase"] * f.get("phrase", 0) + w["proximity"] * f.get("proximity", 0)
                + w["authority"] * f.get("authority", 0) + w["quality"] * f.get("quality", 0)
                + fresh_w * f.get("freshness", 0) + w["spam"] * f.get("spam", 0)
                + w["url_depth"] * f.get("url_depth", 0) + w["navigational"] * f.get("navigational", 0)
                + w.get("title_match", 0) * f.get("title_match", 0))

    # ------------------------------------------------------------------
    def _image_results(self, scored: list[Scored], qterms: set[str], start: int, per_page: int) -> tuple[list[dict], int]:
        ids = [s.doc_id for s in scored]
        if not ids:
            return [], 0
        rank = {s.doc_id: (s.score, s.doc) for s in scored}
        rows = self.db.query(f"SELECT doc_id, url, alt, width, height FROM images WHERE doc_id IN ({self.db.in_clause(ids)})", ids)
        out = []
        seen = set()
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            score, d = rank[r["doc_id"]]
            if is_press(d["domain"]):
                continue  # images de presse : non reprises (droit voisin et droit d'auteur des photographes)
            alt_terms = set(analyze(r["alt"] or ""))
            bonus = len(alt_terms & qterms) / max(len(qterms), 1)
            out.append((score * (1 + bonus) + bonus, {
                "image_url": r["url"], "alt": r["alt"] or "", "width": r["width"], "height": r["height"],
                "page_url": d["url"], "page_title": d.get("title") or d["url"], "domain": d["domain"],
            }))
        out.sort(key=lambda x: -x[0])
        return [o[1] for o in out[start:start + per_page * 3]], len(out)

    def _video_results(self, scored: list[Scored], start: int, per_page: int) -> tuple[list[dict], int]:
        out = []
        for s in scored:
            try:
                vids = json.loads(s.doc.get("videos") or "[]")
            except ValueError:
                vids = []
            for v in vids[:3]:
                out.append({"video_url": v.get("url"), "title": v.get("title") or s.doc.get("title"),
                            "duration": v.get("duration"), "page_url": s.doc["url"], "page_title": s.doc.get("title"),
                            "domain": s.doc["domain"], "published_at": s.doc.get("published_at")})
        return out[start:start + per_page], len(out)
