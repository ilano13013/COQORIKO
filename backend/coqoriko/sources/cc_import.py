"""Import de pages déjà collectées (Common Crawl, FineWeb-2) dans l'index COQORIKO, par le traitement normal
du robot : robots.txt *actuel* du site vérifié en direct, noindex, plafond par site, doublons, liens."""
from __future__ import annotations

import asyncio
import dataclasses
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
                     sitemaps: bool = True, only_domains: tuple[str, ...] = (),
                     say: Callable[[str], None] = print) -> dict:
    # réglages propres à l'import : ni le plafond relevé ni le filtre de sites ne touchent le robot du serveur
    s = dataclasses.replace(core.settings, crawl_only_domains=only_domains)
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
    from ..bot.crawler import Crawler

    crawler = Crawler(core.db, s, core.indexer)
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
        core.search.clear_cache()  # les nouvelles pages apparaissent tout de suite dans les résultats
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

    # liens découverts : seulement ceux du même site (pas d'explosion de la file d'attente)
    hosts = tuple({h for u in archive if (h := domain_of(u))})
    return await run_import(core, list(archive), provide, host, concurrency=concurrency, only_domains=hosts, say=say)


async def import_fineweb(core, pages: int, min_year: int = 2022, seed: int | None = None, concurrency: int = 64,
                         batch: int = 2000, say: Callable[[str], None] = print) -> dict:
    """Pages françaises tirées au hasard dans FineWeb-2 (voir sources/fineweb.py), par lots : les premières
    pages sont consultables pendant que la suite arrive, et la mémoire reste modeste.
    ``concurrency`` élevée sans impolitesse : chaque page vient d'un site différent, qui ne reçoit qu'une
    requête (son robots.txt) ; le délai vient surtout des sites lents ou disparus."""
    from .fineweb import FineWeb, to_html

    s = core.settings
    fw = FineWeb(f"{s.bot_name}/{s.bot_version} (import de pages publiques ; +{s.bot_info_url or s.public_base_url})")
    say(f"FineWeb-2 : tirage de {pages} pages françaises (collectées depuis {min_year}), par lots de {batch}…")
    total = {"source": "fineweb-2", "proposees": 0, "indexees": 0, "refus_robots": 0, "erreurs": 0}
    seen: set[str] = set()
    rnd_seed = seed
    while total["indexees"] < pages:
        want = min(batch, pages - total["indexees"])
        rows = await asyncio.to_thread(fw.sample, want, min_year, 400, 0.9, rnd_seed, None, normalize_url, say)
        rnd_seed = None if seed is None else rnd_seed + 1
        docs = {u: r for r in rows if (u := normalize_url(r["url"])) and u not in seen}
        if not docs:
            break
        seen.update(docs)

        async def provide(url: str, docs=docs) -> FetchResult:
            return FetchResult(url, url, 200, {"content-type": "text/html; charset=utf-8"}, to_html(docs[url]))

        # pages isolées de sites très divers : pas d'exploration de leurs plans de site, pas de liens
        out = await run_import(core, list(docs), provide, "fineweb-2", concurrency=concurrency, sitemaps=False, say=say)
        for k in ("proposees", "indexees", "refus_robots", "erreurs"):
            total[k] += out.get(k, 0)
        say(f"FineWeb-2 : {total['indexees']} / {pages} pages indexées au total.")
        if out.get("indexees", 0) == 0:
            break  # plus rien d'acceptable (réseau coupé ?) : on s'arrête plutôt que de boucler
    return total


async def import_homepages(core, hosts: list[str], concurrency: int = 32, label: str = "populaires",
                           say: Callable[[str], None] = print) -> dict:
    """Page d'accueil de chaque hôte, explorée en direct par COQORIKOBot (robots.txt respecté).
    Une page par site : les liens ne sont pas suivis (profondeur maximale) et les plans de site sont ignorés.
    Les pages déjà traitées lors d'un lancement précédent ne sont pas redemandées."""
    from ..bot.crawler import Crawler

    s = dataclasses.replace(core.settings, crawl_only_domains=())
    crawler = Crawler(core.db, s, core.indexer)
    crawler.discover_sitemaps = False
    crawler._load_domain_state()
    urls = [u for h in hosts if (u := normalize_url(h if "://" in h else f"https://{h}/"))]
    crawler.add_urls([(u, 0.9, s.crawl_max_depth, label, "page") for u in urls])
    rows: list[dict] = []
    for i in range(0, len(urls), 500):
        chunk = urls[i:i + 500]
        rows += core.db.query("SELECT * FROM frontier WHERE url IN (%s) AND status IN ('pending', 'waiting')"
                              % ",".join("?" * len(chunk)), tuple(chunk))
    say(f"Sites populaires : {len(urls)} pages d'accueil, {len(rows)} à explorer (les autres sont déjà faites).")
    sem = asyncio.Semaphore(concurrency)
    done = 0

    async def one(row: dict) -> None:
        nonlocal done
        async with sem:
            await crawler.process(dict(row))
        done += 1
        if done % 500 == 0:
            say(f"Sites populaires : {done}/{len(rows)} ({crawler.stats.indexed} indexées)")

    try:
        await asyncio.gather(*(one(r) for r in rows))
    finally:
        await crawler.fetcher.close()
    core.search.clear_cache()
    say(f"Sites populaires : terminé, {crawler.stats.indexed} pages d'accueil indexées.")
    return {"source": label, "proposees": len(urls), "indexees": crawler.stats.indexed}
