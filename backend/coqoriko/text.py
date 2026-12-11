"""Traitement linguistique : normalisation, segmentation, mots vides, racinisation légère,
détection de langue. Implémentation maison, sans dépendance externe."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import lru_cache

_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_APOS_RE = re.compile(r"[’'`´]")
_COMPOUND_RE = re.compile(r"(?<![\w-])([^\W\d_]{2,})-([^\W\d_]{2,})(?![\w-])", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")

STOPWORDS = {
    "fr": set(
        """a au aux avec ce ces dans de des du elle en et eux il ils je la le les leur lui ma mais me meme mes moi mon ne
        nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous c d j l
        m n s t y ete etre est sont etait cette cet ca ici la plus tres aussi comme sans sous entre vers chez donc or ni
        car si tout tous toute toutes autre autres leurs dont ont avait fait faire peut
        quel quelle quels quelles lequel laquelle lesquels lesquelles comment pourquoi quand combien""".split()
    ),
    "en": set(
        """a an and are as at be by for from has have he her his i in is it its of on or our she that the their them
        they this to was were will with you your we not but which who what when where why how all any can do does did
        been being than then there these those into over such""".split()
    ),
    "de": set("der die das und ist nicht ein eine zu den von mit sich des auf fur im dem auch es an als wie".split()),
    "es": set("el la los las de del y en que un una por con para es su al lo como mas pero sus le ya o".split()),
    "it": set("il lo la gli le di e che un una per non con su del della sono come anche al nel".split()),
    "nl": set("de het een en van in is dat op te zijn met voor niet aan er ook als bij".split()),
    "pt": set("o a os as de do da e que um uma em para com nao por se no na mais como".split()),
}
ALL_STOPWORDS = STOPWORDS["fr"] | STOPWORDS["en"]

_ELISIONS = {"l", "d", "j", "m", "n", "s", "t", "c", "qu", "jusqu", "lorsqu", "puisqu", "quoiqu"}


@lru_cache(maxsize=200_000)
def fold(word: str) -> str:
    """Minuscule + suppression des diacritiques + ligatures (œ → oe)."""
    w = word.lower().replace("œ", "oe").replace("æ", "ae").replace("ß", "ss")
    w = unicodedata.normalize("NFKD", w)
    return "".join(c for c in w if not unicodedata.combining(c))


def fold_text(text: str) -> str:
    return _SPACE_RE.sub(" ", " ".join(fold(t) for t in words(text))).strip()


def words(text: str) -> list[str]:
    """Segmentation en mots (les élisions françaises l', d', qu'… sont supprimées)."""
    if not text:
        return []
    text = _APOS_RE.sub(" ' ", text)
    # suppression des élisions (l', d', qu'…)
    return [w for w in _WORD_RE.findall(text) if len(w) > 6 or fold(w) not in _ELISIONS]


def folded_words(text: str) -> list[str]:
    """``[fold(w) for w in words(text)]`` en une passe (chaque mot n'est replié qu'une fois)."""
    if not text:
        return []
    return [f for f in map(fold, _WORD_RE.findall(_APOS_RE.sub(" ' ", text))) if f not in _ELISIONS]


# Pluriels en -is que la règle générale protège (elle préserve « paris », « avis », « bois », « mois »…).
_IS_PLURALS = frozenset("""rois lois emplois envois renvois convois beffrois desarrois essais delais
balais appuis ennuis etuis minois""".split())


@lru_cache(maxsize=200_000)
def stem(word: str) -> str:
    """Racinisation légère, prudente et indépendante de la langue (pluriels FR/EN).

    On évite une racinisation agressive qui dégraderait la précision : seuls les
    pluriels réguliers sont ramenés au singulier.
    """
    w = word
    n = len(w)
    if n <= 3 or w.isdigit():
        return w
    if n > 5 and w.endswith("aux") and not w.endswith("eaux"):
        return w[:-3] + "al"  # journaux → journal
    if n > 4 and w.endswith("eaux"):
        return w[:-1]  # chateaux → chateau
    if n > 4 and w.endswith("ies") and not w.endswith("eies"):
        return w[:-3] + "y"  # companies → company
    if w in _IS_PLURALS:
        return w[:-1]
    if w.endswith("ss") or w.endswith("us") or w.endswith("is"):
        return w
    if w.endswith("s") or (w.endswith("x") and n > 4 and w[-2] in "ue"):
        return w[:-1]
    return w


def normalize_term(word: str) -> str:
    return stem(fold(word))


def is_stopword(folded: str) -> bool:
    return folded in ALL_STOPWORDS


def analyze(text: str, keep_stopwords: bool = False, max_tokens: int | None = None) -> list[str]:
    """Texte → liste de termes d'index (normalisés, racinisés, sans mots vides)."""
    out = []
    for w in words(text):
        f = fold(w)
        if len(f) > 40:
            continue
        if not keep_stopwords and f in ALL_STOPWORDS:
            continue
        out.append(stem(f))
        if max_tokens and len(out) >= max_tokens:
            break
    return out


def detect_language(text: str, hint: str | None = None) -> str | None:
    """Détection de langue par fréquence des mots vides (rapide, sans modèle)."""
    toks = [fold(w) for w in words(text[:20000])][:2000]
    if len(toks) < 5:
        if hint:
            return hint.split("-")[0].lower()[:2]
        return None
    counts = Counter()
    for t in toks:
        for lang, sw in STOPWORDS.items():
            if t in sw:
                counts[lang] += 1
    if not counts:
        return hint.split("-")[0].lower()[:2] if hint else None
    lang, n = counts.most_common(1)[0]
    if n / len(toks) < 0.03 and hint:
        return hint.split("-")[0].lower()[:2]
    return lang


def term_positions(tokens: list[str]) -> dict[str, list[int]]:
    pos: dict[str, list[int]] = {}
    for i, t in enumerate(tokens):
        pos.setdefault(t, []).append(i)
    return pos


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+(?=[A-ZÀ-ÖØ-Þ0-9«\"(])", text)
    return [p.strip() for p in parts if p.strip()]


_SIGNED_RE = re.compile(r"(?<![\w+\-−–])([^\W\d_]{2,12}) ?([+\-−–]) ?(\d{1,2})(?![\d.,]\d)", re.UNICODE)


def signed_tokens(text: str, limit: int = 500) -> list[str]:
    """Mot suivi d'un nombre signé, en un seul jeton : « UTC−10:00 » → « utc-10 », « UTC+10 » → « utc+10 ».

    L'analyse lexicale ordinaire perd le signe (« utc », « 10 ») et confond donc les deux fuseaux."""
    out = []
    for m in _SIGNED_RE.finditer(text or ""):
        sign = "+" if m.group(2) == "+" else "-"
        out.append(f"{fold(m.group(1))}{sign}{int(m.group(3))}")
        if len(out) >= limit:
            break
    return out


def compound_joins(text: str, limit: int = 2000) -> list[str]:
    """Formes soudées des mots composés à trait d'union : « plate-forme » → « plateforme ».

    Ajoutées à l'index en plus des deux parties, pour que « plateforme » retrouve « plate-forme »."""
    out = []
    for m in _COMPOUND_RE.finditer(text or ""):
        f = fold(m.group(1) + m.group(2))
        if len(f) <= 40:
            out.append(stem(f))
            if len(out) >= limit:
                break
    return out


# Appels de note des encyclopédies (« [1] », « [Note 2] », « [réf. nécessaire] ») : retirés des
# extraits pour ne pas être confondus avec les citations de COQORIKO.
_REF_MARKS = re.compile(r"(?:[ \t\u00a0]*,?[ \t\u00a0]*\[(?:\d{1,3}|[a-z]|[Nn]ote \d+|n \d+|réf\. [a-zé]+|[A-Z][a-z]+ \?)\])+")


def strip_reference_marks(text: str) -> str:
    return _REF_MARKS.sub("", text)
