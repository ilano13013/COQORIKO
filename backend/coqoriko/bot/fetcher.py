"""Client HTTP du robot : redirections manuelles revalidées, taille bornée, contrôle de bande passante,
requêtes conditionnelles (ETag / Last-Modified)."""
from __future__ import annotations

import asyncio
import ssl
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import aiohttp

from ..config import Settings
from ..shield.netguard import BlockedDestination, GuardedResolver, NetPolicy
from .urls import normalize_url

ACCEPTED_TYPES = ("text/html", "application/xhtml+xml")


@dataclass
class FetchResult:
    url: str  # URL demandée
    final_url: str
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    elapsed_ms: int = 0
    redirects: list[str] = field(default_factory=list)
    error: str | None = None
    truncated: bool = False
    permanent_redirect: bool = False

    @property
    def content_type(self) -> str:
        return (self.headers.get("content-type") or "").split(";")[0].strip().lower()

    def text(self) -> str:
        ct = self.headers.get("content-type") or ""
        charset = None
        if "charset=" in ct.lower():
            charset = ct.lower().split("charset=")[-1].split(";")[0].strip().strip('"')
        for enc in (charset, "utf-8", "cp1252", "latin-1"):
            if not enc:
                continue
            try:
                return self.body.decode(enc)
            except (LookupError, UnicodeDecodeError):
                continue
        return self.body.decode("utf-8", errors="replace")


class Bandwidth:
    """Seau à jetons global en octets/seconde."""

    def __init__(self, bps: int):
        self.bps = max(bps, 1024)
        self.tokens = float(self.bps)
        self.ts = time.monotonic()
        self._lock = asyncio.Lock()

    async def consume(self, n: int) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self.tokens = min(self.bps, self.tokens + (now - self.ts) * self.bps)
                self.ts = now
                if self.tokens >= n or n > self.bps:
                    self.tokens -= min(n, self.tokens) if n > self.bps else n
                    return
                await asyncio.sleep((n - self.tokens) / self.bps)


