"""Import de pages déjà collectées (Common Crawl, FineWeb-2) dans l'index COQORIKO, par le traitement normal
du robot : robots.txt *actuel* du site vérifié en direct, noindex, plafond par site, doublons, liens."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from ..bot.fetcher import Fetcher, FetchResult
from ..bot.urls import domain_of, normalize_url
from .commoncrawl import CommonCrawl, Record

log = logging.getLogger("coqoriko.import")

Provider = Callable[[str], Awaitable[FetchResult]]


class PreparedFetcher(Fetcher):
    """Sert les pages fournies par `provide` ; tout le reste (robots.txt, favicon) est demandé en direct au site,
    avec les règles habituelles du robot."""

    def __init__(self, settings, robots_check, urls: set[str], provide: Provider):
        super().__init__(settings, robots_check=robots_check)
        self.urls = urls
        self.provide = provide

    async def fetch(self, url: str, **kw) -> FetchResult:
        key = normalize_url(url) or url
        if key not in self.urls:
            return await super().fetch(url, **kw)
        res = await self.provide(key)
        if len(res.body) > self.s.crawl_max_bytes:
            res.body, res.truncated = res.body[: self.s.crawl_max_bytes], True
        return res


async def run_import(core, urls: list[str], provide: Provider, label: str, *, concurrency: int = 6,
                     sitemaps: bool = True, say: Callable[[str], None] = print) -> dict:
    s = core.settings
    urls = list(dict.fromkeys(u for u in urls if u))
    if not urls:
        return {"source": label, "proposees": 0, "indexees": 0}
    known: dict[str, str] = {}
    for i in range(0, len(urls), 500):
        chunk = urls[i:i + 500]
        known.update({r["url"]: r["status"] for r in core.db.query(
            "SELECT url, status FROM frontier WHERE url IN (%s)" % ",".join("?" * len(chunk)), tuple(chunk))})
    todo = [u for u in urls if known.get(u) != "done"]
    # le plafond par site doit laisser la place aux pages importées
    per_domain: dict[str, int] = {}
    for u in todo:
        per_domain[domain_of(u)] = per_domain.get(domain_of(u), 0) + 1
    if per_domain:
        top = max(per_domain, key=per_domain.get)
        have = core.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE domain = ?", (top,), default=0)
        s.crawl_max_pages_per_domain = max(s.crawl_max_pages_per_domain, have + per_domain[top] + 50)
    crawler = core.make_crawler()
    crawler.discover_sitemaps = sitemaps
    crawler._load_domain_state()
    crawler.fetcher = PreparedFetcher(s, crawler.allowed_by_robots, set(todo), provide)
    crawler.add_urls([(u, 0.8, 1, label, "page") for u in todo])
    rows: list[dict] = []
    for i in range(0, len(todo), 500):
        chunk = todo[i:i + 500]
        rows += core.db.query("SELECT * FROM frontier WHERE url IN (%s) AND status IN ('pending', 'waiting')"
                              % ",".join("?" * len(chunk)), tuple(chunk))
    say(f"{label} : {len(urls)} pages proposées, {len(rows)} à traiter…")
    sem = asyncio.Semaphore(concurrency)
    done = 0

    async def one(row: dict) -> None:
        nonlocal done
        async with sem:
            await crawler.process(dict(row))
        done += 1
        if done % 200 == 0:
            say(f"{label} : {done}/{len(rows)} ({crawler.stats.indexed} indexées)")

    try:
        await asyncio.gather(*(one(r) for r in rows))
    finally:
        await crawler.fetcher.close()
    st = crawler.stats
    out = {"source": label, "proposees": len(urls), "indexees": st.indexed, "refus_robots": st.robots_blocked,
           "erreurs": st.errors}
    say(f"{label} : {st.indexed} pages indexées ({st.robots_blocked} refusées par robots.txt, {st.errors} erreurs).")
    return out


async def import_site(core, host: str, pages: int, crawl: str | None = None, lang: str | None = "fra",
                      subdomains: bool = False, concurrency: int = 6,
                      say: Callable[[str], None] = print) -> dict:
    """Pages d'un site déjà archivées par Common Crawl."""
    s = core.settings
    cc = CommonCrawl(f"{s.bot_name}/{s.bot_version} (import de pages publiques ; +{s.bot_info_url or s.public_base_url})")
    crawl = crawl or (await asyncio.to_thread(cc.latest_crawls, 1))[0]
    say(f"{host} : recherche dans l'archive {crawl}…")
    recs = await asyncio.to_thread(cc.records, host, pages, crawl, lang, subdomains, normalize_url)
    archive: dict[str, Record] = {u: r for r in recs if (u := normalize_url(r.url))}
    if not archive:
        say(f"{host} : aucune page archivée (vérifiez l'adresse exacte du site, par exemple avec ou sans « www »).")
        return {"source": host, "proposees": 0, "indexees": 0}
    sem = asyncio.Semaphore(concurrency)

    async def provide(url: str) -> FetchResult:
        t0 = time.monotonic()
        async with sem:
            try:
                page = await asyncio.to_thread(cc.page, archive[url])
            except Exception as e:  # archive momentanément indisponible
                return FetchResult(url, url, 0, error=f"archive Common Crawl : {e}")
        return FetchResult(url, url, page.status, page.headers, page.body, int((time.monotonic() - t0) * 1000),
                           truncated=page.truncated)

    return await run_import(core, list(archive), provide, host, concurrency=concurrency, say=say)


async def import_fineweb(core, pages: int, min_year: int = 2022, seed: int | None = None, concurrency: int = 12,
                         say: Callable[[str], None] = print) -> dict:
    """Pages françaises tirées au hasard dans FineWeb-2 (voir sources/fineweb.py)."""
    from .fineweb import FineWeb, to_html

    s = core.settings
    fw = FineWeb(f"{s.bot_name}/{s.bot_version} (import de pages publiques ; +{s.bot_info_url or s.public_base_url})")
    say(f"FineWeb-2 : tirage de {pages} pages françaises (collectées depuis {min_year})…")
    rows = await asyncio.to_thread(fw.sample, pages, min_year, 400, 0.9, seed, None, normalize_url, say)
    docs = {u: r for r in rows if (u := normalize_url(r["url"]))}

    async def provide(url: str) -> FetchResult:
        return FetchResult(url, url, 200, {"content-type": "text/html; charset=utf-8"}, to_html(docs[url]))

    # pages isolées de sites très divers : pas d'exploration de leurs plans de site
    return await run_import(core, list(docs), provide, "fineweb-2", concurrency=concurrency, sitemaps=False, say=say)
