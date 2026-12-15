"""Sites populaires (graphe des liens Common Crawl) et pages signalées manquantes explorées aussitôt."""
from __future__ import annotations

import asyncio
import calendar
import gzip

from fastapi.testclient import TestClient

from coqoriko.api.app import create_app
from coqoriko.sources import populaires as P
from coqoriko.sources.cc_import import import_homepages
from coqoriko.sources.commoncrawl import CommonCrawl


def test_noms_des_graphes():
    dec = calendar.timegm((2026, 12, 15, 0, 0, 0))
    c = P.graph_candidates(dec)
    assert c[:3] == ["cc-main-2026-oct-nov-dec", "cc-main-2026-sep-oct-nov", "cc-main-2026-aug-sep-oct"]
    assert "cc-main-2025-26-dec-jan-feb" in c and "cc-main-2025-26-nov-dec-jan" in c


def test_hotes_utiles_et_classement():
    for h in ("outlook.live.com", "www.leboncoin.fr", "mistral.ai", "www.impots.gouv.fr", "maps.google.com"):
        assert P.is_useful(h), h
    for h in ("fonts.googleapis.com", "www.googletagmanager.com", "cdn.exemple.fr", "static2.exemple.fr", "bit.ly",
              "eur03.safelinks.protection.outlook.com", "d123456.cloudfront.net", "moi.github.io", "wa.me"):
        assert not P.is_useful(h), h

    rows = ["#harmonicc_pos\t#harmonicc_val\t#pr_pos\t#pr_val\t#host_rev"] + [
        f"{i}\t1.0\t{i}\t0.1\t{rev}" for i, rev in enumerate(
            ["com.googleapis.fonts", "com.live.outlook", "fr.leboncoin.www", "fr.leboncoin", "ai.mistral",
             "fr.gouv.impots.www", "com.exemple.cdn", "fr.laposte.www"], 1)]
    blob = gzip.compress(("\n".join(rows) + "\n").encode())

    def fetch(url, start, end):
        if start is None:
            return blob
        return blob[start:(end + 1) if end is not None else None]

    cc = CommonCrawl(fetch=fetch)
    assert P.top_hosts(cc, 10, graph="g", say=lambda m: None) == [
        "outlook.live.com", "www.leboncoin.fr", "mistral.ai", "www.impots.gouv.fr", "www.laposte.fr"]
    assert P.top_hosts(cc, 2, graph="g", tld="fr", say=lambda m: None) == ["www.leboncoin.fr", "www.impots.gouv.fr"]


def test_pages_d_accueil_seulement(core, sites):
    out = asyncio.run(import_homepages(core, [sites.base_a + "/", sites.base_b + "/"], say=lambda m: None))
    assert out["indexees"] == 2
    rows = core.db.query("SELECT url FROM documents")
    assert sorted(r["url"] for r in rows) == sorted([sites.base_a + "/", sites.base_b + "/"])
    # relance : rien n'est redemandé
    assert asyncio.run(import_homepages(core, [sites.base_a + "/"], say=lambda m: None))["indexees"] == 0


def test_page_manquante_explorée_aussitôt(core, sites):
    core.settings.feedback_enabled = True
    host_a, host_b = sites.base_a.split("://")[1], sites.base_b.split("://")[1]
    core.settings.crawl_only_domains = (host_a,)  # comme l'essai : le robot est limité aux sites de la liste
    try:
        with TestClient(create_app(core), client=("127.0.0.1", 50000)) as c:
            r = c.post("/api/feedback", json={"q": "voiture", "url": sites.base_b + "/auto/voiture.html", "kind": "missing"})
            assert r.status_code == 201 and r.json()["exploration"] is True
        assert host_b in core.settings.crawl_only_domains
        from coqoriko.settings_store import get_setting

        assert get_setting(core.db, "essai.domaines_signales") == [host_b]
        pend = {r["url"]: r["priority"] for r in core.db.query("SELECT url, priority FROM frontier WHERE status = 'pending'")}
        assert pend == {sites.base_b + "/auto/voiture.html": 1.0, sites.base_b + "/": 1.0}
    finally:
        core.settings.feedback_enabled = False
        core.settings.crawl_only_domains = ()
