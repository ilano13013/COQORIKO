"""Essai : fermer la fenêtre puis relancer reprend les imports au lieu de tout recommencer."""
from __future__ import annotations

import time

from coqoriko import cli
from coqoriko.sources import cc_import


def test_relance_reprend_les_imports(core, monkeypatch):
    appels: list[str] = []

    async def faux_site(core_, host, pages, *a, **k):
        appels.append(host)
        if host == "panne.fr":
            raise RuntimeError("réseau coupé")
        return {"indexees": 5}

    fineweb: list[int] = []
    monkeypatch.setattr(cc_import, "import_site", faux_site)
    monkeypatch.setattr(cli, "_import_fineweb", lambda c, n, since: fineweb.append(n))
    sites = ["https://a.fr/", "https://b.fr/", "https://panne.fr/"]

    cli._essai_imports(core, sites, 600, 1000)
    assert sorted(appels) == ["a.fr", "b.fr", "panne.fr"] and fineweb == [1000]

    # 300 pages FineWeb indexées avant la fermeture de la fenêtre
    core.db.executemany(
        "INSERT INTO frontier(url, domain, status, source, priority, depth, next_fetch_at, discovered_at, kind) "
        "VALUES (?, ?, 'done', 'fineweb-2', 0.8, 1, ?, ?, 'page')",
        [(f"https://site{i}.fr/p", f"site{i}.fr", time.time(), time.time()) for i in range(300)])
    appels.clear()
    cli._essai_imports(core, sites, 600, 1000)
    assert appels == ["panne.fr"]  # seul le site en échec est repris
    assert fineweb == [1000, 700]  # FineWeb complète jusqu'à l'objectif au lieu d'ajouter 1000 pages

    # objectif plus élevé (grand index après un petit essai) : les sites sont repris
    appels.clear()
    cli._essai_imports(core, sites, 1200, 300)
    assert sorted(appels) == ["a.fr", "b.fr", "panne.fr"] and fineweb == [1000, 700]


def test_sites_deja_remplis_reconnus_sans_memoire(core, monkeypatch):
    appels: list[str] = []

    async def faux_site(core_, host, pages, *a, **k):
        appels.append(host)
        return {"indexees": 1}

    monkeypatch.setattr(cc_import, "import_site", faux_site)
    now = time.time()
    core.db.executemany(
        "INSERT INTO frontier(url, domain, status, source, priority, depth, next_fetch_at, discovered_at, kind) "
        "VALUES (?, 'plein.fr', 'done', 'plein.fr', 0.8, 1, ?, ?, 'page')",
        [(f"https://plein.fr/{i}", now, now) for i in range(95)])
    cli._import_cc(core, ["plein.fr", "vide.fr"], 100, None, "fra", False, reprise=True)
    assert appels == ["vide.fr"]