class Fetcher:
    def __init__(self, settings: Settings, robots_check=None):
        self.s = settings
        self.policy = NetPolicy(settings.allowed_ports, settings.allow_private_hosts)
        self.bandwidth = Bandwidth(settings.crawl_bandwidth_bps)
        self.robots_check = robots_check  # coroutine(url) -> bool, revalide chaque redirection
        self._session: aiohttp.ClientSession | None = None
        self.proxy = settings.crawl_proxy or None
        self._ssl: ssl.SSLContext | bool = True
        if settings.crawl_ca_bundle:
            ctx = ssl.create_default_context()
            ctx.load_verify_locations(settings.crawl_ca_bundle)
            self._ssl = ctx
        # Le résolveur gardé ne voit que l'hôte du proxy : on autorise explicitement celui-ci,
        # et lui seul ; les URL explorées restent soumises à check_url (IP littérales, noms internes).
        resolver_policy = self.policy
        if self.proxy:
            pp = urlsplit(self.proxy)
            if pp.scheme != "http" or not pp.hostname:
                raise ValueError("COQORIKO_CRAWL_PROXY doit être de la forme http://hôte:port")
            resolver_policy = NetPolicy(settings.allowed_ports,
                                        (*settings.allow_private_hosts, f"{pp.hostname}:{pp.port or 80}"))
        self._resolver_policy = resolver_policy

    async def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(
                resolver=GuardedResolver(self._resolver_policy), limit=max(self.s.crawl_concurrency * 2, 10),
                limit_per_host=4, ttl_dns_cache=300,
            )
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=aiohttp.ClientTimeout(total=self.s.crawl_timeout, sock_connect=10),
                headers={
                    "User-Agent": self.s.user_agent,
                    "Accept": "text/html,application/xhtml+xml;q=0.9,application/xml;q=0.8,*/*;q=0.5",
                    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.7,*;q=0.5",
                },
                trust_env=False,  # jamais de proxy implicite : seul COQORIKO_CRAWL_PROXY est utilisé
                cookie_jar=aiohttp.DummyCookieJar(),
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def fetch(self, url: str, *, max_redirects: int = 5, conditional: dict | None = None,
                    accept_types: tuple[str, ...] | None = ACCEPTED_TYPES, max_bytes: int | None = None) -> FetchResult:
        t0 = time.monotonic()
        current = url
        redirects: list[str] = []
        permanent = True
        max_bytes = max_bytes or self.s.crawl_max_bytes
        sess = await self.session()
        for _hop in range(max_redirects + 1):
            try:
                self.policy.check_url(current)
            except BlockedDestination as e:
                return FetchResult(url, current, 0, error=f"bloqué: {e}", redirects=redirects,
                                   elapsed_ms=int((time.monotonic() - t0) * 1000))
            headers = {}
            if conditional and current == url:
                if conditional.get("etag"):
                    headers["If-None-Match"] = conditional["etag"]
                if conditional.get("last_modified"):
                    headers["If-Modified-Since"] = conditional["last_modified"]
            try:
                async with sess.get(current, allow_redirects=False, headers=headers,
                                    proxy=self.proxy, ssl=self._ssl) as resp:
                    hdrs = {k.lower(): v for k, v in resp.headers.items()}
                    if resp.status in (301, 302, 303, 307, 308):
                        loc = hdrs.get("location")
                        nxt = normalize_url(loc, current) if loc else None
                        if not nxt:
                            return FetchResult(url, current, resp.status, hdrs, error="redirection invalide",
                                               redirects=redirects, elapsed_ms=int((time.monotonic() - t0) * 1000))
                        if resp.status not in (301, 308):
                            permanent = False
                        redirects.append(nxt)
                        if self.robots_check and not await self.robots_check(nxt):
                            return FetchResult(url, nxt, 0, hdrs, error="robots.txt interdit la cible de redirection",
                                               redirects=redirects, elapsed_ms=int((time.monotonic() - t0) * 1000))
                        current = nxt
                        continue
                    body = b""
                    truncated = False
                    ct = (hdrs.get("content-type") or "").split(";")[0].strip().lower()
                    if resp.status == 200 and (accept_types is None or not ct or ct in accept_types):
                        cl = hdrs.get("content-length")
                        if cl and cl.isdigit() and int(cl) > max_bytes * 4:
                            truncated = True
                        else:
                            chunks = []
                            size = 0
                            async for chunk in resp.content.iter_chunked(65536):
                                await self.bandwidth.consume(len(chunk))
                                chunks.append(chunk)
                                size += len(chunk)
                                if size > max_bytes:
                                    truncated = True
                                    break
                            body = b"".join(chunks)[:max_bytes]
                    return FetchResult(url, current, resp.status, hdrs, body, int((time.monotonic() - t0) * 1000),
                                       redirects, truncated=truncated, permanent_redirect=bool(redirects) and permanent)
            except BlockedDestination as e:
                return FetchResult(url, current, 0, error=f"bloqué: {e}", redirects=redirects,
                                   elapsed_ms=int((time.monotonic() - t0) * 1000))
            except asyncio.TimeoutError:
                return FetchResult(url, current, 0, error="délai dépassé", redirects=redirects,
                                   elapsed_ms=int((time.monotonic() - t0) * 1000))
            except (aiohttp.ClientError, OSError, ValueError) as e:
                msg = str(e) or e.__class__.__name__
                if "non publiques" in msg:
                    msg = "bloqué: " + msg
                return FetchResult(url, current, 0, error=f"réseau: {msg[:300]}", redirects=redirects,
                                   elapsed_ms=int((time.monotonic() - t0) * 1000))
        return FetchResult(url, current, 0, error="trop de redirections", redirects=redirects,
                           elapsed_ms=int((time.monotonic() - t0) * 1000))
