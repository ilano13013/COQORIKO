"""Presse (droit voisin) : reconnaissance des domaines et très courts extraits."""
from coqoriko.press import PRESS_SNIPPET_CHARS, is_press
from coqoriko.search import make_snippet


def test_is_press():
    assert is_press("www.lemonde.fr") and is_press("lemonde.fr") and is_press("campus.lemonde.fr")
    assert not is_press("www.insee.fr") and not is_press("monde.fr") and not is_press("") and not is_press(None)


def test_press_snippet_is_very_short():
    text = ("Le gouvernement a annoncé ce mardi une réforme importante des retraites qui entrera en vigueur "
            "dès le mois de janvier prochain, selon le ministre du Travail interrogé par la presse.")
    snippet, _ = make_snippet(text, "", {"reform"}, max_len=PRESS_SNIPPET_CHARS)
    assert len(snippet) <= PRESS_SNIPPET_CHARS + 2 and PRESS_SNIPPET_CHARS <= 120
