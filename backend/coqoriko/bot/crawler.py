"""COQORIKO Bot — robot d'exploration asynchrone.

Découverte d'URL → robots.txt → récupération → extraction → déduplication → indexation,
avec file d'attente persistante (table ``frontier``), politesse par hôte, reprise après
interruption et réexploration adaptative.
"""
from __future__ import annotations

import asyncio
import gzip
import logging
import time
from dataclasses import dataclass, field

from lxml import etree

from ..config import Settings
from ..db import Database
from ..index.service import Indexer
from ..settings_store import get_setting, set_setting
from .extract import extract
from ..shield.netguard import BlockedDestination
from .fetcher import Fetcher, FetchResult
from .robots import RobotsTxt
from .urls import domain_of, has_skipped_extension, normalize_url, registrable_domain, trap_reason

log = logging.getLogger("coqoriko.bot")

ROBOTS_TTL = 24 * 3600
SITEMAP_TYPES = ("application/xml", "text/xml", "application/x-gzip", "application/gzip", "application/octet-stream",
                 "text/plain")
FAVICON_TYPES = ("image/x-icon", "image/vnd.microsoft.icon", "image/png", "image/gif", "image/jpeg", "image/webp")
MAX_SITEMAP_URLS = 50_000


# États d'une URL qui ne produisent pas de page indexée : ils ne comptent pas dans le plafond par domaine.
NO_PAGE_STATUSES = ("robots", "blocked", "gone", "error", "redirect", "skipped", "duplicate", "canonicalized",
                    "excluded")


@dataclass
class CrawlStats:
    fetched: int = 0
    indexed: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicates: int = 0
    removed: int = 0
    errors: int = 0
    robots_blocked: int = 0
    discovered: int = 0
    bytes: int = 0
    outcomes: dict = field(default_factory=dict)


