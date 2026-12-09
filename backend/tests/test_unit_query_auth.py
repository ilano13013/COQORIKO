from coqoriko.query.intent import detect_intent
from coqoriko.query.language import SpellChecker, Suggester
from coqoriko.query.parser import parse_query
from coqoriko.rank.authority import _pagerank
from coqoriko.rank.ranker import Scored, diversify
from coqoriko.shield import auth


def test_parser_operators():
    p = parse_query('site:exemple.fr "tour Eiffel" -paris filetype:pdf after:2020-01-01 before:2024 intitle:histoire inurl:musee lang:fr velo')
    assert p.site == ["exemple.fr"]
    assert p.phrases == ["tour eiffel"]
    assert "paris" in p.excluded
    assert p.filetype == "pdf"
    assert p.after and p.before and p.after < p.before
    assert p.intitle == ["histoire"]
    assert p.inurl == ["musee"]
    assert p.lang == "fr"
    assert "velo" in p.terms
    assert parse_query("the who").terms == ["the", "who"]
    assert parse_query("-site:spam.fr velo").excluded_sites == ["spam.fr"]


def test_intents():
    assert detect_intent("meilleur pc gaming moins de 800 euros").primary == "commerciale"
    assert detect_intent("comment réparer wifi windows 11").primary == "technique"
    assert detect_intent("restau marseille").primary == "locale"
    assert detect_intent("qui a gagné le dernier match de Marseille").primary == "actualite"
    assert detect_intent("wikipedia.org").primary == "navigationnelle"
    assert detect_intent("exemple", {"www.exemple.fr"}).navigational_target == "www.exemple.fr"


def test_spellchecker():
    sc = SpellChecker([("marseille", 10), ("restaurant", 8), ("ratatouille", 3), ("grace", 50)])
    assert sc.correct("marseiile") == "marseille"
    assert sc.correct("restaurnat") == "restaurant"  # transposition
    assert sc.correct("marseille") is None
    assert sc.correct("girafe") is None  # pas de correction abusive


def test_suggester():
    s = Suggester({"tour eiffel": 5, "tour de france": 3, "tourisme": 1})
    assert s.suggest("tour")[:2] == ["tour eiffel", "tour de france"]
    assert s.suggest("zzz") == []


def test_pagerank_favors_linked_node():
    pr = _pagerank(["a", "b", "c"], {"a": [("c", 1.0)], "b": [("c", 1.0)]})
    assert pr["c"] > pr["a"] and abs(sum(pr.values()) - 1) < 1e-6


def test_diversify():
    items = [Scored(i, 1.0 - i * 0.01, {}, {"domain": "a.fr" if i < 3 else "b.fr"}) for i in range(5)]
    out = diversify(items, 0.5)
    assert out[0].doc["domain"] == "a.fr" and out[1].doc["domain"] == "b.fr"


def test_totp_rfc6238_vector():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890"
    assert auth.totp(secret, at=59) == "287082"
    assert auth.totp(secret, at=1111111109) == "081804"
    assert auth.verify_totp(secret, "287082", at=59)
    assert not auth.verify_totp(secret, "000000", at=59)


def test_password_hashing():
    h = auth.hash_password("un mot de passe solide")
    assert auth.verify_password("un mot de passe solide", h)
    assert not auth.verify_password("mauvais mot de passe", h)
    import pytest

    with pytest.raises(ValueError):
        auth.hash_password("court")


def test_word_families():
    from coqoriko.query.language import build_families, family_key

    assert family_key("compostage") == family_key("composter") == family_key("compost")
    assert family_key("mont") != family_key("montage")  # racine trop courte : pas de rapprochement
    fam = build_families([("compost", 3), ("compostage", 5), ("composteur", 1), ("voiture", 9)])
    assert fam[family_key("compost")][0] == "compostage"  # trié par fréquence
    assert family_key("voiture") not in fam  # famille d'un seul terme ignorée
