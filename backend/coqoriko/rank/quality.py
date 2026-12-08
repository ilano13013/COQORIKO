"""Évaluation de la qualité documentaire et signaux de spam (COQORIKO Shield).

Scores dans [0, 1]. Chaque signal est explicable : ``assess`` renvoie aussi le détail.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from urllib.parse import urlsplit

from ..text import analyze

SPAM_PHRASES = re.compile(
    r"(casino en ligne|viagra|cialis|crypto ?gratuit|gagnez de l.argent rapidement|make money fast|"
    r"payday loan|replica watches|cliquez ici maintenant|100% gratuit garanti)", re.I)


def assess(title: str, description: str, text: str, url: str, outlinks: int, headings: int, paragraphs: int,
           has_structured: bool, lang: str | None) -> tuple[float, float, dict]:
    toks = analyze(text, max_tokens=20000)
    n = len(toks)
    signals: dict[str, float] = {}

    # --- Qualité ---------------------------------------------------------
    # Richesse : courbe log, optimum entre ~300 et 3000 mots
    richness = min(1.0, math.log1p(n) / math.log1p(800))
    signals["richesse"] = round(richness, 3)
    structure = min(1.0, (min(headings, 6) / 6) * 0.5 + (min(paragraphs, 10) / 10) * 0.5)
    signals["structure"] = round(structure, 3)
    meta = (0.4 if 10 <= len(title) <= 120 else 0.1 if title else 0.0) + (0.3 if 50 <= len(description) <= 320 else 0.1 if description else 0.0) + (0.3 if has_structured else 0.0)
    signals["metadonnees"] = round(meta, 3)
    link_density = outlinks / max(n, 1)
    signals["densite_liens"] = round(link_density, 3)
    nav_penalty = min(1.0, max(0.0, (link_density - 0.15) * 3))
    path = urlsplit(url).path
    url_clean = 1.0 - min(1.0, max(0, len(path) - 80) / 120)
    quality = 0.40 * richness + 0.20 * structure + 0.25 * meta + 0.15 * url_clean - 0.3 * nav_penalty
    if lang is None:
        quality -= 0.05

    # --- Spam ------------------------------------------------------------
    spam = 0.0
    if n >= 50:
        top, top_count = Counter(toks).most_common(1)[0]
        stuffing = top_count / n
        signals["bourrage_mots_cles"] = round(stuffing, 3)
        if stuffing > 0.08:
            spam += min(0.6, (stuffing - 0.08) * 6)
        distinct_ratio = len(set(toks)) / n
        signals["diversite_lexicale"] = round(distinct_ratio, 3)
        if distinct_ratio < 0.2:
            spam += 0.25
    tt = analyze(title)
    if tt:
        rep = Counter(tt).most_common(1)[0][1]
        if rep >= 3:
            spam += 0.25
            signals["titre_repetitif"] = rep
    if link_density > 0.5 and n > 20:
        spam += 0.25  # ferme de liens
    if SPAM_PHRASES.search(title + " " + text[:20000]):
        spam += 0.4
        signals["expressions_spam"] = 1
    host = urlsplit(url).hostname or ""
    if host.count("-") >= 3:
        spam += 0.1
    if n < 30:
        quality -= 0.2  # pages quasi vides
    quality = max(0.0, min(1.0, quality - spam * 0.5))
    spam = max(0.0, min(1.0, spam))
    return round(quality, 4), round(spam, 4), signals
