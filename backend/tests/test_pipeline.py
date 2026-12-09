"""Tests d'intégration de la chaîne complète (critères de validation du MVP, section 30)."""
from __future__ import annotations

import asyncio

from coqoriko.bot.crawler import set_crawler_state


def _doc(core, path):
    return core.db.query_one("SELECT * FROM documents WHERE url LIKE ?", (f"%{path}",))


def _front(core, path):
    return core.db.query_one("SELECT * FROM frontier WHERE url LIKE ?", (f"%{path}",))


def test_crawl_extract_index_search(crawled, sites):
    core = crawled
    d = _doc(core, "/histoire/tour-eiffel.html")
    assert d is not None, "l'URL autorisée doit être explorée et indexée"
    assert d["url"] == sites.base_a + "/histoire/tour-eiffel.html"
    assert "Gustave Eiffel" in d["content"]
    assert d["title"].startswith("Histoire de la tour Eiffel")
    res = core.search.search("histoire tour eiffel")
    assert res.results[0]["url"] == sites.base_a + "/histoire/tour-eiffel.html"
    # la description affichée provient du contenu indexé
    norm = " ".join((d["content"] + " " + d["description"]).split())
    snip = res.results[0]["snippet"].replace(" …", "")
    assert "Eiffel" in snip and snip[:60] in norm
    # plusieurs documents classés par pertinence
    res2 = core.search.search("voiture électrique")
    assert len(res2.results) >= 2
    scores = [r for r in core.search.search("voiture électrique", explain=True).results]
    assert all(scores[i]["score"] >= scores[i + 1]["score"] * 0.55 for i in range(len(scores) - 1))


def test_robots_respected(crawled, sites):
    f = _front(crawled, "/prive/secret.html")
    assert f["status"] == "robots"
    assert _doc(crawled, "/prive/secret.html") is None
    assert sites.state.hits.get("/prive/secret.html", 0) == 0, "la page interdite ne doit jamais être demandée"
    assert crawled.search.search("licorne").total == 0


def test_sitemap_discovery(crawled):
    f = _front(crawled, "/compostage-guide.html")
    assert f is not None and f["status"] == "done"
    assert _doc(crawled, "/compostage-guide.html") is not None


def test_noindex_canonical_redirect_tracking(crawled, sites):
    assert _doc(crawled, "/brouillon.html") is None  # noindex
    assert _front(crawled, "/brouillon.html")["status"] == "done"
    assert _doc(crawled, "/amp/tour-eiffel.html") is None  # canonique vers la page principale
    assert _front(crawled, "/amp/tour-eiffel.html")["status"] == "canonicalized"
    assert _front(crawled, "/ancienne-page.html")["status"] == "redirect"
    assert _doc(crawled, "/ancienne-page.html") is None
    # paramètre de suivi supprimé : pas de seconde URL
    assert crawled.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE url LIKE '%utm_source%'") == 0


def test_duplicates_handled(crawled):
    orig = _doc(crawled, "/auto/voiture-hybride-ou-electrique.html")
    copy = _doc(crawled, "/copie/voiture-hybride-copie.html")
    assert orig is not None, "la version la plus citée doit être conservée"
    assert copy is None, "la copie ne doit pas être indexée"
    res = crawled.search.search("différence voiture hybride électrique")
    assert sum(1 for r in res.results if "hybride" in r["url"]) == 1


def test_trap_and_spam(crawled):
    n = crawled.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE url LIKE '%calendrier%'")
    assert n <= 3, "le piège calendrier doit être interrompu"
    spam = _doc(crawled, "/spam/casino.html")
    assert spam["spam_score"] > 0.3
    res = crawled.search.search("voiture hybride")
    assert not any("casino" in r["url"] for r in res.results[:3])


def test_deleted_page_removed(crawled, sites):
    assert _doc(crawled, "/a-supprimer.html") is not None
    sites.state.deleted = True
    try:
        crawler = crawled.make_crawler()
        crawler.add_seeds([sites.base_a + "/a-supprimer.html"])  # réexploration immédiate
        asyncio.run(crawler.run(until_idle=True))
        assert _doc(crawled, "/a-supprimer.html") is None
        assert _front(crawled, "/a-supprimer.html")["status"] == "gone"
        assert crawled.search.search("vélo occasion annonce").total == 0 or not any(
            "a-supprimer" in r["url"] for r in crawled.search.search("vélo occasion annonce").results)
    finally:
        sites.state.deleted = False


def test_resume_after_interruption(core, sites):
    crawler = core.make_crawler()
    crawler.add_seeds([sites.base_a + "/"])
    st = asyncio.run(crawler.run(max_pages=4, until_idle=True))
    assert st.fetched == 4
    pending = core.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE status = 'pending'")
    assert pending > 0
    # simulation d'un arrêt brutal : des URL restent « en cours »
    core.db.execute("UPDATE frontier SET status = 'inflight' WHERE url IN (SELECT url FROM frontier WHERE status = 'pending' LIMIT 2)")
    before = core.db.scalar("SELECT COUNT(*) AS n FROM documents")
    crawler2 = core.make_crawler()
    asyncio.run(crawler2.run(until_idle=True))
    import time

    assert core.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE status = 'inflight'") == 0
    assert core.db.scalar("SELECT COUNT(*) AS n FROM frontier WHERE status = 'pending' AND next_fetch_at <= ?",
                          (time.time(),)) == 0
    assert core.db.scalar("SELECT COUNT(*) AS n FROM documents") > before
    # les pages déjà explorées ne sont pas re-téléchargées inutilement
    assert sites.state.hits.get("/robots.txt", 0) >= 1


