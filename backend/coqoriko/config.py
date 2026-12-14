"""Configuration centrale de COQORIKO.

Toute la configuration provient de variables d'environnement (préfixe ``COQORIKO_``),
éventuellement chargées depuis un fichier ``.env`` local. Aucun secret n'est codé en dur.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parents[1]


def _load_brand() -> dict:
    for p in (REPO_DIR / "brand" / "brand.json", PACKAGE_DIR / "data" / "brand.json"):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {"name": "COQORIKO", "botName": "COQORIKOBot", "botVersion": "1.0", "slogan": "Cherchez librement."}


BRAND = _load_brand()


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(f"COQORIKO_{name}", default)


def _bool(name: str, default: bool) -> bool:
    v = _env(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "oui", "on"}


def _int(name: str, default: int) -> int:
    v = _env(name)
    return int(v) if v not in (None, "") else default


def _float(name: str, default: float) -> float:
    v = _env(name)
    return float(v) if v not in (None, "") else default


@dataclass
class Settings:
    env: str = "dev"  # dev | test | prod
    feedback_enabled: bool = False  # mode essai : notation des résultats (à n'activer qu'en local)
    # Source complémentaire interrogée en direct (aucun stockage local) : l'API publique de Wikipédia.
    # La recherche est transmise par le serveur, jamais par le navigateur : Wikimédia ne voit pas l'IP de l'internaute.
    wikipedia_enabled: bool = True
    wikipedia_lang: str = "fr"
    wikipedia_contact: str = ""  # adresse ou URL de contact ajoutée à l'User-Agent (règles d'usage de Wikimédia)
    data_dir: Path = REPO_DIR / "data"
    db_url: str = ""
    secret_key: str = ""
    public_base_url: str = "http://localhost:8080"
    # Index
    index_engine: str = "native"  # native | meilisearch
    meili_url: str = "http://127.0.0.1:7700"
    meili_key: str = ""
    # Robot d'exploration
    bot_name: str = BRAND.get("botName", "COQORIKOBot")
    bot_version: str = BRAND.get("botVersion", "1.0")
    bot_info_url: str = ""
    crawl_concurrency: int = 16
    crawl_min_delay: float = 1.0  # secondes entre deux requêtes sur un même hôte
    crawl_max_delay: float = 30.0
    crawl_timeout: float = 20.0
    crawl_max_bytes: int = 5 * 1024 * 1024
    crawl_max_depth: int = 8
    crawl_max_pages_per_domain: int = 50_000
    crawl_bandwidth_bps: int = 2 * 1024 * 1024  # octets/s, global
    crawl_recrawl_days: float = 7.0
    allowed_ports: tuple[int, ...] = (80, 443)
    # Proxy de sortie HTTPS facultatif (CONNECT). La résolution DNS des sites est alors faite
    # par le proxy : celui-ci doit lui-même refuser les destinations privées (voir docs/CRAWLER.md).
    crawl_proxy: str = ""
    crawl_ca_bundle: str = ""
    # Exploration ciblée : si non vide, seules ces hôtes sont mis en file (corpus thématique)
    crawl_only_domains: tuple[str, ...] = ()  # autorité de certification supplémentaire (proxy TLS d'entreprise)
    # Hôtes privés explicitement autorisés (tests/dev UNIQUEMENT, refusé en prod)
    allow_private_hosts: tuple[str, ...] = ()
    # Sécurité / administration
    require_mfa: bool = True
    session_ttl_s: int = 8 * 3600
    cookie_secure: bool = False
    rate_limit_per_min: int = 120
    trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1")
    # IA locale (facultative) — serveur compatible llama.cpp / API « chat completions » locale
    llm_url: str = ""
    llm_model: str = "mistral-7b-instruct"
    llm_timeout: float = 60.0
    # Frontend compilé
    frontend_dist: Path = REPO_DIR / "frontend" / "dist"
    extra: dict = field(default_factory=dict)

    @property
    def user_agent(self) -> str:
        info = self.bot_info_url or f"{self.public_base_url.rstrip('/')}/robot"
        return f"Mozilla/5.0 (compatible; {self.bot_name}/{self.bot_version}; +{info})"

    @property
    def is_prod(self) -> bool:
        return self.env == "prod"


def load_settings() -> Settings:
    _load_dotenv(Path(os.environ.get("COQORIKO_ENV_FILE", str(REPO_DIR / ".env"))))
    s = Settings()
    s.env = _env("ENV", "dev") or "dev"
    s.data_dir = Path(_env("DATA_DIR", str(REPO_DIR / "data")) or "data")
    s.db_url = _env("DB_URL", "") or f"sqlite:///{s.data_dir / 'coqoriko.db'}"
    s.secret_key = _env("SECRET_KEY", "") or ""
    if not s.secret_key:
        if s.env == "prod":
            raise RuntimeError("COQORIKO_SECRET_KEY doit être défini en production.")
        s.secret_key = secrets.token_hex(32)  # éphémère en dev/test
    s.public_base_url = _env("PUBLIC_BASE_URL", s.public_base_url) or s.public_base_url
    s.feedback_enabled = _bool("FEEDBACK", False)
    s.wikipedia_enabled = _bool("WIKIPEDIA", True)
    s.wikipedia_lang = (_env("WIKIPEDIA_LANG", "fr") or "fr").strip().lower()[:10]
    s.wikipedia_contact = _env("WIKIPEDIA_CONTACT", "") or ""
    s.index_engine = _env("INDEX_ENGINE", "native") or "native"
    s.meili_url = _env("MEILI_URL", s.meili_url) or s.meili_url
    s.meili_key = _env("MEILI_KEY", "") or ""
    s.bot_info_url = _env("BOT_INFO_URL", "") or ""
    s.crawl_concurrency = _int("CRAWL_CONCURRENCY", s.crawl_concurrency)
    s.crawl_min_delay = _float("CRAWL_MIN_DELAY", s.crawl_min_delay)
    s.crawl_timeout = _float("CRAWL_TIMEOUT", s.crawl_timeout)
    s.crawl_max_bytes = _int("CRAWL_MAX_BYTES", s.crawl_max_bytes)
    s.crawl_max_depth = _int("CRAWL_MAX_DEPTH", s.crawl_max_depth)
    s.crawl_max_pages_per_domain = _int("CRAWL_MAX_PAGES_PER_DOMAIN", s.crawl_max_pages_per_domain)
    s.crawl_bandwidth_bps = _int("CRAWL_BANDWIDTH_BPS", s.crawl_bandwidth_bps)
    s.crawl_recrawl_days = _float("CRAWL_RECRAWL_DAYS", s.crawl_recrawl_days)
    s.crawl_proxy = _env("CRAWL_PROXY", "") or ""
    s.crawl_ca_bundle = _env("CRAWL_CA_BUNDLE", "") or ""
    od = _env("CRAWL_ONLY_DOMAINS")
    if od:
        s.crawl_only_domains = tuple(x.strip().lower() for x in od.split(",") if x.strip())
    ports = _env("ALLOWED_PORTS")
    if ports:
        s.allowed_ports = tuple(int(p) for p in ports.split(",") if p.strip())
    hosts = _env("ALLOW_PRIVATE_HOSTS")
    if hosts:
        if s.env == "prod":
            raise RuntimeError("COQORIKO_ALLOW_PRIVATE_HOSTS est interdit en production (protection SSRF).")
        s.allow_private_hosts = tuple(h.strip().lower() for h in hosts.split(",") if h.strip())
    s.require_mfa = _bool("REQUIRE_MFA", True)
    s.cookie_secure = _bool("COOKIE_SECURE", s.env == "prod")
    s.rate_limit_per_min = _int("RATE_LIMIT_PER_MIN", s.rate_limit_per_min)
    tp = _env("TRUSTED_PROXIES")
    if tp is not None:
        s.trusted_proxies = tuple(x.strip() for x in tp.split(",") if x.strip())
    s.llm_url = _env("LLM_URL", "") or ""
    s.llm_model = _env("LLM_MODEL", s.llm_model) or s.llm_model
    fd = _env("FRONTEND_DIST")
    if fd:
        s.frontend_dist = Path(fd)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