class Crawler:
    def __init__(self, db: Database, settings: Settings, indexer: Indexer):
        self.db = db
        self.s = settings
        self.indexer = indexer
        self.agent_token = settings.bot_name.lower()
        self.fetcher = Fetcher(settings, robots_check=self.allowed_by_robots)
        self.robots: dict[str, tuple[RobotsTxt, float]] = {}
        self.domain_next: dict[str, float] = {}
        self.domain_delay: dict[str, float] = {}
        self.domain_pages: dict[str, int] = {}  # pages utiles (ou à venir) par domaine : plafond
        self.domain_queued: dict[str, int] = {}  # toutes les URL de pages en file : borne de la file
        self.excluded: set[str] = set()
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self.stats = CrawlStats()
        self._inflight: set[str] = set()
        self._busy_domains: set[str] = set()  # une seule requête en cours par hôte
        self.discover_sitemaps = True  # désactivé pour un import de pages isolées (pas d'exploration des sites entiers)

    # -- frontière ------------------------------------------------------------
    def recover(self) -> int:
        """Reprise après interruption : les URL « en cours » redeviennent « en attente »."""
        return self.db.execute("UPDATE frontier SET status = 'pending' WHERE status = 'inflight'")

    def _load_domain_state(self) -> None:
        self.excluded = {r["domain"] for r in self.db.query("SELECT domain FROM domains WHERE excluded = 1")}
        not_counted = ",".join(f"'{x}'" for x in (*NO_PAGE_STATUSES, "waiting"))
        self.domain_pages = {r["domain"]: r["n"] for r in self.db.query(
            f"SELECT domain, COUNT(*) AS n FROM frontier WHERE kind = 'page' AND status NOT IN ({not_counted}) "
            "AND NOT (status = 'done' AND last_error = 'noindex') GROUP BY domain")}
        self.domain_queued = {r["domain"]: r["n"] for r in
                              self.db.query("SELECT domain, COUNT(*) AS n FROM frontier WHERE kind = 'page' GROUP BY domain")}
        # Plafond relevé depuis le dernier passage : les URL en réserve comblent la place libérée
        for d in [r["domain"] for r in self.db.query("SELECT DISTINCT domain FROM frontier WHERE status = 'waiting'")]:
            while self.domain_pages.get(d, 0) < self.s.crawl_max_pages_per_domain and self._promote_waiting(d):
                pass

    def add_urls(self, items: list[tuple[str, float, int, str, str]]) -> int:
        """items : (url, priorité, profondeur, source, type). Renvoie le nombre d'URL nouvelles."""
        rows = []
        now = time.time()
        normalized = [(normalize_url(url), prio, depth, source, kind) for url, prio, depth, source, kind in items]
        cand = list({u for u, *_ in normalized if u})
        known: set[str] = set()
        for i in range(0, len(cand), 500):
            chunk = cand[i:i + 500]
            known |= {r["url"] for r in self.db.query(f"SELECT url FROM frontier WHERE url IN ({self.db.in_clause(chunk)})", chunk)}
        for u, prio, depth, source, kind in normalized:
            if not u or u in known:
                continue  # déjà en file : ni réinsérée ni recomptée (les menus d'un site renvoient sans cesse aux mêmes pages)
            known.add(u)
            d = domain_of(u)
            if d in self.excluded:
                continue
            if self.s.crawl_only_domains and d not in self.s.crawl_only_domains:
                continue
            if kind == "page" and (has_skipped_extension(u) or trap_reason(u)):
                continue
            try:
                self.fetcher.policy.check_url(u)  # destinations interdites (SSRF) jamais mises en file
            except BlockedDestination:
                continue
            if depth > self.s.crawl_max_depth:
                continue
            status = "pending"
            if kind == "page":
                cap = self.s.crawl_max_pages_per_domain
                if self.domain_queued.get(d, 0) >= 4 * cap:
                    continue  # réserve pleine : la file reste bornée
                if self.domain_pages.get(d, 0) >= cap:
                    status = "waiting"  # en réserve : explorée si une place se libère (robots.txt, doublon, erreur…)
                else:
                    self.domain_pages[d] = self.domain_pages.get(d, 0) + 1  # compté immédiatement : plafond tenu par lot
                self.domain_queued[d] = self.domain_queued.get(d, 0) + 1
            rows.append((u, d, kind, max(0.0, min(1.0, prio)), depth, now, source, status))
        if not rows:
            return 0
        before = self.db.scalar("SELECT COUNT(*) AS n FROM frontier", default=0)
        self.db.executemany(
            "INSERT INTO frontier(url, domain, kind, status, priority, depth, next_fetch_at, discovered_at, source) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?) ON CONFLICT(url) DO NOTHING",
            [(u, d, k, st, p, dp, t, s) for (u, d, k, p, dp, t, s, st) in rows],
        )
        added = int(self.db.scalar("SELECT COUNT(*) AS n FROM frontier", default=0)) - int(before)
        for d in {r[1] for r in rows}:
            self.db.execute("INSERT INTO domains(domain, created_at) VALUES (?, ?) ON CONFLICT(domain) DO NOTHING", (d, now))
        self.stats.discovered += max(added, 0)
        return max(added, 0)

    def add_seeds(self, urls: list[str], priority: float = 1.0) -> int:
        self._load_domain_state()
        n = self.add_urls([(u, priority, 0, "seed", "page") for u in urls])
        # une graine explicitement ajoutée est (ré)explorée immédiatement
        for u in urls:
            nu = normalize_url(u)
            if nu:
                self.db.execute("UPDATE frontier SET next_fetch_at = 0, status = CASE WHEN status = 'inflight' "
                                "THEN status ELSE 'pending' END, priority = ? WHERE url = ?", (priority, nu))
        return n

    def _claim(self, n: int) -> list[dict]:
        now = time.time()
        rows = self.db.query(
            "SELECT url, domain, kind, depth, priority, attempts, fetch_count, change_count FROM frontier "
            "WHERE status IN ('pending', 'done') AND next_fetch_at <= ? ORDER BY priority DESC, next_fetch_at ASC LIMIT ?",
            (now, n * 20),
        )
        picked, used = [], set()
        for r in rows:
            d = r["domain"]
            if d in used or d in self._busy_domains or self.domain_next.get(d, 0) > now or r["url"] in self._inflight:
                continue
            if d in self.excluded:
                self.db.execute("UPDATE frontier SET status = 'excluded' WHERE url = ?", (r["url"],))
                continue
            used.add(d)
            picked.append(r)
            if len(picked) >= n:
                break
        for r in picked:
            self.db.execute("UPDATE frontier SET status = 'inflight' WHERE url = ?", (r["url"],))
            self._inflight.add(r["url"])
            self._busy_domains.add(r["domain"])
            # réservation du créneau de politesse
            self.domain_next[r["domain"]] = now + self.domain_delay.get(r["domain"], self.s.crawl_min_delay)
        return picked

    def _next_due(self) -> float | None:
        return self.db.scalar("SELECT MIN(next_fetch_at) AS m FROM frontier WHERE status = 'pending'")

    def _finish(self, url: str, status: str, http_status: int | None, error: str | None = None,
                next_fetch_at: float | None = None, changed: bool = False, attempts: int | None = None) -> None:
        now = time.time()
        if status in NO_PAGE_STATUSES:
            # Une URL qui ne donne pas de page (robots.txt, redirection, doublon, erreur…) rend sa place
            # dans le plafond du domaine : « 300 pages par site » doit donner environ 300 pages.
            prev = self.db.query_one("SELECT domain, kind, status FROM frontier WHERE url = ?", (url,))
            if prev and prev["kind"] == "page" and prev["status"] not in (*NO_PAGE_STATUSES, "waiting"):
                self.domain_pages[prev["domain"]] = max(0, self.domain_pages.get(prev["domain"], 0) - 1)
                self._promote_waiting(prev["domain"])
        self.db.execute(
            "UPDATE frontier SET status = ?, last_status = ?, last_error = ?, last_fetched_at = ?, next_fetch_at = ?, "
            "fetch_count = fetch_count + 1, change_count = change_count + ?, attempts = COALESCE(?, attempts) WHERE url = ?",
            (status, http_status, (error or "")[:500] or None, now, next_fetch_at if next_fetch_at is not None else now + 86400 * 365,
             1 if changed else 0, attempts, url),
        )
        self._inflight.discard(url)

    def _promote_waiting(self, domain: str) -> bool:
        """Fait passer la meilleure URL en réserve d'un domaine dans la file d'exploration."""
        row = self.db.query_one("SELECT url FROM frontier WHERE domain = ? AND status = 'waiting' "
                                "ORDER BY priority DESC, discovered_at ASC LIMIT 1", (domain,))
        if not row:
            return False
        self.db.execute("UPDATE frontier SET status = 'pending', next_fetch_at = 0 WHERE url = ?", (row["url"],))
        self.domain_pages[domain] = self.domain_pages.get(domain, 0) + 1
        return True

    def _log(self, url: str, status: int | None, outcome: str, nbytes: int = 0, ms: int = 0, error: str | None = None):
        self.db.execute("INSERT INTO crawl_log(ts, url, status, outcome, bytes, ms, error) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (time.time(), url, status, outcome, nbytes, ms, (error or "")[:300] or None))
        self.stats.outcomes[outcome] = self.stats.outcomes.get(outcome, 0) + 1

    def _recrawl_interval(self, row: dict, changed: bool, category: str | None = None) -> float:
        base = self.s.crawl_recrawl_days * 86400
        if category == "news":
            return 86400 / 2
        fc, cc = row.get("fetch_count") or 0, row.get("change_count") or 0
        if changed and fc > 0:
            return max(86400, base / 2)
        stable = max(0, fc - cc)
        return min(60 * 86400, base * (1.5 ** min(stable, 4)))

    # -- robots.txt -----------------------------------------------------------
    async def get_robots(self, url: str) -> RobotsTxt:
        d = domain_of(url)
        cached = self.robots.get(d)
        if cached and time.time() - cached[1] < ROBOTS_TTL:
            return cached[0]
        lock = self._robots_locks.setdefault(d, asyncio.Lock())
        async with lock:
            cached = self.robots.get(d)
            if cached and time.time() - cached[1] < ROBOTS_TTL:
                return cached[0]
            row = self.db.query_one("SELECT robots_txt, robots_status, robots_fetched_at FROM domains WHERE domain = ?", (d,))
            if row and row["robots_fetched_at"] and time.time() - row["robots_fetched_at"] < ROBOTS_TTL:
                rb = RobotsTxt(row["robots_txt"] or "", row["robots_status"] or 404)
                self.robots[d] = (rb, row["robots_fetched_at"])
                self._apply_delay(d, rb)
                return rb
            scheme = url.split("://", 1)[0]
            robots_url = f"{scheme}://{d}/robots.txt"
            res = await self.fetcher.fetch(robots_url, accept_types=None, max_bytes=500 * 1024)
            if res.error and res.status == 0:
                status = 503 if not res.error.startswith("bloqué") else 403
                text = ""
            else:
                status, text = res.status, res.text() if res.status == 200 else ""
            rb = RobotsTxt(text, status)
            now = time.time()
            # en cas d'erreur serveur, on réessaie plus tôt (1 h)
            fetched_at = now if status < 500 else now - ROBOTS_TTL + 3600
            self.db.execute(
                "INSERT INTO domains(domain, robots_txt, robots_status, robots_fetched_at, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(domain) DO UPDATE SET robots_txt = excluded.robots_txt, robots_status = excluded.robots_status, "
                "robots_fetched_at = excluded.robots_fetched_at",
                (d, text[:500_000], status, fetched_at, now),
            )
            self.robots[d] = (rb, fetched_at)
            self._apply_delay(d, rb)
            self._log(robots_url, status, "robots", len(res.body), res.elapsed_ms, res.error)
            # découverte des sitemaps
            sitemaps = [normalize_url(sm, robots_url) for sm in rb.sitemaps] or [f"{scheme}://{d}/sitemap.xml"]
            if self.discover_sitemaps and not (row and row["robots_fetched_at"]):
                self.add_urls([(sm, 0.95, 0, "robots.txt", "sitemap") for sm in sitemaps[:20] if sm])
            return rb

    def _apply_delay(self, d: str, rb: RobotsTxt) -> None:
        cd = rb.crawl_delay(self.agent_token)
        delay = self.s.crawl_min_delay
        if cd is not None:
            delay = max(delay, min(cd, self.s.crawl_max_delay))
        self.domain_delay[d] = delay

    async def allowed_by_robots(self, url: str) -> bool:
        rb = await self.get_robots(url)
        return rb.can_fetch(self.agent_token, url)

    # -- traitement -------------------------------------------------------------
    async def process(self, row: dict) -> None:
        url = row["url"]
        try:
            if row["kind"] == "sitemap":
                await self._process_sitemap(row)
            else:
                await self._process_page(row)
        except Exception as e:  # ne jamais interrompre le robot sur une page défectueuse
            log.exception("erreur de traitement %s", url)
            self.stats.errors += 1
            self._log(url, None, "exception", error=repr(e))
            self._finish(url, "error", None, repr(e), next_fetch_at=time.time() + 86400)
        finally:
            self._inflight.discard(url)
            d = row["domain"]
            self._busy_domains.discard(d)
            self.domain_next[d] = time.time() + self.domain_delay.get(d, self.s.crawl_min_delay)

    async def _process_sitemap(self, row: dict) -> None:
        url = row["url"]
        if self.domain_pages.get(row["domain"], 0) >= self.s.crawl_max_pages_per_domain:
            # plafond atteint : le sitemap ne pourrait ajouter aucune URL, inutile de le télécharger
            self._finish(url, "skipped", None, "plafond de pages du domaine atteint", next_fetch_at=time.time() + 7 * 86400)
            return
        if not await self.allowed_by_robots(url):
            self._finish(url, "robots", None, next_fetch_at=time.time() + 7 * 86400)
            return
        res = await self.fetcher.fetch(url, accept_types=None, max_bytes=50 * 1024 * 1024)
        self.stats.bytes += len(res.body)
        if res.status != 200:
            self._log(url, res.status, "sitemap-erreur", len(res.body), res.elapsed_ms, res.error)
            self._finish(url, "error" if res.status != 404 else "gone", res.status, res.error,
                         next_fetch_at=time.time() + 7 * 86400)
            return
        body = res.body
        if body[:2] == b"\x1f\x8b":
            try:
                body = gzip.decompress(body)[:100 * 1024 * 1024]
            except OSError:
                body = b""
        locs, children = parse_sitemap(body)
        host = domain_of(url)
        reg = registrable_domain(host)
        items = []
        for loc, prio in locs[:MAX_SITEMAP_URLS]:
            u = normalize_url(loc)
            if u and domain_of(u) == host:  # protocole sitemap : même hôte uniquement
                items.append((u, prio, 1, "sitemap", "page"))
        for child in children[:1000]:
            u = normalize_url(child)
            if u and registrable_domain(domain_of(u)) == reg:
                items.append((u, 0.9, 0, "sitemap", "sitemap"))
        n = self.add_urls(items)
        self._log(url, 200, "sitemap", len(res.body), res.elapsed_ms, f"{len(locs)} URL, {len(children)} sitemaps, {n} nouvelles")
        self._finish(url, "done", 200, next_fetch_at=time.time() + 86400)

    async def _process_page(self, row: dict) -> None:
        url = row["url"]
        self.stats.fetched += 1
        try:
            self.fetcher.policy.check_url(url)
        except BlockedDestination as e:
            self._log(url, 0, "bloque", error=str(e))
            self._finish(url, "blocked", 0, str(e), next_fetch_at=time.time() + 30 * 86400)
            return
        if self.db.query_one("SELECT url FROM url_blocklist WHERE url = ?", (url,)):
            self.indexer.remove_url(url)
            self._finish(url, "blocked", None, "déréférencée")
            return
        if not await self.allowed_by_robots(url):
            self.stats.robots_blocked += 1
            if self.indexer.remove_url(url):
                self.stats.removed += 1
            self._log(url, None, "robots-interdit")
            self._finish(url, "robots", None, "interdit par robots.txt", next_fetch_at=time.time() + 7 * 86400)
            return
        doc = self.db.query_one("SELECT etag, last_modified FROM documents WHERE url = ?", (url,))
        res: FetchResult = await self.fetcher.fetch(url, conditional=doc)
        self.stats.bytes += len(res.body)
        now = time.time()
        final = normalize_url(res.final_url) or res.final_url

        if res.status == 0:
            attempts = (row.get("attempts") or 0) + 1
            self.stats.errors += 1
            self._log(url, 0, "bloque" if (res.error or "").startswith("bloqué") else "erreur-reseau", 0, res.elapsed_ms, res.error)
            if (res.error or "").startswith("bloqué"):
                self._finish(url, "blocked", 0, res.error, next_fetch_at=now + 30 * 86400, attempts=attempts)
            elif attempts < 3:
                self._finish(url, "pending", 0, res.error, next_fetch_at=now + 60 * (2 ** attempts), attempts=attempts)
            else:
                self._finish(url, "error", 0, res.error, next_fetch_at=now + 7 * 86400, attempts=0)
            return
        if res.status == 304:
            self.stats.unchanged += 1
            self.db.execute("UPDATE documents SET crawled_at = ? WHERE url = ?", (now, url))
            self._log(url, 304, "inchange", 0, res.elapsed_ms)
            self._finish(url, "done", 304, next_fetch_at=now + self._recrawl_interval(row, False))
            return
        if res.status in (404, 410):
            removed = self.indexer.remove_url(url)
            if removed:
                self.stats.removed += 1
            self._log(url, res.status, "supprime" if removed else "introuvable", 0, res.elapsed_ms)
            self._finish(url, "gone", res.status, next_fetch_at=now + 30 * 86400, changed=removed)
            return
        if res.status in (429, 503):
            d = row["domain"]
            self.domain_delay[d] = min(self.s.crawl_max_delay, self.domain_delay.get(d, self.s.crawl_min_delay) * 4)
            self._log(url, res.status, "ralentissement", 0, res.elapsed_ms)
            retry = res.headers.get("retry-after", "")
            delay = float(retry) if retry.isdigit() else 600
            self._finish(url, "pending", res.status, next_fetch_at=now + min(delay, 86400))
            return
        if res.status != 200:
            self.stats.errors += 1
            self._log(url, res.status, "erreur-http", 0, res.elapsed_ms, res.error)
            if res.status >= 400 and res.status < 500:
                self.indexer.remove_url(url)
            self._finish(url, "error", res.status, res.error, next_fetch_at=now + 7 * 86400)
            return
        if not res.body:
            self._log(url, 200, "type-ignore", 0, res.elapsed_ms, res.content_type or "vide")
            self._finish(url, "skipped", 200, res.content_type, next_fetch_at=now + 30 * 86400)
            return

        # Redirection : l'URL finale devient le document de référence
        if final != url:
            if res.permanent_redirect and self.indexer.remove_url(url):
                self.stats.removed += 1
            prev = self.db.query_one("SELECT status FROM frontier WHERE url = ?", (final,))
            self.db.execute(
                "INSERT INTO frontier(url, domain, kind, status, priority, depth, next_fetch_at, discovered_at, source) "
                "VALUES (?, ?, 'page', 'inflight', ?, ?, 0, ?, 'redirect') ON CONFLICT(url) DO NOTHING",
                (final, domain_of(final), row["priority"], row["depth"], now),
            )
            if prev is None or prev["status"] in (*NO_PAGE_STATUSES, "waiting"):
                # la page finale occupe une place du plafond (celle de l'URL redirigée est rendue plus bas)
                d_final = domain_of(final)
                self.domain_pages[d_final] = self.domain_pages.get(d_final, 0) + 1
                if prev is not None:
                    self.db.execute("UPDATE frontier SET status = 'inflight' WHERE url = ?", (final,))
        html = res.text()
        ex = await asyncio.to_thread(extract, html, final, res.headers.get("x-robots-tag", ""), self.agent_token,
                                     res.headers.get("content-language"))
        self.stats.bytes += 0
        # Liens découverts
        if not ex.nofollow:
            src_dom = domain_of(final)
            items = []
            for l in ex.links:
                if l.nofollow:
                    continue
                internal = domain_of(l.url) == src_dom
                # Les liens du contenu passent avant ceux des menus : avec un plafond de pages par site, explorer
                # d'abord les menus remplissait le quota de pages d'aide et de navigation.
                if internal:
                    prio = max(0.05, row["priority"] - (0.3 if l.nav else 0.05))
                else:
                    prio = 0.2 if l.nav else 0.4
                items.append((l.url, prio, row["depth"] + 1, final, "page"))
            self.add_urls(items)
        # Favicon (une fois par domaine)
        await self._maybe_favicon(final, ex.favicon)

        outcome_status, changed = "done", False
        if ex.noindex:
            if self.indexer.remove_url(final):
                self.stats.removed += 1
            self._log(url, 200, "noindex", len(res.body), res.elapsed_ms)
        elif ex.canonical and ex.canonical != final and registrable_domain(domain_of(ex.canonical)) == registrable_domain(domain_of(final)):
            if self.indexer.remove_url(final):
                self.stats.removed += 1
            self.add_urls([(ex.canonical, min(1.0, row["priority"] + 0.1), row["depth"], final, "page")])
            self._log(url, 200, "canonique", len(res.body), res.elapsed_ms, f"-> {ex.canonical}")
            outcome_status = "canonicalized"
        else:
            out = await asyncio.to_thread(
                self.indexer.index, ex, http_status=200, etag=res.headers.get("etag"),
                last_modified=res.headers.get("last-modified"), content_type=res.content_type or "text/html",
            )
            changed = out.status in ("indexed", "updated")
            if out.status == "indexed":
                self.stats.indexed += 1
            elif out.status == "updated":
                self.stats.updated += 1
            elif out.status == "unchanged":
                self.stats.unchanged += 1
            elif out.status in ("duplicate", "near-duplicate"):
                self.stats.duplicates += 1
                outcome_status = "duplicate"
            self._log(url, 200, out.status, len(res.body), res.elapsed_ms, out.duplicate_of or out.detail or None)
        interval = self._recrawl_interval(row, changed, ex.category)
        # « noindex » : la page reste revisitée (statut « done ») mais rend sa place dans le plafond du domaine
        note = "noindex" if ex.noindex else None
        was_noindex = bool(self.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE url = ? AND last_error = 'noindex'",
                                          (final,), 0))
        if final != url:
            self._finish(final, outcome_status, 200, note, next_fetch_at=now + interval, changed=changed)
            self._finish(url, "redirect", 301 if res.permanent_redirect else 302, f"-> {final}",
                         next_fetch_at=now + interval * 2)
        else:
            self._finish(url, outcome_status, 200, note, next_fetch_at=now + interval, changed=changed)
        if ex.noindex and not was_noindex and outcome_status == "done":
            d_final = domain_of(final)
            self.domain_pages[d_final] = max(0, self.domain_pages.get(d_final, 0) - 1)
            self._promote_waiting(d_final)

    async def _maybe_favicon(self, page_url: str, declared: str | None) -> None:
        d = domain_of(page_url)
        row = self.db.query_one("SELECT favicon_fetched_at FROM domains WHERE domain = ?", (d,))
        if row and row["favicon_fetched_at"]:
            return
        self.db.execute("UPDATE domains SET favicon_fetched_at = ? WHERE domain = ?", (time.time(), d))
        scheme = page_url.split("://", 1)[0]
        for cand in [declared, f"{scheme}://{d}/favicon.ico"]:
            if not cand or not await self.allowed_by_robots(cand):
                continue
            res = await self.fetcher.fetch(cand, accept_types=FAVICON_TYPES, max_bytes=32 * 1024)
            if res.status == 200 and res.body and not res.truncated and res.content_type in FAVICON_TYPES:
                self.db.execute("UPDATE domains SET favicon = ?, favicon_type = ? WHERE domain = ?",
                                (res.body, res.content_type, d))
                return

    # -- boucle principale --------------------------------------------------------
    def apply_runtime_config(self) -> None:
        """Paramètres modifiables à chaud depuis COQORIKO Console."""
        cfg = get_setting(self.db, "crawler.config", {}) or {}
        if cfg.get("min_delay"):
            self.s.crawl_min_delay = max(0.2, float(cfg["min_delay"]))
        if cfg.get("concurrency"):
            self.s.crawl_concurrency = max(1, int(cfg["concurrency"]))

    def state(self) -> str:
        return get_setting(self.db, "crawler.state", "running")

    async def run(self, max_pages: int | None = None, until_idle: bool = True, duration: float | None = None,
                  poll: float = 0.2) -> CrawlStats:
        self.recover()
        self._load_domain_state()
        self.apply_runtime_config()
        t0 = time.time()
        last_refresh = t0
        tasks: set[asyncio.Task] = set()
        try:
            while True:
                st = self.state()
                if st == "stopped":
                    break
                if duration and time.time() - t0 > duration:
                    break
                if max_pages is not None and self.stats.fetched >= max_pages:
                    break
                if st == "paused":
                    await asyncio.sleep(1.0)
                    continue
                free = self.s.crawl_concurrency - len(tasks)
                if max_pages is not None:
                    free = min(free, max_pages - self.stats.fetched - len(tasks))
                picked = self._claim(free) if free > 0 else []
                for r in picked:
                    t = asyncio.create_task(self.process(r))
                    tasks.add(t)
                    t.add_done_callback(tasks.discard)
                if not picked:
                    if not tasks and until_idle:
                        due = self._next_due()
                        if due is None or due > time.time() + 5:
                            break
                    waits = [t for d, t in self.domain_next.items() if t > time.time() and d not in self._busy_domains]
                    nap = max(0.01, min(poll, (min(waits) - time.time()) if waits else poll))
                    if tasks:  # réveil dès qu'une requête se termine (un hôte se libère)
                        await asyncio.wait(set(tasks), timeout=nap, return_when=asyncio.FIRST_COMPLETED)
                    else:
                        await asyncio.sleep(nap)
                else:
                    await asyncio.sleep(0)
                if time.time() - last_refresh > 30:
                    last_refresh = time.time()
                    self._load_domain_state()
                    self.apply_runtime_config()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await self.fetcher.close()
            self.recover()
        return self.stats


