"""COQORIKO Console — API d'administration (authentification + MFA + CSRF + rôles + journal d'audit)."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from ..bot.crawler import set_crawler_state
from ..bot.urls import domain_of, normalize_url
from ..core import Core
from ..espaces import EspaceInvalide, month, seed_urls
from ..metrics import system_metrics
from ..rank.authority import compute_authority
from ..rank.ranker import DEFAULT_WEIGHTS, WEIGHT_DOC, merge_weights
from ..settings_store import audit, get_setting, set_setting
from ..shield import auth

COOKIE = "cq_session"
ROLE_LEVEL = {"viewer": 0, "operator": 1, "admin": 2}


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    totp: str = Field(default="", max_length=10)


class SeedsIn(BaseModel):
    urls: list[str] = Field(max_length=1000)
    priority: float = Field(default=1.0, ge=0, le=1)


class DomainIn(BaseModel):
    excluded: bool | None = None
    priority: float | None = Field(default=None, ge=0, le=1)


class WeightsIn(BaseModel):
    weights: dict[str, float]


class CrawlerConfigIn(BaseModel):
    min_delay: float | None = Field(default=None, ge=0.2, le=60)
    concurrency: int | None = Field(default=None, ge=1, le=256)


class UrlIn(BaseModel):
    url: str = Field(max_length=2048)


class StatusIn(BaseModel):
    status: str = Field(pattern="^(open|resolved|rejected)$")


class RemovalDecisionIn(BaseModel):
    action: str = Field(pattern="^(approve|reject)$")
    resolution: str = Field(default="", max_length=2000)


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(default="operator", pattern="^(admin|operator|viewer)$")


class EspaceIn(BaseModel):
    nom: str | None = Field(default=None, max_length=120)
    domaines: list[str] | None = Field(default=None, max_length=50)
    origines: list[str] | None = Field(default=None, max_length=50)
    couleur: str | None = Field(default=None, max_length=7)
    quota_mensuel: int | None = Field(default=None, ge=0, le=1_000_000_000)
    actif: bool | None = None
    nouvelle_cle: bool = False


class ContactStatutIn(BaseModel):
    statut: str = Field(pattern="^(nouvelle|en-cours|traitee|archivee)$")


class DemoIn(BaseModel):
    espace_id: int | None = None


class EvalIn(BaseModel):
    weights: dict[str, float] | None = None


def router(core: Core, assistant) -> APIRouter:
    r = APIRouter(prefix="/api/admin", tags=["COQORIKO Console"])
    db, s = core.db, core.settings

    def session(request: Request) -> dict:
        sess = auth.get_session(db, request.cookies.get(COOKIE))
        if not sess:
            raise HTTPException(401, "Authentification requise.")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            token = request.headers.get("x-csrf-token", "")
            import hmac

            if not token or not hmac.compare_digest(token, sess["csrf_token"]):
                raise HTTPException(403, "Jeton CSRF invalide.")
        return sess

    def need(level: str):
        def dep(sess: dict = Depends(session)) -> dict:
            if ROLE_LEVEL.get(sess["role"], -1) < ROLE_LEVEL[level]:
                raise HTTPException(403, "Permissions insuffisantes.")
            return sess
        return dep

    viewer, operator, admin = need("viewer"), need("operator"), need("admin")

    # ------------------------------------------------------------- session
    @r.post("/login")
    def login(body: LoginIn, response: Response):
        user = auth.authenticate(db, body.username, body.password, body.totp, s.require_mfa)
        if not user:
            audit(db, body.username[:64], "connexion-echec")
            raise HTTPException(401, "Identifiants ou code de vérification invalides.")
        token, csrf = auth.create_session(db, user["id"], s.session_ttl_s)
        response.set_cookie(COOKIE, token, max_age=s.session_ttl_s, httponly=True, secure=s.cookie_secure,
                            samesite="strict", path="/api/admin")
        audit(db, user["username"], "connexion")
        return {"username": user["username"], "role": user["role"], "csrf": csrf}

    @r.post("/logout")
    def logout(request: Request, response: Response, sess: dict = Depends(session)):
        auth.delete_session(db, request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/api/admin")
        audit(db, sess["username"], "deconnexion")
        return {"ok": True}

    @r.get("/me")
    def me(sess: dict = Depends(session)):
        return {"username": sess["username"], "role": sess["role"], "csrf": sess["csrf_token"]}

    # ------------------------------------------------------------- métriques
    @r.get("/metrics")
    def metrics(sess: dict = Depends(viewer)):
        now = time.time()
        day = now - 86400
        q = db.scalar
        frontier = {row["status"]: row["n"] for row in db.query("SELECT status, COUNT(*) AS n FROM frontier GROUP BY status")}
        log24 = {row["outcome"]: row["n"] for row in
                 db.query("SELECT outcome, COUNT(*) AS n FROM crawl_log WHERE ts >= ? GROUP BY outcome", (day,))}
        http24 = {str(row["status"]): row["n"] for row in
                  db.query("SELECT status, COUNT(*) AS n FROM crawl_log WHERE ts >= ? AND outcome <> 'robots' GROUP BY status", (day,))}
        fetched24 = sum(v for k, v in log24.items() if k not in ("robots", "sitemap", "sitemap-erreur"))
        ok24 = sum(log24.get(k, 0) for k in ("indexed", "updated", "unchanged", "inchange", "duplicate", "near-duplicate",
                                               "noindex", "canonique"))
        err24 = sum(log24.get(k, 0) for k in ("erreur-reseau", "erreur-http", "exception", "bloque"))
        due = q("SELECT COUNT(*) AS n FROM frontier WHERE status IN ('pending','done') AND next_fetch_at <= ? AND kind = 'page'",
                (now,), 0)
        return {
            "genere_le": now,
            "index": {
                "documents": q("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL", default=0),
                "domaines": q("SELECT COUNT(DISTINCT domain) AS n FROM documents", default=0),
                "termes": q("SELECT COUNT(*) AS n FROM terms WHERE df > 0", default=0),
                "liens": q("SELECT COUNT(*) AS n FROM links", default=0),
                "images": q("SELECT COUNT(*) AS n FROM images", default=0),
                "moteur": core.engine.name,
                "indexes_24h": log24.get("indexed", 0),
                "mis_a_jour_24h": log24.get("updated", 0),
                "supprimes_24h": log24.get("supprime", 0) + log24.get("noindex", 0),
            },
            "robot": {
                "etat": get_setting(db, "crawler.state", "running"),
                "integre_au_serveur": bool(core_crawler_running()),
                "frontiere": frontier,
                "a_explorer_maintenant": due,
                "decouvertes_24h": q("SELECT COUNT(*) AS n FROM frontier WHERE discovered_at >= ?", (day,), 0),
                "pages_explorees_24h": fetched24,
                "taux_reussite_24h": round(ok24 / fetched24, 4) if fetched24 else None,
                "taux_erreur_24h": round(err24 / fetched24, 4) if fetched24 else None,
                "issues_24h": log24,
                "http_24h": http24,
                "octets_24h": q("SELECT SUM(bytes) AS n FROM crawl_log WHERE ts >= ?", (day,), 0),
            },
            "recherche": core.metrics.summary(),
            "systeme": system_metrics(str(s.data_dir), db),
            "services": {"api": "ok", "base_de_donnees": db.dialect, "ia_generative": assistant.generative_available,
                         "index": core.engine.name},
            "signalements_ouverts": q("SELECT COUNT(*) AS n FROM reports WHERE status = 'open'", default=0),
            "dereferencements_ouverts": q("SELECT COUNT(*) AS n FROM removal_requests WHERE status = 'open'", default=0),
        }

    def core_crawler_running() -> bool:
        return bool(getattr(core, "embedded_crawler", False))

    @r.get("/timeseries")
    def timeseries(hours: int = Query(48, ge=1, le=24 * 30), sess: dict = Depends(viewer)):
        now = time.time()
        start = int((now - hours * 3600) // 3600) * 3600
        buckets = {start + i * 3600: {"explorees": 0, "indexees": 0, "erreurs": 0, "recherches": 0, "sans_resultat": 0}
                   for i in range(hours + 1)}
        for row in db.query("SELECT ts, outcome FROM crawl_log WHERE ts >= ?", (start,)):
            h = int(row["ts"] // 3600) * 3600
            b = buckets.get(h)
            if not b:
                continue
            if row["outcome"] not in ("robots", "sitemap", "sitemap-erreur"):
                b["explorees"] += 1
            if row["outcome"] in ("indexed", "updated"):
                b["indexees"] += 1
            if row["outcome"] in ("erreur-reseau", "erreur-http", "exception"):
                b["erreurs"] += 1
        for row in db.query("SELECT hour, searches, zero_results FROM search_stats WHERE hour >= ?", (start,)):
            b = buckets.get(int(row["hour"]))
            if b:
                b["recherches"] += row["searches"]
                b["sans_resultat"] += row["zero_results"]
        return {"heures": [{"t": t, **v} for t, v in sorted(buckets.items())]}

    # ------------------------------------------------------------- robot
    @r.post("/crawler/{action}")
    def crawler_action(action: str, sess: dict = Depends(operator)):
        mapping = {"start": "running", "resume": "running", "pause": "paused", "stop": "stopped"}
        if action not in mapping:
            raise HTTPException(404, "action inconnue")
        set_crawler_state(db, mapping[action])
        audit(db, sess["username"], f"robot-{action}")
        return {"etat": mapping[action]}

    @r.get("/crawler/config")
    def crawler_config(sess: dict = Depends(viewer)):
        cfg = get_setting(db, "crawler.config", {})
        return {"min_delay": cfg.get("min_delay", s.crawl_min_delay), "concurrency": cfg.get("concurrency", s.crawl_concurrency)}

    @r.put("/crawler/config")
    def crawler_config_set(body: CrawlerConfigIn, sess: dict = Depends(operator)):
        cfg = get_setting(db, "crawler.config", {})
        cfg.update({k: v for k, v in body.model_dump().items() if v is not None})
        set_setting(db, "crawler.config", cfg)
        audit(db, sess["username"], "robot-config", cfg)
        return cfg

    @r.post("/seeds")
    def seeds(body: SeedsIn, sess: dict = Depends(operator)):
        crawler = core.make_crawler()
        urls = [u for u in (normalize_url(x) for x in body.urls) if u]
        n = crawler.add_seeds(urls, body.priority)
        audit(db, sess["username"], "graines-ajout", {"urls": urls[:50], "nouvelles": n})
        return {"recues": len(urls), "nouvelles": n}

    @r.get("/domains")
    def domains(limit: int = Query(100, ge=1, le=1000), sess: dict = Depends(viewer)):
        rows = db.query(
            "SELECT d.domain, d.excluded, d.priority, d.crawl_delay, d.robots_status, d.host_rank, "
            "(SELECT COUNT(*) FROM documents x WHERE x.domain = d.domain) AS documents, "
            "(SELECT COUNT(*) FROM frontier f WHERE f.domain = d.domain) AS urls "
            "FROM domains d ORDER BY documents DESC LIMIT ?", (limit,))
        return {"domaines": rows}

    @r.post("/domains/{domain}")
    def domain_update(domain: str, body: DomainIn, sess: dict = Depends(operator)):
        domain = domain.lower()[:300]
        db.execute("INSERT INTO domains(domain, created_at) VALUES (?, ?) ON CONFLICT(domain) DO NOTHING", (domain, time.time()))
        if body.excluded is not None:
            db.execute("UPDATE domains SET excluded = ? WHERE domain = ?", (1 if body.excluded else 0, domain))
            if body.excluded:
                db.execute("UPDATE frontier SET status = 'excluded' WHERE domain = ? AND status IN ('pending','done')", (domain,))
            else:
                db.execute("UPDATE frontier SET status = 'pending', next_fetch_at = 0 WHERE domain = ? AND status = 'excluded'", (domain,))
        if body.priority is not None:
            db.execute("UPDATE domains SET priority = ? WHERE domain = ?", (body.priority, domain))
            db.execute("UPDATE frontier SET priority = ? WHERE domain = ? AND status = 'pending'", (body.priority, domain))
        audit(db, sess["username"], "domaine-maj", {"domaine": domain, **body.model_dump()})
        return {"ok": True}

    @r.post("/domains/{domain}/purge")
    def domain_purge(domain: str, sess: dict = Depends(admin)):
        ids = [row["id"] for row in db.query("SELECT id FROM documents WHERE domain = ?", (domain,))]
        for i in ids:
            core.indexer.remove_doc(i)
        audit(db, sess["username"], "domaine-purge", {"domaine": domain, "documents": len(ids)})
        return {"supprimes": len(ids)}

    @r.post("/reindex")
    def reindex(body: UrlIn, sess: dict = Depends(operator)):
        url = normalize_url(body.url)
        if not url:
            raise HTTPException(422, "URL invalide")
        crawler = core.make_crawler()
        crawler.add_seeds([url], 1.0)
        audit(db, sess["username"], "reindexation", url)
        return {"ok": True, "url": url}

    # ------------------------------------------------------------- classement
    @r.get("/rank/weights")
    def weights(sess: dict = Depends(viewer)):
        return {"actuels": merge_weights(get_setting(db, "rank.weights", {})), "defaut": DEFAULT_WEIGHTS, "description": WEIGHT_DOC}

    @r.put("/rank/weights")
    def weights_set(body: WeightsIn, sess: dict = Depends(admin)):
        clean = {k: float(v) for k, v in body.weights.items() if k in DEFAULT_WEIGHTS and -10 <= float(v) <= 10}
        old = get_setting(db, "rank.weights", {})
        set_setting(db, "rank.weights", clean)
        audit(db, sess["username"], "classement-poids", {"avant": old, "apres": clean})
        return {"actuels": merge_weights(clean)}

    @r.post("/rank/recompute")
    def recompute(sess: dict = Depends(operator)):
        res = compute_authority(db)
        core.lang.refresh(force=True)
        audit(db, sess["username"], "autorite-recalcul", res)
        return res

    @r.post("/rank/evaluate")
    def evaluate(body: EvalIn, sess: dict = Depends(viewer)):
        from ..bench import evaluate as run_eval, load_qrels

        qrels = load_qrels()
        if not qrels:
            raise HTTPException(404, "Aucun jeu de jugements de pertinence (bench/qrels*.json) applicable à cet index.")
        base = run_eval(core.search, qrels, None)
        cand = run_eval(core.search, qrels, body.weights) if body.weights else None
        return {"actuels": base, "candidats": cand}

    @r.get("/explain")
    def explain(q: str = Query(..., max_length=500), sess: dict = Depends(viewer)):
        res = core.search.search(q, per_page=20, explain=True, record=False)
        return res.to_dict()

    # ------------------------------------------------------------- journaux & documents
    @r.get("/logs/crawl")
    def crawl_logs(limit: int = Query(200, ge=1, le=2000), outcome: str | None = None, sess: dict = Depends(viewer)):
        if outcome:
            rows = db.query("SELECT * FROM crawl_log WHERE outcome = ? ORDER BY id DESC LIMIT ?", (outcome, limit))
        else:
            rows = db.query("SELECT * FROM crawl_log ORDER BY id DESC LIMIT ?", (limit,))
        return {"journal": rows}

    @r.get("/logs/audit")
    def audit_logs(limit: int = Query(200, ge=1, le=2000), sess: dict = Depends(admin)):
        return {"journal": db.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))}

    @r.get("/frontier")
    def frontier(status: str = "pending", limit: int = Query(100, ge=1, le=1000), sess: dict = Depends(viewer)):
        return {"urls": db.query("SELECT url, status, priority, depth, next_fetch_at, attempts, last_status, last_error, source "
                                 "FROM frontier WHERE status = ? ORDER BY priority DESC LIMIT ?", (status, limit))}

    @r.get("/documents")
    def documents(q: str = "", limit: int = Query(50, ge=1, le=500), sess: dict = Depends(viewer)):
        rows = db.query("SELECT id, url, domain, title, lang, category, authority, quality, spam_score, crawled_at, word_count "
                        "FROM documents WHERE url LIKE ? ORDER BY crawled_at DESC LIMIT ?", (f"%{q}%", limit))
        return {"documents": rows}

    @r.delete("/documents/{doc_id}")
    def doc_delete(doc_id: int, sess: dict = Depends(operator)):
        row = db.query_one("SELECT url FROM documents WHERE id = ?", (doc_id,))
        if not row:
            raise HTTPException(404)
        core.indexer.remove_doc(doc_id)
        audit(db, sess["username"], "document-suppression", row["url"])
        return {"ok": True}

    # ------------------------------------------------------------- signalements
    @r.get("/reports")
    def reports(status: str = "open", sess: dict = Depends(viewer)):
        return {"signalements": db.query("SELECT * FROM reports WHERE status = ? ORDER BY id DESC LIMIT 500", (status,))}

    @r.post("/reports/{rid}")
    def report_update(rid: int, body: StatusIn, sess: dict = Depends(operator)):
        db.execute("UPDATE reports SET status = ? WHERE id = ?", (body.status, rid))
        audit(db, sess["username"], "signalement-maj", {"id": rid, "statut": body.status})
        return {"ok": True}

    @r.get("/removals")
    def removals(status: str = "open", sess: dict = Depends(operator)):
        return {"demandes": db.query("SELECT * FROM removal_requests WHERE status = ? ORDER BY id DESC LIMIT 500", (status,))}

    @r.post("/removals/{rid}")
    def removal_decide(rid: int, body: RemovalDecisionIn, sess: dict = Depends(admin)):
        row = db.query_one("SELECT * FROM removal_requests WHERE id = ?", (rid,))
        if not row:
            raise HTTPException(404)
        if body.action == "approve":
            core.indexer.remove_url(row["url"])
            db.execute("INSERT INTO url_blocklist(url, reason, created_at) VALUES (?, ?, ?) ON CONFLICT(url) DO NOTHING",
                       (row["url"], f"déréférencement #{rid}", time.time()))
        db.execute("UPDATE removal_requests SET status = ?, resolved_at = ?, resolution = ? WHERE id = ?",
                   ("resolved" if body.action == "approve" else "rejected", time.time(), body.resolution, rid))
        audit(db, sess["username"], f"dereferencement-{body.action}", {"id": rid, "url": row["url"]})
        return {"ok": True}

    # ------------------------------------------------------------- utilisateurs & sauvegardes
    # ------------------------------------------------ moteur pour votre site
    esp_svc = core.espaces

    def _esp_out(e) -> dict:
        return {**e.to_dict(), "documents": esp_svc.documents(e), "recherches_mois": esp_svc.used(e), "mois": month()}

    def _esp_or_404(eid: int):
        e = esp_svc.get(eid)
        if not e:
            raise HTTPException(404, "Espace introuvable.")
        return e

    @r.get("/espaces")
    def espaces(sess: dict = Depends(viewer)):
        esp_svc.flush()
        return {"espaces": [_esp_out(e) for e in esp_svc.list()]}

    @r.post("/espaces", status_code=201)
    def espace_create(body: EspaceIn, sess: dict = Depends(operator)):
        if not body.nom or not body.domaines:
            raise HTTPException(422, "Nom et au moins un domaine sont requis.")
        try:
            e = esp_svc.create(body.nom, body.domaines, body.origines, body.couleur or "#002395", body.quota_mensuel)
        except EspaceInvalide as ex:
            raise HTTPException(422, str(ex)) from ex
        audit(db, sess["username"], "espace-creation", {"id": e.id, "nom": e.nom, "domaines": list(e.domaines)})
        return _esp_out(e)

    @r.put("/espaces/{eid}")
    def espace_update(eid: int, body: EspaceIn, sess: dict = Depends(operator)):
        _esp_or_404(eid)
        try:
            e = esp_svc.update(eid, **body.model_dump())
        except EspaceInvalide as ex:
            raise HTTPException(422, str(ex)) from ex
        audit(db, sess["username"], "espace-maj", {"id": eid, **body.model_dump(exclude_none=True)})
        return _esp_out(e)

    @r.delete("/espaces/{eid}")
    def espace_delete(eid: int, sess: dict = Depends(admin)):
        e = _esp_or_404(eid)
        esp_svc.delete(eid)
        audit(db, sess["username"], "espace-suppression", {"id": eid, "nom": e.nom})
        return {"ok": True}

    @r.get("/espaces/{eid}/usage")
    def espace_usage(eid: int, sess: dict = Depends(viewer)):
        e = _esp_or_404(eid)
        return {"usage": esp_svc.usage(e, 24)}

    @r.post("/espaces/{eid}/explorer")
    def espace_explore(eid: int, sess: dict = Depends(operator)):
        """Met les pages d'accueil des domaines du client en tête de la file du robot."""
        e = _esp_or_404(eid)
        urls = [u for u in (normalize_url(x) for x in seed_urls(e)) if u]
        n = core.make_crawler().add_seeds(urls, 1.0)
        audit(db, sess["username"], "espace-exploration", {"id": eid, "urls": urls})
        return {"recues": len(urls), "nouvelles": n}

    @r.put("/offre/demo")
    def offre_demo(body: DemoIn, sess: dict = Depends(operator)):
        """Choisit l'espace présenté en démonstration sur la page commerciale (None : aucune démonstration)."""
        cle = None
        if body.espace_id is not None:
            cle = _esp_or_404(body.espace_id).cle
        set_setting(db, "offre.demo_cle", cle)
        audit(db, sess["username"], "offre-demo", {"espace_id": body.espace_id})
        return {"demo_cle": cle}

    @r.get("/offre/demo")
    def offre_demo_get(sess: dict = Depends(viewer)):
        return {"demo_cle": get_setting(db, "offre.demo_cle")}

    # ------------------------------------------------ demandes de contact
    @r.get("/contacts")
    def contacts(statut: str = Query("actives", pattern="^(actives|nouvelle|en-cours|traitee|archivee|toutes)$"),
                 sess: dict = Depends(operator)):
        if statut == "toutes":
            rows = db.query("SELECT * FROM demandes_contact ORDER BY created_at DESC LIMIT 500")
        elif statut == "actives":
            rows = db.query("SELECT * FROM demandes_contact WHERE statut IN ('nouvelle','en-cours') "
                            "ORDER BY created_at DESC LIMIT 500")
        else:
            rows = db.query("SELECT * FROM demandes_contact WHERE statut = ? ORDER BY created_at DESC LIMIT 500", (statut,))
        nouvelles = db.scalar("SELECT COUNT(*) AS n FROM demandes_contact WHERE statut = 'nouvelle'", default=0)
        return {"demandes": rows, "nouvelles": nouvelles}

    @r.post("/contacts/{cid}")
    def contact_statut(cid: int, body: ContactStatutIn, sess: dict = Depends(operator)):
        if not db.execute("UPDATE demandes_contact SET statut = ? WHERE id = ?", (body.statut, cid)):
            raise HTTPException(404, "Demande introuvable.")
        audit(db, sess["username"], "contact-statut", {"id": cid, "statut": body.statut})
        return {"ok": True}

    @r.delete("/contacts/{cid}")
    def contact_delete(cid: int, sess: dict = Depends(admin)):
        """Effacement (droit à l'effacement RGPD ou fin de la relation)."""
        if not db.execute("DELETE FROM demandes_contact WHERE id = ?", (cid,)):
            raise HTTPException(404, "Demande introuvable.")
        audit(db, sess["username"], "contact-suppression", {"id": cid})
        return {"ok": True}

    @r.get("/users")
    def users(sess: dict = Depends(admin)):
        return {"utilisateurs": db.query("SELECT id, username, role, created_at, last_login_at, "
                                         "CASE WHEN totp_secret IS NULL THEN 0 ELSE 1 END AS mfa FROM admin_users")}

    @r.post("/users", status_code=201)
    def user_create(body: UserIn, sess: dict = Depends(admin)):
        if db.query_one("SELECT id FROM admin_users WHERE username = ?", (body.username,)):
            raise HTTPException(409, "Utilisateur existant.")
        created = auth.create_admin(db, body.username, body.password, body.role)
        audit(db, sess["username"], "utilisateur-creation", {"username": body.username, "role": body.role})
        return created  # le secret TOTP n'est affiché qu'une seule fois

    @r.delete("/users/{uid}")
    def user_delete(uid: int, sess: dict = Depends(admin)):
        if uid == sess["user_id"]:
            raise HTTPException(400, "Impossible de supprimer son propre compte.")
        db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        db.execute("DELETE FROM admin_users WHERE id = ?", (uid,))
        audit(db, sess["username"], "utilisateur-suppression", uid)
        return {"ok": True}

    @r.post("/backup")
    def backup(sess: dict = Depends(admin)):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        dest = Path(s.data_dir) / "backups" / f"coqoriko-{stamp}.db"
        try:
            db.backup(dest)
        except RuntimeError as e:
            raise HTTPException(501, str(e)) from e
        audit(db, sess["username"], "sauvegarde", str(dest.name))
        return {"fichier": dest.name, "taille_mo": round(dest.stat().st_size / 1e6, 2)}

    @r.get("/backups")
    def backups(sess: dict = Depends(admin)):
        d = Path(s.data_dir) / "backups"
        files = sorted(d.glob("*.db"), reverse=True) if d.exists() else []
        return {"sauvegardes": [{"fichier": f.name, "taille_mo": round(f.stat().st_size / 1e6, 2), "date": f.stat().st_mtime}
                                for f in files[:50]]}

    return r
