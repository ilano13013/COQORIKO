"""Tests de l'API publique et de COQORIKO Console (authentification, MFA, CSRF, rôles, métriques réelles)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coqoriko.api.app import create_app
from coqoriko.shield import auth

PW = "mot-de-passe-de-test-solide"


@pytest.fixture
def client(crawled):
    app = create_app(crawled)
    with TestClient(app) as c:
        c.core = crawled
        yield c


def login(client, username="admin", role="admin"):
    info = auth.create_admin(client.core.db, username, PW, role)
    r = client.post("/api/admin/login", json={"username": username, "password": PW, "totp": auth.totp(info["totp_secret"])})
    assert r.status_code == 200, r.text
    return r.json()["csrf"]


def test_search_endpoint(client):
    r = client.get("/api/search", params={"q": "histoire tour eiffel"})
    assert r.status_code == 200
    data = r.json()
    assert data["results"][0]["url"].endswith("/histoire/tour-eiffel.html")
    assert any(seg["h"] for seg in data["results"][0]["snippet_segments"])
    assert "features" not in data["results"][0]  # l'explication n'est pas publique
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/api/search", params={"q": ""}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "vertical": "evil"}).status_code == 422


def test_suggest_stats_brand(client):
    assert client.get("/api/suggest", params={"q": "ratat"}).json()["suggestions"][0].startswith("ratatouille")
    stats = client.get("/api/stats").json()
    assert stats["documents_indexes"] == client.core.db.scalar("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL")
    assert client.get("/api/brand").json()["name"] == "COQORIKO"


def test_report_removal_submit(client):
    assert client.post("/api/report", json={"url": "https://ex.fr/x", "reason": "spam"}).status_code == 201
    assert client.post("/api/report", json={"url": "https://ex.fr/x", "reason": "inconnu"}).status_code == 422
    assert client.post("/api/removal", json={"url": "https://ex.fr/y", "details": "RGPD"}).status_code == 201
    r = client.post("/api/submit-url", json={"url": "https://www.exemple.fr/page"})
    assert r.status_code == 202 and "ne garantit" in r.json()["message"]
    assert client.post("/api/submit-url", json={"url": "http://127.0.0.1:1/"}).json()["nouvelle"] is False


def test_xss_safe_segments(client):
    r = client.get("/api/search", params={"q": "<script>alert(1)</script> eiffel"})
    assert r.status_code == 200  # aucun HTML n'est renvoyé : segments texte uniquement


def test_admin_requires_auth_mfa_csrf(client):
    assert client.get("/api/admin/metrics").status_code == 401
    info = auth.create_admin(client.core.db, "root", PW, "admin")
    bad = client.post("/api/admin/login", json={"username": "root", "password": PW, "totp": "000000"})
    assert bad.status_code == 401
    nomfa = client.post("/api/admin/login", json={"username": "root", "password": PW})
    assert nomfa.status_code == 401
    ok = client.post("/api/admin/login", json={"username": "root", "password": PW, "totp": auth.totp(info["totp_secret"])})
    assert ok.status_code == 200
    assert "httponly" in ok.headers["set-cookie"].lower() and "samesite=strict" in ok.headers["set-cookie"].lower()
    csrf = ok.json()["csrf"]
    assert client.post("/api/admin/crawler/pause").status_code == 403  # pas de jeton CSRF
    assert client.post("/api/admin/crawler/pause", headers={"X-CSRF-Token": "faux"}).status_code == 403
    assert client.post("/api/admin/crawler/pause", headers={"X-CSRF-Token": csrf}).json()["etat"] == "paused"
    assert client.post("/api/admin/crawler/resume", headers={"X-CSRF-Token": csrf}).json()["etat"] == "running"


def test_lockout_after_failures(client):
    auth.create_admin(client.core.db, "cible", PW, "admin")
    for _ in range(5):
        client.post("/api/admin/login", json={"username": "cible", "password": "mauvais-mot-de-passe", "totp": "1"})
    row = client.core.db.query_one("SELECT locked_until FROM admin_users WHERE username = 'cible'")
    assert row["locked_until"] > 0


def test_metrics_are_real(client):
    csrf = login(client)
    client.get("/api/search", params={"q": "ratatouille"})
    client.get("/api/search", params={"q": "zzzzqqq"})
    m = client.get("/api/admin/metrics").json()
    db = client.core.db
    assert m["index"]["documents"] == db.scalar("SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL")
    assert m["index"]["domaines"] == 2
    assert m["robot"]["frontiere"] == {r["status"]: r["n"] for r in db.query("SELECT status, COUNT(*) AS n FROM frontier GROUP BY status")}
    assert m["recherche"]["recherches_24h"] >= 2 and m["recherche"]["sans_resultat_24h"] >= 1
    assert m["recherche"]["p95_ms"] is not None
    ts = client.get("/api/admin/timeseries", params={"hours": 2}).json()["heures"]
    assert sum(h["explorees"] for h in ts) > 0
    assert client.get("/api/admin/explain", params={"q": "tour eiffel"}).json()["results"][0]["features"]["bm25"] > 0


def test_roles_and_admin_actions(client):
    viewer_csrf = login(client, "lecteur", "viewer")
    assert client.post("/api/admin/crawler/stop", headers={"X-CSRF-Token": viewer_csrf}).status_code == 403
    client.cookies.clear()
    csrf = login(client, "chef", "admin")
    h = {"X-CSRF-Token": csrf}
    r = client.put("/api/admin/rank/weights", json={"weights": {"authority": 0.5, "inconnu": 3}}, headers=h)
    assert r.json()["actuels"]["authority"] == 0.5 and "inconnu" not in r.json()["actuels"]
    assert client.post("/api/admin/rank/recompute", headers=h).json()["documents"] > 0
    assert client.post("/api/admin/seeds", json={"urls": ["https://www.exemple.fr/"]}, headers=h).json()["nouvelles"] == 1
    assert client.post("/api/admin/domains/www.exemple.fr", json={"excluded": True}, headers=h).status_code == 200
    # déréférencement : approbation → retrait de l'index + liste de blocage
    url = client.core.db.query_one("SELECT url FROM documents WHERE url LIKE '%photosynthese%'")["url"]
    client.post("/api/removal", json={"url": url, "details": "test"})
    rid = client.core.db.scalar("SELECT MAX(id) AS m FROM removal_requests")
    assert client.post(f"/api/admin/removals/{rid}", json={"action": "approve"}, headers=h).status_code == 200
    assert url not in [x["url"] for x in client.get("/api/search", params={"q": "photosynthese"}).json()["results"]]
    assert client.get("/api/admin/logs/audit").json()["journal"][0]["action"].startswith("dereferencement")
    created = client.post("/api/admin/users", json={"username": "ops", "password": PW, "role": "operator"}, headers=h).json()
    assert created["totp_secret"]
    b = client.post("/api/admin/backup", headers=h)
    if client.core.db.dialect == "sqlite":
        assert b.status_code == 200 and b.json()["taille_mo"] > 0


def test_ai_extractive(client):
    r = client.post("/api/ai/ask", json={"question": "Quelle est la différence entre voiture hybride et électrique ?"})
    data = r.json()
    assert data["mode"] == "extractif"
    srcs = {s["n"]: s for s in data["sources"]}
    assert data["answer"]
    contents = " ".join(d["content"] for d in client.core.db.query("SELECT content FROM documents"))
    norm = " ".join(contents.split())
    for part in data["answer"]:
        assert all(c in srcs for c in part["citations"])
        assert part["text"].rstrip(".")[:50] in norm  # aucun texte inventé : extrait verbatim
    empty = client.post("/api/ai/ask", json={"question": "xyzzy plugh"}).json()
    assert empty["answer"] == [] and "Aucune source" in empty["message"]


def test_rate_limit(crawled):
    crawled.settings.rate_limit_per_min = 20
    app = create_app(crawled)
    with TestClient(app) as c:
        codes = [c.get("/api/suggest", params={"q": "a"}).status_code for _ in range(40)]
    crawled.settings.rate_limit_per_min = 120
    assert 429 in codes


def test_search_cache_hit_and_invalidation(crawled):
    s = crawled.search
    a = s.search("recette ratatouille", record=False)
    b = s.search("recette ratatouille", record=False)
    assert [r["url"] for r in a.results] == [r["url"] for r in b.results]
    assert len(s._cache) >= 1
    s.clear_cache()
    assert len(s._cache) == 0
