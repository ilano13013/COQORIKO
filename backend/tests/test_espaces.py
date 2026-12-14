"""« Moteur pour votre site » : espaces clients, recherche limitée à leurs domaines, widget, quotas."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coqoriko.api.app import create_app
from coqoriko.espaces import (EspaceInvalide, domain_sql, host_matches, normalize_host, normalize_origin,
                              seed_urls)

from .test_api import login

Q = "voiture electrique"


def _host(base: str) -> str:
    return base.split("://", 1)[1]


def test_normalisation_et_correspondance(core):
    assert normalize_host("https://www.Mairie-Exemple.fr/accueil?x=1") == "mairie-exemple.fr"
    assert normalize_host("mairie-exemple.fr") == "mairie-exemple.fr"
    assert normalize_host("préfecture.fr") == "xn--prfecture-c4a.fr"
    for bad in ("", "pas un domaine", "localhost", "https://", "exemple..fr", "a.fr:99999"):
        with pytest.raises(EspaceInvalide):
            normalize_host(bad)
    assert normalize_origin("https://www.mairie.fr/page") == "https://www.mairie.fr"
    with pytest.raises(EspaceInvalide):
        normalize_origin("javascript:alert(1)")

    hosts = ("mairie.fr",)
    cases = {"mairie.fr": True, "www.mairie.fr": True, "agenda.mairie.fr": True, "mairie.fr:8443": True,
             "autremairie.fr": False, "mairie.fr.pirate.com": False, "mairie.free.fr": False}
    for dom, expected in cases.items():
        assert host_matches(dom, hosts) is expected, dom
    # la condition SQL donne exactement le même résultat que host_matches
    cond, params = domain_sql(hosts, "d")
    for dom, expected in cases.items():
        got = core.db.query(f"SELECT 1 AS x FROM (SELECT ? AS d) t WHERE {cond}", (dom, *params))
        assert bool(got) is expected, dom


def test_recherche_limitee_aux_domaines(crawled, sites):
    host_a, host_b = _host(sites.base_a), _host(sites.base_b)
    tout = crawled.search.search(Q)
    assert {r["domain"] for r in tout.results} >= {host_a, host_b}  # la requête trouve les deux sites

    seul_a = crawled.search.search(Q, restrict=(host_a,))
    assert seul_a.results and {r["domain"] for r in seul_a.results} == {host_a}
    seul_b = crawled.search.search(Q, restrict=(host_b,))
    assert seul_b.results and {r["domain"] for r in seul_b.results} == {host_b}
    # « site: » ne permet pas de sortir de l'espace
    assert crawled.search.search(f"{Q} site:{host_b}", restrict=(host_a,)).total == 0
    assert crawled.search.search(f"site:{host_b}", restrict=(host_a,)).total == 0
    assert crawled.search.search(f"site:{host_a}", restrict=(host_a,)).total > 0
    # le filtre est appliqué avant la limite par terme : un petit site n'est pas évincé par le reste du web
    term = "voiture"
    assert all(crawled.db.query_one("SELECT domain FROM documents WHERE id = ?", (i,))["domain"] == host_b
               for i in crawled.engine.candidates([term], per_term_limit=2, domains=(host_b,)))
    assert crawled.engine.candidates([term], per_term_limit=2, domains=(host_b,))


def test_api_site_widget_cors_quota(crawled, sites):
    host_a = _host(sites.base_a)
    esp = crawled.espaces.create("Mairie de Test", [sites.base_a], ["https://www.mairie-test.fr"], "#EF3340", 3)
    assert esp.domaines == (host_a,) and esp.cle.startswith("cq_")
    with TestClient(create_app(crawled)) as c:
        cfg = c.get(f"/api/site/{esp.cle}/config")
        assert cfg.status_code == 200 and cfg.json() == {"nom": "Mairie de Test", "couleur": "#ef3340", "domaines": [host_a]}
        assert c.get("/api/site/cq_inconnuinconnuinconnu/config").status_code == 404
        assert c.get("/api/site/pas-une-cle/search", params={"q": "x"}).status_code == 404

        ok = c.get(f"/api/site/{esp.cle}/search", params={"q": Q}, headers={"Origin": "https://www.mairie-test.fr"})
        assert ok.status_code == 200, ok.text
        assert ok.headers["access-control-allow-origin"] == "https://www.mairie-test.fr"
        body = ok.json()
        assert body["results"] and {r["domain"] for r in body["results"]} == {host_a}
        assert set(body["results"][0]) == {"url", "domain", "title", "title_segments", "snippet", "snippet_segments", "date"}

        refus = c.get(f"/api/site/{esp.cle}/search", params={"q": Q}, headers={"Origin": "https://pirate.example"})
        assert refus.status_code == 403 and "pirate.example" in refus.json()["detail"]
        pre = c.options(f"/api/site/{esp.cle}/search", headers={"Origin": "https://www.mairie-test.fr"})
        assert pre.status_code == 204 and pre.headers["access-control-allow-methods"] == "GET"

        assert c.get(f"/api/site/{esp.cle}/search", params={"q": Q}).status_code == 200  # sans Origin : API
        assert c.get(f"/api/site/{esp.cle}/search", params={"q": Q}).status_code == 200
        # quota de 3 recherches atteint (le refus 403 n'est pas compté)
        quota = c.get(f"/api/site/{esp.cle}/search", params={"q": Q})
        assert quota.status_code == 429
        crawled.espaces.flush()
        assert crawled.espaces.used(esp) == 3
        assert crawled.espaces.usage(esp)[0]["recherches"] == 3

        crawled.espaces.update(esp.id, actif=False)
        assert c.get(f"/api/site/{esp.cle}/search", params={"q": Q}).status_code == 404


def test_console_espaces(crawled, sites):
    app = create_app(crawled)
    with TestClient(app) as c:
        c.core = crawled
        csrf = login(c)
        h = {"X-CSRF-Token": csrf}
        assert c.post("/api/admin/espaces", json={"nom": "X", "domaines": ["pas un domaine"]}, headers=h).status_code == 422
        r = c.post("/api/admin/espaces", json={"nom": "Ville de B", "domaines": [sites.base_b]}, headers=h)
        assert r.status_code == 201, r.text
        e = r.json()
        assert e["documents"] > 0 and e["recherches_mois"] == 0
        assert e["origines"] == [f"https://{_host(sites.base_b)}", f"https://www.{_host(sites.base_b)}"]
        assert c.get(f"/api/site/{e['cle']}/search", params={"q": Q}).status_code == 200
        lst = c.get("/api/admin/espaces").json()["espaces"]
        assert lst[0]["recherches_mois"] == 1

        r2 = c.put(f"/api/admin/espaces/{e['id']}", json={"nouvelle_cle": True, "quota_mensuel": 500}, headers=h).json()
        assert r2["cle"] != e["cle"] and r2["quota_mensuel"] == 500
        assert c.get(f"/api/site/{e['cle']}/config").status_code == 404  # l'ancienne clé ne fonctionne plus
        assert c.post(f"/api/admin/espaces/{e['id']}/explorer", headers=h).json()["recues"] == 1
        assert c.get(f"/api/admin/espaces/{e['id']}/usage").json()["usage"][0]["recherches"] == 1
        assert c.delete(f"/api/admin/espaces/{e['id']}", headers=h).json() == {"ok": True}
        assert c.get("/api/admin/espaces").json()["espaces"] == []
        assert c.post("/api/admin/espaces", json={"nom": "Y", "domaines": ["y.fr"]}).status_code == 403  # sans CSRF


def test_seed_urls(core):
    esp = core.espaces.create("Mairie", ["mairie.fr", "agenda.ville.fr"])
    assert seed_urls(esp) == ["https://mairie.fr/", "https://www.mairie.fr/", "https://agenda.ville.fr/"]


def test_page_commerciale_contact_et_demo(crawled, sites):
    app = create_app(crawled)
    with TestClient(app) as c:
        c.core = crawled
        assert c.get("/api/offre").json() == {"demo": None}
        ok = {"nom": "Camille Martin", "organisation": "Mairie de Test", "email": "c.martin@mairie-test.fr",
              "site": "www.mairie-test.fr", "formule": "Pro", "message": "Bonjour", "consentement": True}
        assert c.post("/api/contact", json=ok).status_code == 201
        assert c.post("/api/contact", json={**ok, "consentement": False}).status_code == 422
        assert c.post("/api/contact", json={**ok, "email": "pas-une-adresse"}).status_code == 422
        assert c.post("/api/contact", json={**ok, "nom": "x"}).status_code == 422
        # champ piège rempli (robot) : même réponse, rien d'enregistré
        assert c.post("/api/contact", json={**ok, "site_web": "http://spam.example"}).status_code == 201
        assert crawled.db.scalar("SELECT COUNT(*) AS n FROM demandes_contact", default=0) == 1

        assert c.get("/api/admin/contacts").status_code == 401
        csrf = login(c)
        h = {"X-CSRF-Token": csrf}
        d = c.get("/api/admin/contacts").json()
        assert d["nouvelles"] == 1 and d["demandes"][0]["organisation"] == "Mairie de Test"
        cid = d["demandes"][0]["id"]
        assert c.post(f"/api/admin/contacts/{cid}", json={"statut": "traitee"}, headers=h).status_code == 200
        assert c.get("/api/admin/contacts").json()["demandes"] == []  # plus « à traiter »
        assert len(c.get("/api/admin/contacts", params={"statut": "traitee"}).json()["demandes"]) == 1
        assert c.post(f"/api/admin/contacts/{cid}", json={"statut": "n'importe"}, headers=h).status_code == 422
        assert c.delete(f"/api/admin/contacts/{cid}", headers=h).status_code == 200
        assert crawled.db.scalar("SELECT COUNT(*) AS n FROM demandes_contact", default=0) == 0

        esp = crawled.espaces.create("Démo", [sites.base_a])
        assert c.put("/api/admin/offre/demo", json={"espace_id": esp.id}, headers=h).json()["demo_cle"] == esp.cle
        assert c.get("/api/offre").json()["demo"] == {"cle": esp.cle, "nom": "Démo", "domaines": [esp.domaines[0]]}
        crawled.espaces.update(esp.id, actif=False)
        assert c.get("/api/offre").json() == {"demo": None}  # espace désactivé : plus de démonstration
        assert c.put("/api/admin/offre/demo", json={"espace_id": None}, headers=h).json()["demo_cle"] is None
        assert c.put("/api/admin/offre/demo", json={"espace_id": 9999}, headers=h).status_code == 404


def test_contact_purge_apres_trois_ans(crawled):
    import time

    crawled.db.execute("INSERT INTO demandes_contact(created_at, nom, organisation, email) VALUES (?, 'A', 'B', 'a@b.fr')",
                       (time.time() - 4 * 365 * 86400,))
    with TestClient(create_app(crawled)) as c:
        assert c.post("/api/contact", json={"nom": "Nouveau", "organisation": "Org", "email": "n@org.fr",
                                            "consentement": True}).status_code == 201
    assert [r["nom"] for r in crawled.db.query("SELECT nom FROM demandes_contact")] == ["Nouveau"]
