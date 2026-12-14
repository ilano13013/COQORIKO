"""Wikipédia en direct : analyse des réponses de l'API (simulées ici, aucun appel réseau pendant les tests)."""
import json
import time
import urllib.error

from coqoriko.sources.wikipedia import Wikipedia, segments

SEARCH = {"pages": [
    {"id": 1, "key": "Tour_Eiffel", "title": "Tour Eiffel", "excerpt": 'La <span class="searchmatch">tour</span> '
     '<span class="searchmatch">Eiffel</span> est une tour de fer puddlé', "matched_title": None,
     "description": "tour métallique à Paris", "thumbnail": {"url": "//upload.wikimedia.org/wikipedia/commons/thumb/a/a8/T.jpg/60px-T.jpg"}},
    {"id": 2, "key": "Gustave_Eiffel", "title": "Gustave Eiffel", "excerpt": "ingénieur", "description": None, "thumbnail": None},
]}
SUMMARY = {"type": "standard", "title": "Tour Eiffel", "description": "tour métallique à Paris",
           "extract": "La tour Eiffel est une tour de fer puddlé de 330 m de hauteur située à Paris.",
           "thumbnail": {"source": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a8/T.jpg/320px-T.jpg", "width": 320, "height": 480},
           "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/Tour_Eiffel"}}}
FEED = {"mostread": {"articles": [
            {"titles": {"normalized": "Spécial:Recherche"}, "namespace": {"id": -1}},
            {"titles": {"normalized": "Ada Lovelace"}, "namespace": {"id": 0}, "description": "mathématicienne", "views": 1200}]},
        "image": {"title": "Fichier:Lac.jpg", "thumbnail": {"source": "https://upload.wikimedia.org/wikipedia/commons/a/aa/Lac.jpg"},
                  "description": {"html": "Un <b>lac</b>"}, "artist": {"text": "Auteur"}, "license": {"type": "CC BY-SA 4.0"},
                  "file_page": "https://commons.wikimedia.org/wiki/File:Lac.jpg"},
        "news": [{"story": 'Le <a href="./Prix_Nobel" title="Prix Nobel">prix Nobel</a> est remis.'}],
        "onthisday": [{"year": 1903, "text": "premier vol motorisé", "pages": [{"titles": {"normalized": "Wright Flyer"}}]}]}


def fake(routes, calls=None):
    def fetch(url, timeout):
        if calls is not None:
            calls.append(url)
        for frag, body in routes.items():
            if frag in url:
                if isinstance(body, Exception):
                    raise body
                if isinstance(body, bytes):
                    return body, "image/jpeg"
                return json.dumps(body).encode(), "application/json"
        raise urllib.error.HTTPError(url, 404, "absent", {}, None)
    return fetch


def test_segments_marks_matches():
    segs = segments('La <span class="searchmatch">tour</span> &amp; <b>fer</b>')
    assert segs == [{"t": "La ", "h": False}, {"t": "tour", "h": True}, {"t": " & fer…", "h": False}]


def test_lookup_results_and_panel():
    w = Wikipedia(fetch=fake({"/search/page": SEARCH, "/page/summary/Tour_Eiffel": SUMMARY}))
    out = w.lookup("tour eiffel")
    assert [r["title"] for r in out["results"]] == ["Tour Eiffel", "Gustave Eiffel"]
    first = out["results"][0]
    assert first["url"] == "https://fr.wikipedia.org/wiki/Tour_Eiffel"
    assert first["thumbnail"].startswith("/api/wiki/vignette?src=https%3A%2F%2Fupload.wikimedia.org%2F")
    assert any(s["h"] and s["t"] == "Eiffel" for s in first["snippet_segments"])
    assert out["panel"]["extract"].startswith("La tour Eiffel")
    assert out["licence"]["nom"] == "CC BY-SA 4.0"


def test_no_panel_when_title_differs():
    w = Wikipedia(fetch=fake({"/search/page": SEARCH, "/page/summary/": SUMMARY}))
    assert w.lookup("hauteur des monuments")["panel"] is None


def test_cache_and_pause_after_refusal():
    calls = []
    w = Wikipedia(fetch=fake({"/search/page": SEARCH}, calls))
    w.search("tour eiffel"); w.search("tour eiffel")
    assert len(calls) == 1  # deuxième appel servi par la mémoire
    calls.clear()
    w2 = Wikipedia(fetch=fake({"/search/page": urllib.error.HTTPError("u", 429, "trop", {}, None)}, calls))
    assert w2.search("a") == [] and w2.search("b") == []
    assert len(calls) == 1  # après un refus, l'API n'est plus sollicitée pendant la pause


def test_thumbnail_only_from_wikimedia():
    w = Wikipedia(fetch=fake({"upload.wikimedia.org": b"\xff\xd8jpeg"}))
    assert w.thumbnail_bytes("https://upload.wikimedia.org/wikipedia/commons/a/aa/Lac.jpg") == (b"\xff\xd8jpeg", "image/jpeg")
    for bad in ("https://evil.example/wikipedia/x.jpg", "http://upload.wikimedia.org/wikipedia/x.jpg",
                "https://upload.wikimedia.org:8443/wikipedia/x.jpg", "https://upload.wikimedia.org/autre/x.jpg"):
        assert w.thumbnail_bytes(bad) is None
    assert Wikipedia.thumb("https://evil.example/x.jpg") is None


def test_featured():
    w = Wikipedia(fetch=fake({"/feed/featured/": FEED}))
    d = w.featured(time.gmtime(0))
    assert [a["title"] for a in d["lus"]] == ["Ada Lovelace"]
    assert d["image"]["description"] == "Un lac" and d["image"]["image"].startswith("/api/wiki/vignette")
    assert d["actualites"][0] == {"text": "Le prix Nobel est remis.", "links": ["Prix Nobel"]}
    assert d["ce_jour"][0]["year"] == 1903


def test_disabled_makes_no_call():
    calls = []
    w = Wikipedia(enabled=False, fetch=fake({}, calls))
    assert w.lookup("x")["results"] == [] and calls == []


def test_api_wiki_disabled_in_tests(core):
    from fastapi.testclient import TestClient

    from coqoriko.api.app import create_app

    assert core.settings.wikipedia_enabled is False
    with TestClient(create_app(core)) as client:
        r = client.get("/api/wiki", params={"q": "tour eiffel"})
        assert r.status_code == 200 and r.json()["results"] == []
        assert client.get("/api/wiki/vignette", params={"src": "https://evil.example/x.jpg"}).status_code == 404
