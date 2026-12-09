"""Exploration via un proxy de sortie (COQORIKO_CRAWL_PROXY)."""
from __future__ import annotations

import aiohttp
from aiohttp import web

from coqoriko.bot.fetcher import Fetcher

from .conftest import _free_port, make_settings


async def _start_proxy(seen: list[str]):
    """Proxy HTTP minimal (requêtes en forme absolue) pour le test."""
    async def handler(request: web.Request):
        target = str(request.url)
        seen.append(target)
        async with aiohttp.ClientSession(trust_env=False) as s:
            async with s.get(target, allow_redirects=False) as r:
                body = await r.read()
                headers = {k: v for k, v in r.headers.items()
                           if k.lower() in ("content-type", "location", "etag", "last-modified")}
                return web.Response(status=r.status, body=body, headers=headers)

    app = web.Application()
    app.router.add_route("GET", "/{tail:.*}", handler)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    port = _free_port("127.0.0.3")
    await web.TCPSite(runner, "127.0.0.3", port).start()
    return runner, f"http://127.0.0.3:{port}"


async def test_fetch_through_proxy(tmp_path, sites):
    seen: list[str] = []
    runner, proxy = await _start_proxy(seen)
    try:
        s = make_settings(tmp_path, sites)
        s.crawl_proxy = proxy
        f = Fetcher(s)
        res = await f.fetch(sites.base_a + "/")
        assert res.status == 200 and b"Carnet" in res.body
        assert seen and seen[0].startswith(sites.base_a)
        # la politique s'applique toujours aux URL explorées, proxy ou non
        blocked = await f.fetch("http://169.254.169.254/latest/meta-data/")
        assert blocked.error and blocked.error.startswith("bloqué")
        assert all("169.254" not in u for u in seen)
        await f.close()
    finally:
        await runner.cleanup()


def test_proxy_must_be_http_url(tmp_path, sites):
    s = make_settings(tmp_path, sites)
    s.crawl_proxy = "socks5://127.0.0.1:1080"
    try:
        Fetcher(s)
    except ValueError:
        return
    raise AssertionError("schéma de proxy invalide accepté")
