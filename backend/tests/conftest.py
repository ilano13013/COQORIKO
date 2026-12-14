"""Fixtures de test : base temporaire + deux sites fictifs servis sur 127.0.0.1 et 127.0.0.2."""
from __future__ import annotations

import asyncio
import os
import socket
import threading
from pathlib import Path

import pytest
from aiohttp import web

from coqoriko.config import load_settings
from coqoriko.core import Core
from coqoriko.db import Database

from .fixtures.sites import FixtureState, site_a_app, site_b_app


def _free_port(host: str) -> int:
    s = socket.socket()
    s.bind((host, 0))
    port = s.getsockname()[1]
    s.close()
    return port


class SiteServer:
    """Sert les sites fictifs dans un thread dédié (boucle asyncio séparée)."""

    def __init__(self):
        self.state = FixtureState()
        self.host_a, self.host_b = "127.0.0.1", "127.0.0.2"
        self.port_a, self.port_b = _free_port(self.host_a), _free_port(self.host_b)
        self.base_a = f"http://{self.host_a}:{self.port_a}"
        self.base_b = f"http://{self.host_b}:{self.port_b}"
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        asyncio.set_event_loop(self._loop)

        async def start():
            self._runners = []
            for app, host, port in ((site_a_app(self.state, self.base_b), self.host_a, self.port_a),
                                    (site_b_app(self.state, self.base_a), self.host_b, self.port_b)):
                runner = web.AppRunner(app, access_log=None)
                await runner.setup()
                await web.TCPSite(runner, host, port).start()
                self._runners.append(runner)
            self._ready.set()

        self._loop.run_until_complete(start())
        self._loop.run_forever()

    def start(self):
        self._thread.start()
        self._ready.wait(10)
        return self

    def stop(self):
        async def cleanup():
            for r in self._runners:
                await r.cleanup()
        asyncio.run_coroutine_threadsafe(cleanup(), self._loop).result(10)
        self._loop.call_soon_threadsafe(self._loop.stop)


@pytest.fixture(scope="session")
def sites():
    srv = SiteServer().start()
    yield srv
    srv.stop()


def make_settings(tmp: Path, sites: SiteServer | None = None):
    os.environ["COQORIKO_ENV"] = "test"
    os.environ["COQORIKO_DATA_DIR"] = str(tmp)
    os.environ["COQORIKO_DB_URL"] = os.environ.get("COQORIKO_TEST_DB_URL", f"sqlite:///{tmp / 'test.db'}")
    os.environ["COQORIKO_ENV_FILE"] = str(tmp / "absent.env")
    for k in ("COQORIKO_CRAWL_PROXY", "COQORIKO_CRAWL_CA_BUNDLE", "COQORIKO_CRAWL_ONLY_DOMAINS", "COQORIKO_ENV",
              "COQORIKO_LLM_URL", "COQORIKO_INDEX_ENGINE"):
        os.environ.pop(k, None)  # l'environnement du poste ne doit pas influencer les tests
    os.environ["COQORIKO_WIKIPEDIA"] = "0"  # aucun appel réseau vers Wikipédia pendant les tests
    if sites:
        os.environ["COQORIKO_ALLOW_PRIVATE_HOSTS"] = f"{sites.host_a}:{sites.port_a},{sites.host_b}:{sites.port_b}"
    else:
        os.environ.pop("COQORIKO_ALLOW_PRIVATE_HOSTS", None)
    s = load_settings()
    s.crawl_min_delay = 0.05
    s.crawl_concurrency = 4
    s.require_mfa = True
    return s


@pytest.fixture
def core(tmp_path, sites):
    s = make_settings(tmp_path, sites)
    db = Database(s.db_url)
    if db.dialect == "postgres":
        # base PostgreSQL de test : on repart d'un schéma vide
        db.execute("DROP SCHEMA public CASCADE")
        db.execute("CREATE SCHEMA public")
    c = Core.build(s, db)
    yield c
    db.close()


@pytest.fixture
def crawled(core, sites):
    """Index construit en explorant réellement les deux sites fictifs."""
    from coqoriko.rank.authority import compute_authority

    crawler = core.make_crawler()
    crawler.add_seeds([sites.base_a + "/", sites.base_b + "/"])
    stats = asyncio.run(crawler.run(until_idle=True))
    compute_authority(core.db)
    core.lang.refresh(force=True)
    core.crawl_stats = stats
    return core
