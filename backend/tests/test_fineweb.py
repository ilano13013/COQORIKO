"""FineWeb-2 : tirage des pages, filtres, conversion en HTML (service simulé, sans réseau)."""
import json
import urllib.parse

from coqoriko.bot.extract import extract
from coqoriko.sources.fineweb import FineWeb, title_of, to_html


def row(i, dump="CC-MAIN-2023-14", host=None, text=None, score=0.99):
    return {"url": f"https://{host or f'site{i}.fr'}/articles/page-{i}", "dump": dump, "language_score": score,
            "text": text or ("Titre de la page %d\n" % i) + "Un paragraphe en français assez long. " * 20}


def fake_service(rows_by_offset):
    calls = []

    def get(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        calls.append(q)
        if "/size?" in url:
            return json.dumps({"size": {"splits": [{"split": "train", "num_rows": 1000}]}}).encode()
        rows = rows_by_offset(int(q["offset"]))
        return json.dumps({"rows": [{"row": r} for r in rows]}).encode()
    return get, calls


def test_title_of():
    assert title_of("La tour Eiffel\nElle mesure 330 m.", "https://a.fr/x") == "La tour Eiffel"
    long_first = "Une très longue première phrase qui ressemble à un paragraphe de texte courant, avec une fin."
    assert title_of(long_first, "https://a.fr/actus/greve-des-transports-a-paris.html") == "Greve des transports a paris"
    texte = "Publié hier.\nLa grève des transports à Paris se poursuit ce mardi."
    assert title_of(texte, "https://a.fr/actus/greve-des-transports-a-paris.html") == "Grève des transports à Paris"
    assert title_of("L’histoire d’amour entre Zanetti et l’Inter dure.", "https://b.fr/post/l-histoire-d-amour-entre-zanetti-et-l-inter") \
        == "L’histoire d’amour entre Zanetti et l’Inter"
    assert title_of("Podcast. Affaires sensibles : l’affaire Natascha Kampusch, récit.",
                    "https://p.fr/affaires-sensibles-laffaire-natascha-kampusch") == "Affaires sensibles : l’affaire Natascha Kampusch"
    assert title_of("disponibles à partir de janvier\nTexte.", "https://www.renault.fr/leasing-electrique.html") != "disponibles à partir de janvier"
    assert title_of("BRUXELLES, 14 AVRIL 2022 - Le groupe annonce.", "https://c.be/a/123") == "Le groupe annonce."


def test_to_html_is_indexable():
    page = extract(to_html(row(1)), "https://site1.fr/articles/page-1")
    assert page.title == "Titre de la page 1"
    assert "paragraphe en français" in page.text


def test_sample_filters_and_diversity():
    def rows_at(offset):
        return [row(offset, host="meme.fr"), row(offset + 1, host="meme.fr"),  # un seul par site et par paquet
                row(offset + 2, dump="CC-MAIN-2016-44"),                       # trop ancien
                row(offset + 3, text="court"),                                  # trop court
                row(offset + 4, score=0.5),                                     # langue douteuse
                row(offset + 5)]
    get, calls = fake_service(rows_at)
    out = FineWeb(get=get).sample(4, seed=1, parallel=1)
    hosts = [urllib.parse.urlsplit(r["url"]).hostname for r in out]
    assert len(out) == 4 and len(calls) == 3  # taille + 2 paquets
    assert all(int(r["dump"][8:12]) >= 2022 and len(r["text"]) >= 400 for r in out)
    assert hosts.count("meme.fr") == 2  # un par paquet
