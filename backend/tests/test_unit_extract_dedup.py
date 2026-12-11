from coqoriko.bot.dedup import hamming, simhash
from coqoriko.bot.extract import extract, parse_robots_directives
from coqoriko.rank.quality import assess

HTML = """<!doctype html><html lang="fr"><head><title> Titre de test </title>
<meta name="description" content="Une description.">
<meta name="robots" content="max-snippet:50">
<link rel="canonical" href="/canon">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"NewsArticle","headline":"H",
 "datePublished":"2025-01-02T10:00:00Z"}</script>
<script>alert('x')</script></head>
<body><nav class="menu"><a href="/menu">Menu</a></nav>
<main><h1>Grand titre</h1><p>Le contenu principal de la page est ici avec beaucoup de mots utiles pour le lecteur.</p>
<p style="display:none">texte caché</p><div class="cookie-banner">Acceptez les cookies</div>
<a href="https://autre.fr/x" rel="nofollow">lien</a><a href="relatif.html">relatif</a>
<img src="/img/a.jpg" alt="Une image" width="400" height="300"><img src="/pixel.gif" width="1" height="1">
<iframe src="https://www.youtube-nocookie.com/embed/abc" title="Vidéo"></iframe></main>
<footer>Pied de page</footer></body></html>"""


def test_extract_fields():
    ex = extract(HTML, "https://ex.fr/dossier/page")
    assert ex.title == "Titre de test"
    assert ex.description == "Une description."
    assert ex.canonical == "https://ex.fr/canon"
    assert ex.lang == "fr"
    assert "contenu principal" in ex.text
    assert "texte caché" not in ex.text and "cookies" not in ex.text and "Pied de page" not in ex.text
    assert "alert" not in ex.text
    assert ex.published_at is not None and ex.category == "news"
    urls = {l.url: l for l in ex.links}
    assert urls["https://autre.fr/x"].nofollow
    assert "https://ex.fr/dossier/relatif.html" in urls
    assert [i["url"] for i in ex.images] == ["https://ex.fr/img/a.jpg"]
    assert ex.videos and "youtube" in ex.videos[0]["url"]
    assert "Grand titre" in ex.headings


def test_robots_directives():
    ex = extract("<html><head><meta name='robots' content='noindex, nofollow'></head><body><a href='/a'>a</a></body></html>",
                 "https://ex.fr/")
    assert ex.noindex and ex.nofollow and ex.links == []
    ex2 = extract("<html><body><p>x</p></body></html>", "https://ex.fr/", headers_robots="coqorikobot: noindex")
    assert ex2.noindex
    ex3 = extract("<html><body><p>x</p></body></html>", "https://ex.fr/", headers_robots="otherbot: noindex")
    assert not ex3.noindex
    assert "nosnippet" in parse_robots_directives("nosnippet")


def test_simhash_near_duplicates():
    a = "La voiture électrique fonctionne uniquement grâce à son moteur électrique et à une grande batterie. " * 5
    b = a + " Une phrase ajoutée."
    c = "Recette de cuisine : faites revenir les oignons puis ajoutez les tomates et laissez mijoter longuement. " * 5
    assert hamming(simhash(a), simhash(b)) <= 3
    assert hamming(simhash(a), simhash(c)) > 10


def test_quality_and_spam():
    good_q, good_s, _ = assess("Guide du vélo", "Une description utile de cinquante caractères au moins ici.",
                               " ".join(f"terme{i} notion{i * 7 % 97}" for i in range(300)), "https://ex.fr/guide", 5, 4, 8, True, "fr")
    bad_q, bad_s, sig = assess("casino casino casino", "", "casino " * 300, "https://a-b-c-d.fr/x", 0, 0, 1, False, "fr")
    assert good_s < 0.2 < bad_s
    assert good_q > bad_q
    assert sig["bourrage_mots_cles"] > 0.5


def test_spam_phrases_need_word_boundaries():
    """Régression trouvée sur le web réel : « cialis » détecté dans « commercialiser »."""
    from coqoriko.rank.quality import SPAM_PHRASES

    for ok in ("commercialiser", "spécialisé", "socialiste", "spécialistes du viagraphe"):
        assert not SPAM_PHRASES.search(ok), ok
    assert SPAM_PHRASES.search("acheter du cialis pas cher")
    assert SPAM_PHRASES.search("Casino en ligne : bonus")


def test_bem_modifier_does_not_drop_main_content():
    """Régression du web réel : « full-layout--no-banner » faisait disparaître tout le contenu."""
    from coqoriko.bot.extract import extract

    body = "<p>" + "La plate-forme ouverte du patrimoine rassemble les inventaires nationaux. " * 8 + "</p>"
    html = f"""<html><head><title>POP</title></head><body>
      <nav class="fr-breadcrumb navigation"><a href="/">Accueil</a> › Bases</nav>
      <main><div class="full-layout full-layout--no-banner">{body}</div>
      <div class="fr-follow"><div class="fr-follow__newsletter">Abonnez-vous à notre lettre</div></div></main>
    </body></html>"""
    ex = extract(html, "https://exemple.fr/pop")
    assert "inventaires nationaux" in ex.text
    assert "Abonnez-vous" not in ex.text and "Accueil" not in ex.text


def test_site_chrome_links_are_not_a_link_farm():
    text = "Le poids économique de la culture atteint 54 milliards d'euros en 2024 selon le ministère. " * 3
    # Page courte d'un site public : 116 liens dont 101 de menus internes et 15 externes (réseaux sociaux…)
    _, spam_site, _ = assess("Poids économique", "", text, "https://www.culture.gouv.fr/p", 116, 3, 3, False, "fr", 15)
    assert spam_site == 0.0
    _, spam_farm, sig = assess("Liens", "", text, "https://ferme.example/p", 120, 0, 1, False, "fr", 120)
    assert spam_farm >= 0.25 and sig["densite_liens_externes"] > 0.5


def test_links_flag_template_navigation():
    html = """<html><body><header><a href="/aide">Aide</a></header>
      <div class="sidebar"><a href="/portail">Portail</a></div>
      <main><p>Voir <a href="/article-a">l'article A</a>.</p><nav><a href="/sommaire">Sommaire</a></nav></main>
      <div id="content"><a href="/article-b">B</a></div><footer><a href="/mentions">Mentions</a></footer></body></html>"""
    ex = extract(html, "https://ex.fr/page")
    nav = {l.url.rsplit("/", 1)[1]: l.nav for l in ex.links}
    assert nav == {"aide": True, "portail": True, "article-a": False, "sommaire": True, "article-b": False, "mentions": True}
