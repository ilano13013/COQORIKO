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
    r"\b(casino en ligne|viagra|cialis|crypto ?gratuit|gagnez de l.argent rapidement|make money fast|"
    r"payday loan|replica watches|cliquez ici maintenant|100% gratuit garanti)\b", re.I)


def assess(title: str, description: str, text: str, url: str, outlinks: int, headings: int, paragraphs: int,
           has_structured: bool, lang: str | None, external_outlinks: int | None = None) -> tuple[float, float, dict]:
    """``outlinks`` : tous les liens de la page ; ``external_outlinks`` : ceux qui sortent du site
    (inconnu : tous les liens sont comptés)."""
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
    host = urlsplit(url).hostname or ""
    host_words = set(re.split(r"[.\-]", host.lower()))
    # Bourrage : sur les mots (pas les nombres des tableaux) et hors nom du site, répété naturellement
    lexical = [t for t in toks if not t.isdigit() and len(t) > 2 and t not in host_words]
    if len(lexical) >= 150:
        top, top_count = Counter(lexical).most_common(1)[0]
        stuffing = top_count / len(lexical)
        signals["bourrage_mots_cles"] = round(stuffing, 3)
        if stuffing > 0.12:
            spam += min(0.6, (stuffing - 0.12) * 6)
    # Diversité lexicale sur une fenêtre fixe (le rapport mots distincts / mots baisse
    # mécaniquement avec la longueur du texte) et sans les nombres (tableaux statistiques).
    sample = [t for t in toks if not t.isdigit()][:400]
    if len(sample) >= 100:
        distinct_ratio = len(set(sample)) / len(sample)
        signals["diversite_lexicale"] = round(distinct_ratio, 3)
        if distinct_ratio < 0.2:
            spam += 0.25
    tt = [t for t in analyze(title) if not t.isdigit() and len(t) > 2]
    if tt:
        rep = Counter(tt).most_common(1)[0][1]
        if rep >= 3:
            spam += 0.25
            signals["titre_repetitif"] = rep
    # Ferme de liens : beaucoup de liens vers d'AUTRES sites au regard du texte. Les menus et pieds de page
    # d'un site (souvent plus de 100 liens internes) ne comptent pas : sinon toute page courte d'un site
    # institutionnel passait pour une ferme de liens (constaté sur l'index réel : 30 % des pages).
    ext = outlinks if external_outlinks is None else external_outlinks
    signals["densite_liens_externes"] = round(ext / max(n, 1), 3)
    # Plancher de 30 liens externes : le pied de page d'un site public (réseaux sociaux, portails de l'État)
    # en compte une quinzaine, ce qui suffisait à faire passer une page courte pour une ferme de liens.
    if ext >= 30 and ext / max(n, 1) > 0.5 and n > 20:
        spam += 0.25
    if SPAM_PHRASES.search(title + " " + text[:20000]):
        spam += 0.4
        signals["expressions_spam"] = 1
    if host.count("-") >= 3:
        spam += 0.1
    if n < 30:
        quality -= 0.2  # pages quasi vides
    quality = max(0.0, min(1.0, quality - spam * 0.5))
    spam = max(0.0, min(1.0, spam))
    return round(quality, 4), round(spam, 4), signals


def rescore_all(db) -> dict:
    """Recalcule qualité et spam de tous les documents avec les règles actuelles.

    À lancer après une modification de ``assess`` (``coqoriko rank --quality``). Le nombre de
    paragraphes n'étant pas stocké, il est estimé par les lignes de texte d'au moins 80 caractères.
    """
    import json as _json

    n = changed = 0
    last = 0
    while True:
        rows = db.query("SELECT id, url, title, description, content, lang, headings, structured, outlinks_count, "
                        "quality, spam_score FROM documents WHERE id > ? ORDER BY id LIMIT 500", (last,))
        if not rows:
            break
        ids = [r["id"] for r in rows]
        ext_counts = {x["src_doc_id"]: x["n"] for x in db.query(
            f"SELECT src_doc_id, COUNT(*) AS n FROM links WHERE internal = 0 AND src_doc_id IN ({db.in_clause(ids)}) "
            "GROUP BY src_doc_id", ids)}
        updates = []
        for r in rows:
            last = r["id"]
            text = r["content"] or ""
            try:
                headings = len(_json.loads(r["headings"] or "[]"))
            except ValueError:
                headings = 0
            paragraphs = sum(1 for line in text.split("\n") if len(line) >= 80)
            has_structured = (r["structured"] or "[]") not in ("[]", "")
            q, sp, _ = assess(r["title"] or "", r["description"] or "", text, r["url"], r["outlinks_count"] or 0,
                              headings, paragraphs, has_structured, r["lang"], ext_counts.get(r["id"], 0))
            n += 1
            if abs(q - (r["quality"] or 0)) > 1e-4 or abs(sp - (r["spam_score"] or 0)) > 1e-4:
                changed += 1
                updates.append((q, sp, r["id"]))
        if updates:
            db.executemany("UPDATE documents SET quality = ?, spam_score = ? WHERE id = ?", updates)
    return {"documents": n, "modifies": changed}