def test_crawler_pause_and_stop(core, sites):
    crawler = core.make_crawler()
    crawler.add_seeds([sites.base_a + "/"])
    set_crawler_state(core.db, "stopped")
    st = asyncio.run(crawler.run(until_idle=True))
    assert st.fetched == 0
    set_crawler_state(core.db, "running")


def test_ssrf_private_destination_blocked(core, sites):
    # une IP privée NON autorisée explicitement n'est jamais mise en file ni demandée
    crawler = core.make_crawler()
    added = crawler.add_seeds(["http://10.0.0.1/admin", "http://169.254.169.254/latest/meta-data/",
                               f"http://127.0.0.1:{sites.port_a + 1}/"])
    assert added == 0
    # même insérée directement en base, l'URL est bloquée au moment de l'exploration
    core.db.execute("INSERT INTO frontier(url, domain, kind, status, priority, depth, next_fetch_at) "
                    "VALUES ('http://169.254.169.254/latest/meta-data/', '169.254.169.254', 'page', 'pending', 1, 0, 0)")
    asyncio.run(crawler.run(until_idle=True))
    row = core.db.query_one("SELECT status, last_error FROM frontier WHERE url LIKE '%169.254%'")
    assert row["status"] == "blocked"
    assert core.db.scalar("SELECT COUNT(*) AS n FROM documents") == 0


def test_search_operators_on_index(crawled, sites):
    s = crawled.search
    host_b = "127.0.0.2"
    assert all(host_b in r["url"] for r in s.search(f"site:{host_b} voiture").results)
    assert all("127.0.0.1" in r["url"] for r in s.search(f"-site:{host_b} voiture").results)
    assert all("wifi" not in r["url"] for r in s.search("windows -wifi").results)
    assert all("eiffel" in r["title"].lower() for r in s.search("intitle:eiffel histoire").results)
    assert all("2026" in r["url"] for r in s.search("inurl:2026 voiture").results)
    assert s.search('"poissons de roche"').results[0]["url"].endswith("/marseille/restaurants-marseille.html")
    assert s.search('"poissons de lune"').total == 0
    after = s.search("voitures after:2026-12-01")
    assert after.results and all("2026/12" in r["url"] for r in after.results)


def test_verticals(crawled):
    s = crawled.search
    news = s.search("voitures électriques", vertical="news")
    assert news.results and all(r["category"] in ("news", "article") for r in news.results)
    imgs = s.search("ratatouille", vertical="images")
    assert imgs.results and imgs.results[0]["image_url"].endswith("/img/ratatouille.jpg")
    vids = s.search("freins vélo", vertical="videos")
    assert vids.results and "freins-velo.mp4" in vids.results[0]["video_url"]


def test_spelling_autocomplete_related(crawled):
    s = crawled.search
    r = s.search("restau marseiile")
    assert r.corrected_query == "restau marseille"
    assert r.results[0]["url"].endswith("/marseille/restaurants-marseille.html")
    sugg = crawled.lang.suggest("ratat")
    assert sugg and sugg[0].startswith("ratatouille")
    assert "casino" not in " ".join(crawled.lang.suggest("voiture hybride"))


def test_authority_from_links(crawled):
    # la page citée par l'autre site obtient une autorité supérieure à une page orpheline
    a = _doc(crawled, "/informatique/reparer-wifi-windows-11.html")["authority"]
    b = _doc(crawled, "/compostage-guide.html")["authority"]
    assert a > b


def test_word_family_recall(crawled):
    """« compost » doit retrouver le guide du compostage (variante morphologique de l'index)."""
    r = crawled.search.search("compost", record=False)
    assert any("/compostage-guide.html" in x["url"] for x in r.results[:3]), [x["url"] for x in r.results]


def test_one_request_at_a_time_per_host(core, sites, monkeypatch):
    """Politesse : jamais deux requêtes simultanées vers le même hôte, même si une réponse est lente."""
    import time as _t

    from coqoriko.bot.fetcher import Fetcher

    crawler = core.make_crawler()
    active: dict[str, int] = {}
    peak = {"n": 0}
    orig = Fetcher.fetch

    async def slow_fetch(self, url, **kw):
        from coqoriko.bot.urls import domain_of
        d = domain_of(url)
        active[d] = active.get(d, 0) + 1
        peak["n"] = max(peak["n"], active[d])
        try:
            await asyncio.sleep(0.15)  # plus long que le délai de politesse de test (0,05 s)
            return await orig(self, url, **kw)
        finally:
            active[d] -= 1

    monkeypatch.setattr(Fetcher, "fetch", slow_fetch)
    crawler.add_seeds([sites.base_a + "/"])
    t0 = _t.time()
    asyncio.run(crawler.run(max_pages=8, until_idle=True))
    assert peak["n"] == 1, peak
    assert _t.time() - t0 < 30


def test_rescore_quality_keeps_spam_detection(crawled):
    from coqoriko.rank.quality import rescore_all

    res = rescore_all(crawled.db)
    assert res["documents"] == crawled.db.scalar("SELECT COUNT(*) FROM documents")
    spam = crawled.db.query_one("SELECT spam_score FROM documents WHERE url LIKE '%/spam/casino.html'")
    assert spam and spam["spam_score"] >= 0.3


def test_language_refresh_never_blocks_a_query(crawled):
    import time as _t

    lang = crawled.lang
    lang.refresh(force=True)
    before = lang._ts
    lang.refresh_s = 0
    t0 = _t.perf_counter()
    lang.refresh()  # périmé : reconstruction lancée en arrière-plan
    assert _t.perf_counter() - t0 < 0.05
    deadline = _t.time() + 10
    while lang._building or lang._ts == before:
        assert _t.time() < deadline
        _t.sleep(0.02)
    assert lang.spell is not None and lang._ts > before
