"""Sert les sites fictifs de TEST sur des ports fixes (démonstration locale et tests end-to-end).

Usage : python -m tests.fixtures.serve_fixtures [--port-a 8701] [--port-b 8702]
Puis : COQORIKO_ALLOW_PRIVATE_HOSTS=127.0.0.1:8701,127.0.0.2:8702 python -m coqoriko crawl --seeds http://127.0.0.1:8701/ http://127.0.0.2:8702/
"""
from __future__ import annotations

import argparse
import asyncio

from aiohttp import web

from .sites import FixtureState, site_a_app, site_b_app


async def main(pa: int, pb: int) -> None:
    st = FixtureState()
    a, b = f"http://127.0.0.1:{pa}", f"http://127.0.0.2:{pb}"
    for app, host, port in ((site_a_app(st, b), "127.0.0.1", pa), (site_b_app(st, a), "127.0.0.2", pb)):
        r = web.AppRunner(app, access_log=None)
        await r.setup()
        await web.TCPSite(r, host, port).start()
    print(f"Sites de test : {a}/ et {b}/ (Ctrl+C pour arrêter)", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port-a", type=int, default=8701)
    ap.add_argument("--port-b", type=int, default=8702)
    x = ap.parse_args()
    asyncio.run(main(x.port_a, x.port_b))
