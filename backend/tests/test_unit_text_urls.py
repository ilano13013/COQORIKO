from coqoriko.bot.urls import normalize_url, registrable_domain, trap_reason
from coqoriko.text import analyze, detect_language, fold, stem


def test_fold_and_stem():
    assert fold("Électricité Œuvre") == "electricite oeuvre"
    assert stem("voitures") == "voiture"
    assert stem("journaux") == "journal"
    assert stem("chateaux") == "chateau"
    assert stem("bus") == "bus"
    assert stem("companies") == "company"


def test_analyze_elisions_and_stopwords():
    assert analyze("L'histoire de la tour Eiffel") == ["histoire", "tour", "eiffel"]
    assert analyze("qu'il soit") == ["il", "soit"] or "soit" in analyze("qu'il soit")


def test_detect_language():
    assert detect_language("Le chat est sur le toit et il regarde les oiseaux dans le jardin") == "fr"
    assert detect_language("The cat is on the roof and it is watching the birds in the garden") == "en"


def test_normalize_url():
    assert normalize_url("HTTP://Example.COM:80/a/./b/../c?utm_source=x&b=2&a=1#frag") == "http://example.com/a/c?a=1&b=2"
    assert normalize_url("/x y", "https://ex.fr/dir/page") == "https://ex.fr/x%20y"
    assert normalize_url("javascript:alert(1)") is None
    assert normalize_url("ftp://ex.fr/") is None
    assert normalize_url("https://exemple.fr/p;jsessionid=ABC?PHPSESSID=1") == "https://exemple.fr/p"
    assert normalize_url("https://bücher.de/") == "https://xn--bcher-kva.de/"


def test_registrable_domain():
    assert registrable_domain("www.service-public.fr") == "service-public.fr"
    assert registrable_domain("www.bbc.co.uk") == "bbc.co.uk"
    assert registrable_domain("a.b.gouv.fr") == "b.gouv.fr"


def test_traps():
    assert trap_reason("https://ex.fr/a/a/a/b") == "segments-repetes"
    assert trap_reason("https://ex.fr/calendrier?annee=2999") == "calendrier-infini"
    assert trap_reason("https://ex.fr/" + "/".join(f"s{i}" for i in range(20))) == "chemin-trop-profond"
    assert trap_reason("https://ex.fr/article/2025/03/titre") is None


def _statuses(db):
    return {r["status"]: r["n"] for r in db.query("SELECT status, COUNT(*) AS n FROM frontier WHERE kind = 'page' GROUP BY status")}


def test_domain_cap_holds_within_one_batch(core, sites):
    """Un sitemap énorme ne doit pas dépasser le plafond de pages par domaine (bug corrigé) ; l'excédent est
    gardé en réserve, dans la limite de 4 fois le plafond."""
    core.settings.crawl_max_pages_per_domain = 10
    c = core.make_crawler()
    c._load_domain_state()
    c.add_urls([(f"{sites.base_a}/p{i}.html", 0.5, 1, "sitemap", "page") for i in range(100)])
    assert _statuses(core.db) == {"pending": 10, "waiting": 30}


def test_domain_cap_counts_only_new_urls_and_useful_pages(core, sites):
    """Les liens répétés (menus) ne consomment pas le plafond ; une URL refusée par robots.txt ou redirigée
    rend sa place à la meilleure URL en réserve (bug : « 25 pages par site » donnait 8 à 12 pages)."""
    core.settings.crawl_max_pages_per_domain = 5
    c = core.make_crawler()
    c._load_domain_state()
    menu = [(f"{sites.base_a}/m{i}.html", 0.2, 1, "lien", "page") for i in range(3)]
    assert c.add_urls(menu) == 3
    assert c.add_urls(menu) == 0  # mêmes liens sur la page suivante : ni réinsérés ni recomptés
    c.add_urls([(f"{sites.base_a}/q{i}.html", 0.5, 1, "lien", "page") for i in range(10)])
    assert _statuses(core.db) == {"pending": 5, "waiting": 8}
    c._finish(f"{sites.base_a}/m0.html", "robots", None)
    c._finish(f"{sites.base_a}/m1.html", "redirect", 301)
    st = _statuses(core.db)
    assert st["pending"] == 5 and st["waiting"] == 6 and st["robots"] == 1 and st["redirect"] == 1
    c._load_domain_state()  # reprise après redémarrage : même décompte
    assert sum(c.domain_pages.values()) == 5
    # plafond relevé (nouvel essai avec plus de pages) : la réserve comble la place
    core.settings.crawl_max_pages_per_domain = 9
    c._load_domain_state()
    assert _statuses(core.db)["pending"] == 9


def test_compound_joins():
    from coqoriko.text import compound_joins

    assert compound_joins("La plate-forme ouverte et le porte-monnaie") == ["plateforme", "portemonnaie"]
    assert compound_joins("2024-2026, A-1, Jean-") == []  # nombres et fragments ignorés


def test_rebuild_all_matches_fresh_index(crawled):
    before = crawled.db.scalar("SELECT COUNT(*) FROM postings")
    n = crawled.indexer.rebuild_all()
    assert n == crawled.db.scalar("SELECT COUNT(*) FROM documents")
    assert crawled.db.scalar("SELECT COUNT(*) FROM postings") >= before
    crawled.search.clear_cache()
    assert crawled.search.search("ratatouille", record=False).results


def test_merge_split_words_for_phrase_matching():
    from coqoriko.search import _merge_split

    toks = ["la", "plate", "forme", "ouverte", "du", "patrimoine"]
    assert _merge_split(toks, {"plateforme"}) == ["la", "plateforme", "ouverte", "du", "patrimoine"]
    assert _merge_split(toks, {"ouverture"}) == toks


def test_signed_tokens_keep_the_sign():
    from coqoriko.text import signed_tokens

    assert signed_tokens("UTC−10:00") == ["utc-10"]  # signe moins typographique (U+2212)
    assert signed_tokens("fuseau UTC+10") == ["utc+10"]
    assert signed_tokens("UTC+05:30") == ["utc+5"]
    assert signed_tokens("plate-forme, score 3-2, A-1") == []


def test_display_params_and_internal_search():
    assert normalize_url("https://a.fr/actualites?limit=60") == "https://a.fr/actualites"
    assert normalize_url("https://a.fr/actualites?page=2&sort=date") == "https://a.fr/actualites?page=2"
    assert normalize_url("https://a.fr/stat/1?geo=COM-52315") == "https://a.fr/stat/1?geo=COM-52315"
    assert trap_reason("https://a.fr/recherche?query=&page=1") == "recherche-interne"
    assert trap_reason("https://a.fr/recherche") is None  # page d'accueil du moteur interne, sans paramètre
    assert trap_reason("https://a.fr/outils/recherche-documentaire?x=1") is None