def parse_sitemap(body: bytes) -> tuple[list[tuple[str, float]], list[str]]:
    """Analyse sûre d'un sitemap XML (sans entités externes ni accès réseau)."""
    if not body:
        return [], []
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)
    try:
        root = etree.fromstring(body, parser)
    except (etree.XMLSyntaxError, ValueError):
        root = None
    if root is None:
        # sitemap texte : une URL par ligne
        try:
            lines = body.decode("utf-8", errors="ignore").splitlines()
        except Exception:
            return [], []
        return [(ln.strip(), 0.5) for ln in lines if ln.strip().startswith("http")], []
    locs: list[tuple[str, float]] = []
    children: list[str] = []
    tag = etree.QName(root).localname.lower() if isinstance(root.tag, str) else ""
    for el in root:
        if not isinstance(el.tag, str):
            continue
        loc, prio = None, 0.5
        for c in el:
            if not isinstance(c.tag, str):
                continue
            name = etree.QName(c).localname.lower()
            if name == "loc" and c.text:
                loc = c.text.strip()
            elif name == "priority" and c.text:
                try:
                    prio = float(c.text.strip())
                except ValueError:
                    pass
        if not loc:
            continue
        if tag == "sitemapindex":
            children.append(loc)
        else:
            locs.append((loc, 0.3 + 0.6 * max(0.0, min(1.0, prio))))
    return locs, children


def set_crawler_state(db: Database, state: str) -> None:
    if state not in ("running", "paused", "stopped"):
        raise ValueError("état inconnu")
    set_setting(db, "crawler.state", state)
