"""Import de pages archivées par Common Crawl dans l'index COQORIKO, par le traitement normal du robot."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable

from ..bot.fetcher import Fetcher, FetchResult
from ..bot.urls import domain_of, normalize_url
from .commoncrawl import CommonCrawl, Record

log = logging.getLogger("coqoriko.import")


class ArchiveFetcher(Fetcher):
    """Sert les pages depuis l'archive de Common Crawl ; tout le reste (robots.txt, favicon) est demandé
    en direct au site, avec les règles habituelles du robot."""

    def __init__(self, settings, robots_check, cc: CommonCrawl, archive: dict[str, Record], concurrency: int = 6):
        super().__init__(settings, robots_check=robots_check)
        self.cc = cc
        self.archive = archive
        self.sem = asyncio.Semaphore(concurrency)

    async def fetch(self, url: str, **kw) -> FetchResult:
        rec = self.archive.get(normalize_url(url) or url)
        if rec is None:
            return await super().fetch(url, **kw)
        t0 = time.monotonic()
        async with self.sem:
            try:
                page = await asyncio.to_thread(self.cc.page, rec)
            except Exception as e:  # archive momentanément indisponible
                return FetchResult(url, url, 0, error=f"archive Common Crawl : {e}")
        body = page.body[: self.s.crawl_max_bytes]
        return FetchResult(url, url, page.status, page.headers, body, int((time.monotonic() - t0) * 1000),
                           truncated=page.truncated or len(page.body) > len(body))


async def import_site(core, host: str, pages: int, crawl: str | None = None, lang: str | None = "fra",
                      subdomains: bool = False, concurrency: int = 6,
                      say: Callable[[str], None] = print) -> dict:
    s = core.settings
    cc = CommonCrawl(f"{s.bot_name}/{s.bot_version} (import de pages publiques ; +{s.bot_info_url or s.public_base_url})")
    crawl = crawl or (await asyncio.to_thread(cc.latest_crawls, 1))[0]
    say(f"{host} : recherche dans l'archive {crawl}…")
    recs = await asyncio.to_thread(cc.records, host, pages, crawl, lang, subdomains, normalize_url)
    archive = {u: r for r in recs if (u := normalize_url(r.url))}
    if not archive:
        say(f"{host} : aucune page archivée (vérifiez l'adresse exacte du site, par exemple avec ou sans « www »).")
        return {"site": host, "archive": 0, "indexees": 0}
    known = {r["url"]: r["status"] for r in core.db.query(
        "SELECT url, status FROM frontier WHERE url IN (%s)" % ",".join("?" * len(archive)), tuple(archive))}
    todo = [u for u in archive if known.get(u) not in ("done",)]
    # le plafond par site doit laisser la place aux pages importées
    have = core.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE domain = ?", (domain_of(f"https://{host}/"),), default=0)
    s.crawl_max_pages_per_domain = max(s.crawl_max_pages_per_domain, have + len(todo) + 50)
    crawler = core.make_crawler()
    crawler._load_domain_state()
    crawler.fetcher = ArchiveFetcher(s, crawler.allowed_by_robots, cc, archive, concurrency)
    crawler.add_urls([(u, 0.8, 1, "commoncrawl", "page") for u in todo])
    rows = core.db.query("SELECT * FROM frontier WHERE url IN (%s) AND status IN ('pending', 'waiting')"
                         % ",".join("?" * len(todo)), tuple(todo)) if todo else []
    say(f"{host} : {len(archive)} pages trouvées dans l'archive, {len(rows)} à importer…")
    before = crawler.stats.indexed
    sem = asyncio.Semaphore(concurrency)
    done = 0

    async def one(row: dict) -> None:
        nonlocal done
        async with sem:
            await crawler.process(dict(row))
        done += 1
        if done % 100 == 0:
            say(f"{host} : {done}/{len(rows)}")

    try:
        await asyncio.gather(*(one(r) for r in rows))
    finally:
        await crawler.fetcher.close()
    st = crawler.stats
    out = {"site": host, "archive": len(archive), "indexees": st.indexed - before, "refus_robots": st.robots_blocked,
           "erreurs": st.errors}
    say(f"{host} : {out['indexees']} pages indexées ({st.robots_blocked} refusées par robots.txt, {st.errors} erreurs).")
    return out
