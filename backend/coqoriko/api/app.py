"""COQORIKO Search — API REST (documentée en OpenAPI sur /api/docs) et service des pages."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import feedback as fb
from ..ai.assistant import Assistant
from ..bot.urls import normalize_url
from ..config import BRAND
from ..core import Core
from ..espaces import Espace
from ..settings_store import get_setting
from ..shield.ratelimit import RateLimiter
from ..sources.wikipedia import Wikipedia
from . import admin

log = logging.getLogger("coqoriko.api")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https: http:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")

REPORT_REASONS = {"spam", "malveillant", "illicite", "trompeur", "obsolete", "vie-privee", "autre"}


class ReportIn(BaseModel):
    url: str = Field(max_length=2048)
    reason: str = Field(max_length=30)
    comment: str = Field(default="", max_length=2000)


class RemovalIn(BaseModel):
    url: str = Field(max_length=2048)
    email: str = Field(default="", max_length=254)
    legal_basis: str = Field(default="", max_length=100)
    details: str = Field(default="", max_length=5000)


class SubmitIn(BaseModel):
    url: str = Field(max_length=2048)


class FeedbackIn(BaseModel):
    q: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=8, max_length=2048, pattern="^https?://")
    kind: str = Field(default="result", pattern="^(result|missing)$")
    rank: int | None = Field(default=None, ge=1, le=1000)
    grade: int | None = Field(default=None, ge=0, le=2)
    comment: str = Field(default="", max_length=1000)


class ContactIn(BaseModel):
    nom: str = Field(min_length=2, max_length=120)
    organisation: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=6, max_length=254, pattern=r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
    telephone: str = Field(default="", max_length=30, pattern=r"^[0-9 +().-]*$")
    site: str = Field(default="", max_length=300)
    formule: str = Field(default="", max_length=40)
    message: str = Field(default="", max_length=3000)
    consentement: bool
    site_web: str = Field(default="", max_length=300)  # champ piège invisible : rempli seulement par les robots


CONTACT_RETENTION_S = 3 * 365 * 86400


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[dict] = Field(default_factory=list, max_length=8)
    mode: str = Field(default="auto", pattern="^(auto|extractif|generatif)$")


def client_ip(request: Request, trusted: tuple[str, ...]) -> str:
    ip = request.client.host if request.client else "0.0.0.0"
    if ip in trusted:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            cand = fwd.split(",")[0].strip()
            try:
                ipaddress.ip_address(cand)
                return cand
            except ValueError:
                pass
    return ip


def create_app(core: Core | None = None, with_crawler: bool = False) -> FastAPI:
    core = core or Core.build()
    s = core.settings
    limiter = RateLimiter(s.rate_limit_per_min)
    heavy_limiter = RateLimiter(max(6, s.rate_limit_per_min // 10))
    assistant = Assistant(core.search, s.llm_url, s.llm_model, s.llm_timeout)
    crawler_task: dict = {}
    contact = s.wikipedia_contact or s.bot_info_url or f"{s.public_base_url.rstrip('/')}/robot"
    wiki = Wikipedia(s.wikipedia_lang, f"COQORIKO/{s.bot_version} ({contact}) moteur de recherche libre",
                     enabled=s.wikipedia_enabled)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # ressources linguistiques construites au démarrage, pas lors de la première recherche
        await asyncio.to_thread(core.lang.refresh, True)
        if with_crawler:
            core.embedded_crawler = True
            crawler = core.make_crawler()
            crawler_task["c"] = crawler
            crawler_task["t"] = asyncio.create_task(_crawl_forever(crawler))
            crawler_task["a"] = asyncio.create_task(_authority_loop())
        yield
        for key in ("t", "a"):
            t = crawler_task.get(key)
            if t:
                t.cancel()
        core.metrics.flush()
        core.espaces.flush()

    async def _authority_loop(period: float = 300.0):
        """Robot intégré : l'autorité (graphe des liens) est recalculée quand l'index a changé.
        Sans cela, les pages explorées par le serveur gardaient une autorité nulle."""
        from ..rank.authority import compute_authority

        last: tuple | None = None
        while True:
            await asyncio.sleep(period)
            try:
                n = core.db.scalar("SELECT COUNT(*) AS n FROM documents", default=0)
                links = core.db.scalar("SELECT COUNT(*) AS n FROM links", default=0)
                if (n, links) != last:
                    await asyncio.to_thread(compute_authority, core.db)
                    core.search.clear_cache()
                    last = (n, links)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("recalcul de l'autorité impossible ; nouvel essai plus tard")

    async def _crawl_forever(crawler):
        while True:
            try:
                await crawler.run(until_idle=False)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("robot interrompu ; redémarrage dans 10 s")
            await asyncio.sleep(10)
            crawler.fetcher = type(crawler.fetcher)(crawler.s, robots_check=crawler.allowed_by_robots)

    app = FastAPI(title="COQORIKO API", version="1.0.0", description=f"{BRAND.get('slogan')} — API du moteur de recherche COQORIKO.",
                  docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.core = core
    app.state.crawler_task = crawler_task

    @app.middleware("http")
    async def security(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and not path.startswith(("/api/favicon/", "/api/wiki/vignette", "/api/docs", "/api/openapi")):
            ip = client_ip(request, s.trusted_proxies)
            lim = heavy_limiter if path.startswith(("/api/ai/", "/api/report", "/api/removal", "/api/submit", "/api/admin/login",
                                                                   "/api/contact")) \
                and request.method == "POST" else limiter
            if not lim.allow(ip):
                return JSONResponse({"detail": "Trop de requêtes. Réessayez dans un instant."}, status_code=429,
                                    headers={"Retry-After": "30"})
        resp: Response = await call_next(request)
        if path.startswith("/api/admin/") and request.method in ("POST", "PUT", "DELETE") and resp.status_code < 400:
            core.search.clear_cache()  # déréférencement, poids, purge : effet immédiat sur les résultats
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=(), interest-cohort=()")
        resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if not path.startswith("/api/docs"):
            resp.headers.setdefault("Content-Security-Policy", CSP)
        if s.cookie_secure:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if path.startswith("/api/") and "cache-control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ------------------------------------------------------------------ public
    @app.get("/api/health", tags=["système"])
    def health():
        core.db.scalar("SELECT 1 AS x")
        return {"status": "ok", "engine": core.engine.name}

    @app.get("/api/search", tags=["recherche"])
    def search(q: str = Query(..., min_length=1, max_length=500), page: int = Query(1, ge=1, le=50),
               per_page: int = Query(10, ge=1, le=50), lang: str | None = Query(None, max_length=5),
               time: str | None = Query(None, pattern="^(day|week|month|year)$"),
               vertical: str = Query("web", pattern="^(web|images|news|videos)$"),
               sort: str = Query("relevance", pattern="^(relevance|date)$")):
        res = core.search.search(q, page=page, per_page=per_page, lang=lang, time_range=time, vertical=vertical, sort=sort)
        return res.to_dict()

    @app.get("/api/suggest", tags=["recherche"])
    def suggest(q: str = Query("", max_length=200), format: str = Query("json", pattern="^(json|opensearch)$")):
        sugg = core.lang.suggest(q) if q.strip() else []
        if format == "opensearch":
            return JSONResponse([q, sugg], media_type="application/x-suggestions+json")
        return {"query": q, "suggestions": sugg}

    @app.get("/api/stats", tags=["système"])
    def public_stats():
        return {
            "documents_indexes": core.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL", default=0),
            "domaines": core.db.scalar("SELECT COUNT(DISTINCT domain) AS n FROM documents", default=0),
            "moteur": core.engine.name,
            "ia_generative": assistant.generative_available,
        }

    @app.get("/api/brand", tags=["système"])
    def brand():
        return BRAND

    @app.get("/api/config", tags=["système"])
    def public_config():
        return {"essai": s.feedback_enabled, "wikipedia": s.wikipedia_enabled}

    # ------------------------------------------------- Wikipédia en direct
    @app.get("/api/wiki", tags=["recherche"])
    def wiki_search(q: str = Query(..., min_length=1, max_length=300)):
        """Articles de Wikipédia pour la recherche, interrogés en direct (rien n'est stocké sur le disque)."""
        if not s.wikipedia_enabled:
            return {"source": "Wikipédia", "results": [], "panel": None, "desactive": True}
        return wiki.lookup(q)

    @app.get("/api/wiki/une", tags=["recherche"])
    def wiki_featured():
        if not s.wikipedia_enabled:
            return {"desactive": True}
        return wiki.featured()

    @app.get("/api/wiki/vignette", tags=["recherche"], include_in_schema=False)
    def wiki_thumb(src: str = Query(..., max_length=1000)):
        got = wiki.thumbnail_bytes(src) if s.wikipedia_enabled else None
        if not got:
            return Response(status_code=404, headers={"Cache-Control": "public, max-age=3600"})
        body, ctype = got
        return Response(body, media_type=ctype, headers={"Cache-Control": "public, max-age=604800",
                                                        "Content-Security-Policy": "default-src 'none'"})

    # ---------------------------------------------------------- mode essai (local)
    def _trial_only(request: Request) -> None:
        if not s.feedback_enabled:
            raise HTTPException(404, "Mode essai désactivé")

    def _local_only(request: Request) -> None:
        _trial_only(request)
        host = request.client.host if request.client else ""
        try:
            if not ipaddress.ip_address(host).is_loopback:
                raise HTTPException(403, "Export réservé à l'ordinateur local")
        except ValueError:
            raise HTTPException(403, "Export réservé à l'ordinateur local") from None

    @app.post("/api/feedback", tags=["mode essai"], status_code=201, dependencies=[Depends(_trial_only)])
    def give_feedback(body: FeedbackIn):
        if body.kind == "result":
            if body.grade is None:
                raise HTTPException(422, "note manquante (0 = KO, 1 = moyen, 2 = bon)")
            fb.record_result(core.db, body.q, body.url, body.rank, body.grade, body.comment)
        else:
            url = normalize_url(body.url)
            if not url:
                raise HTTPException(422, "URL invalide")
            fb.record_missing(core.db, body.q, url, body.comment)
            return {"ok": True, "exploration": _explore_now(url)}
        return {"ok": True}

    def _explore_now(url: str) -> bool:
        """Page signalée manquante : mise en tête de la file du robot avec la page d'accueil de son site,
        même si le site ne figure pas dans la liste de l'essai (il y est ajouté, durablement)."""
        from ..bot.crawler import Crawler
        from ..bot.urls import domain_of
        from ..settings_store import set_setting

        d = domain_of(url)
        if not d:
            return False
        if s.crawl_only_domains and d not in s.crawl_only_domains:
            s.crawl_only_domains = (*s.crawl_only_domains, d)
            extra = list(dict.fromkeys([*(get_setting(core.db, "essai.domaines_signales", []) or []), d]))
            set_setting(core.db, "essai.domaines_signales", extra)
        home = normalize_url(f"{url.split('://', 1)[0]}://{d}/")
        targets = [u for u in dict.fromkeys([url, home]) if u]
        c = Crawler(core.db, s, core.indexer)
        c._load_domain_state()
        c.add_urls([(u, 1.0, 0, "signalement", "page") for u in targets])
        core.db.execute(
            f"UPDATE frontier SET status = 'pending', next_fetch_at = 0, priority = 1.0 WHERE url IN ({core.db.in_clause(targets)}) "
            "AND status IN ('done', 'error', 'gone', 'skipped', 'pending', 'waiting')", targets)
        return bool(core.db.query_one(
            f"SELECT url FROM frontier WHERE url IN ({core.db.in_clause(targets)}) AND status = 'pending'", targets))

    @app.get("/api/feedback", tags=["mode essai"], dependencies=[Depends(_trial_only)])
    def feedback_for_query(q: str = Query(..., min_length=1, max_length=500)):
        return {"avis": fb.for_query(core.db, q)}

    @app.get("/api/feedback/export", tags=["mode essai"], dependencies=[Depends(_local_only)])
    def feedback_export(format: str = Query("md", pattern="^(md|json)$")):
        stamp = time.strftime("%Y-%m-%d")
        if format == "json":
            return JSONResponse(fb.export_qrels(core.db), headers={
                "Content-Disposition": f'attachment; filename="coqoriko-avis-{stamp}.json"'})
        return Response(fb.export_markdown(core.db), media_type="text/markdown; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="coqoriko-avis-{stamp}.md"'})

    @app.post("/api/ai/ask", tags=["COQORIKO AI"])
    def ai_ask(body: AskIn):
        return assistant.ask(body.question, body.history, body.mode)

    @app.post("/api/report", tags=["signalements"], status_code=201)
    def report(body: ReportIn):
        if body.reason not in REPORT_REASONS:
            raise HTTPException(422, "motif inconnu")
        url = normalize_url(body.url)
        if not url:
            raise HTTPException(422, "URL invalide")
        core.db.execute("INSERT INTO reports(created_at, url, reason, comment, status) VALUES (?, ?, ?, ?, 'open')",
                        (time.time(), url, body.reason, body.comment.strip()))
        return {"ok": True, "message": "Merci : votre signalement sera examiné par l'équipe."}

    @app.post("/api/removal", tags=["signalements"], status_code=201)
    def removal(body: RemovalIn):
        url = normalize_url(body.url)
        if not url:
            raise HTTPException(422, "URL invalide")
        core.db.execute("INSERT INTO removal_requests(created_at, url, requester_email, legal_basis, details, status) "
                        "VALUES (?, ?, ?, ?, ?, 'open')", (time.time(), url, body.email.strip(), body.legal_basis, body.details))
        return {"ok": True, "message": "Demande enregistrée. Elle sera traitée dans les meilleurs délais."}

    @app.post("/api/submit-url", tags=["webmaster"], status_code=202)
    def submit(body: SubmitIn):
        url = normalize_url(body.url)
        if not url:
            raise HTTPException(422, "URL invalide")
        from ..bot.crawler import Crawler

        c = Crawler(core.db, s, core.indexer)
        c._load_domain_state()
        n = c.add_urls([(url, 0.6, 0, "soumission", "page")])
        return {"ok": True, "nouvelle": bool(n),
                "message": "URL reçue. Une soumission ne garantit ni l'indexation ni un meilleur classement."}

    @app.get("/api/favicon/{domain}", tags=["recherche"])
    def favicon(domain: str):
        row = core.db.query_one("SELECT favicon, favicon_type FROM domains WHERE domain = ?", (domain[:300],))
        if not row or not row["favicon"]:
            return Response(status_code=404, headers={"Cache-Control": "public, max-age=86400"})
        return Response(bytes(row["favicon"]), media_type=row["favicon_type"] or "image/x-icon",
                        headers={"Cache-Control": "public, max-age=604800", "Content-Security-Policy": "default-src 'none'"})

    # ------------------------------------------------------- moteur pour votre site
    own_origins = {s.public_base_url.rstrip("/").lower()}

    def _espace(cle: str, request: Request) -> tuple[Espace, dict]:
        esp = core.espaces.by_key(cle)
        if not esp or not esp.actif:
            raise HTTPException(404, "Espace inconnu ou désactivé.")
        origin = (request.headers.get("origin") or "").rstrip("/")
        headers: dict = {"Vary": "Origin"}
        if origin:
            same = origin.lower() in own_origins or origin.lower().split("://", 1)[-1] == (request.headers.get("host") or "").lower()
            if not same and origin.lower() not in esp.origines:
                # l'en-tête CORS permet au widget d'afficher ce message (utile pendant l'installation) ;
                # il ne donne accès à aucun résultat
                raise HTTPException(403, f"Ce site ({origin}) n'est pas autorisé à utiliser cet espace de recherche.",
                                    headers={"Access-Control-Allow-Origin": origin, "Vary": "Origin"})
            headers["Access-Control-Allow-Origin"] = origin
        return esp, headers

    @app.options("/api/site/{cle}/{rest:path}", include_in_schema=False)
    def site_preflight(cle: str, rest: str, request: Request):
        _, headers = _espace(cle, request)
        headers.update({"Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "86400"})
        return Response(status_code=204, headers=headers)

    @app.get("/api/site/{cle}/config", tags=["moteur pour votre site"])
    def site_config(cle: str, request: Request):
        esp, headers = _espace(cle, request)
        headers["Cache-Control"] = "public, max-age=300"
        return JSONResponse(esp.public(), headers=headers)

    @app.get("/api/site/{cle}/search", tags=["moteur pour votre site"])
    def site_search(cle: str, request: Request, q: str = Query(..., min_length=1, max_length=500),
                    page: int = Query(1, ge=1, le=50), per_page: int = Query(10, ge=1, le=30)):
        """Recherche limitée aux domaines de l'espace. Aucune donnée sur le visiteur n'est conservée ;
        seul le nombre de recherches du mois est compté (facturation, quota)."""
        esp, headers = _espace(cle, request)
        if core.espaces.over_quota(esp):
            return JSONResponse({"detail": "Quota mensuel de recherches atteint pour ce site."}, status_code=429,
                                headers=headers)
        core.espaces.record(esp)
        res = core.search.search(q, page=page, per_page=per_page, restrict=esp.domaines)
        keep = ("url", "domain", "title", "title_segments", "snippet", "snippet_segments", "date")
        return JSONResponse({
            "query": res.query, "page": res.page, "per_page": res.per_page, "total": res.total,
            "took_ms": res.took_ms, "corrected_query": res.corrected_query, "suggested_query": res.suggested_query,
            "related": res.related, "results": [{k: r.get(k) for k in keep} for r in res.results],
        }, headers=headers)

    # ------------------------------------------------------- page commerciale
    @app.get("/api/offre", tags=["moteur pour votre site"])
    def offre():
        """Espace de démonstration affiché sur la page « COQORIKO pour votre site » (choisi dans la Console)."""
        cle = get_setting(core.db, "offre.demo_cle")
        esp = core.espaces.by_key(cle) if cle else None
        return {"demo": {"cle": esp.cle, "nom": esp.nom, "domaines": list(esp.domaines)} if esp and esp.actif else None}

    @app.post("/api/contact", tags=["moteur pour votre site"], status_code=201)
    def contact(body: ContactIn):
        if not body.consentement:
            raise HTTPException(422, "Merci d'accepter que vos coordonnées soient utilisées pour vous répondre.")
        if body.site_web:
            return {"ok": True}  # robot : réponse identique, rien n'est enregistré
        now = time.time()
        core.db.execute("DELETE FROM demandes_contact WHERE created_at < ?", (now - CONTACT_RETENTION_S,))
        core.db.insert(
            "INSERT INTO demandes_contact(created_at, nom, organisation, email, telephone, site, formule, message, statut) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'nouvelle')",
            (now, body.nom.strip(), body.organisation.strip(), body.email.strip(), body.telephone.strip(),
             body.site.strip(), body.formule.strip(), body.message.strip()))
        return {"ok": True}

    app.include_router(admin.router(core, assistant))

    # ------------------------------------------------------------------ frontend
    dist: Path = s.frontend_dist

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        if not dist.exists():
            return JSONResponse({"detail": "Frontend non compilé : exécutez `npm run build` dans frontend/."}, status_code=503)
        target = (dist / full_path).resolve()
        if full_path and target.is_file() and dist.resolve() in target.parents:
            cache = "public, max-age=31536000, immutable" if "/assets/" in f"/{full_path}" else "public, max-age=3600"
            return FileResponse(target, headers={"Cache-Control": cache})
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app
