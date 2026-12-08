#!/usr/bin/env python3
"""Génère l'ensemble des logos COQORIKO (SVG vectoriels) à partir de brand/brand.json.

Le mot-symbole est converti en tracés vectoriels (aucune police distante requise) à
partir de la police libre Inter Display (SIL Open Font License). Les SVG produits
sont donc autonomes et s'affichent à l'identique sur tous les systèmes.

Usage : python scripts/build_brand.py [--font CHEMIN_POLICE]
Dépendance de build uniquement : fonttools (MIT).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
BRAND = json.loads((ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))
OUT = ROOT / "brand" / "logos"
FRONT_PUBLIC = ROOT / "frontend" / "public"

BLUE = BRAND["colors"]["bleuFrance"]
RED = BRAND["colors"]["rouge"]
WHITE = BRAND["colors"]["blanc"]
NIGHT = BRAND["colors"]["bleuNuit"]
GREY = BRAND["colors"]["grisSecondaire"]

DEFAULT_FONT_BLACK = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
DEFAULT_FONT_MEDIUM = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"


def text_path(font_path: str, text: str, size: float, x: float, y: float, tracking: float = 0.0):
    """Retourne (d, largeur) du texte converti en tracé, ligne de base en y."""
    font = TTFont(font_path)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm
    scale = size / upm
    hmtx = font["hmtx"]
    parts: list[str] = []
    cursor = 0.0
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            cursor += size * 0.3
            continue
        pen = SVGPathPen(gs)
        tpen = TransformPen(pen, (scale, 0, 0, -scale, x + cursor, y))
        gs[gname].draw(tpen)
        d = pen.getCommands()
        if d:
            parts.append(d)
        cursor += hmtx[gname][0] * scale + tracking
    return " ".join(parts), cursor - tracking


def symbol(blue: str, red: str, tx: float = 0, ty: float = 0, s: float = 1.0) -> str:
    """Symbole : loupe (coq minimaliste) — crête et bec rouges, anneau et manche bleus.
    Dessiné dans une boîte 120×120."""
    return (
        f'<g transform="translate({tx} {ty}) scale({s})">'
        # crête : trois pointes arrondies
        f'<path d="M33 40 L27 15 L42 25 L49 5 L58 24 L73 12 L69 38 Z" fill="{red}" '
        f'stroke="{red}" stroke-width="4" stroke-linejoin="round"/>'
        # bec
        f'<path d="M80 50 L101 59 L80 69 Z" fill="{red}" stroke="{red}" stroke-width="3" stroke-linejoin="round"/>'
        # anneau de la loupe
        f'<circle cx="52" cy="62" r="25" fill="none" stroke="{blue}" stroke-width="15"/>'
        # manche
        f'<path d="M72 82 L94 104" stroke="{blue}" stroke-width="15" stroke-linecap="round"/>'
        "</g>"
    )


def svg(w: float, h: float, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" '
        f'width="{w:.0f}" height="{h:.0f}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def build(font_black: str, font_medium: str) -> dict[str, str]:
    name = BRAND["name"]
    word = BRAND["wordmark"]
    files: dict[str, str] = {}

    # Mot-symbole seul
    wd, ww = text_path(font_black, word, 100, 0, 100, tracking=-3)
    dot_r = 11

    def wordmark(fill: str, dot: str, x: float, y: float, scale: float = 1.0) -> tuple[str, float]:
        g = (
            f'<g transform="translate({x} {y}) scale({scale})">'
            f'<path d="{wd}" fill="{fill}"/>'
            f'<circle cx="{ww + 6 + dot_r:.1f}" cy="{100 - dot_r:.1f}" r="{dot_r}" fill="{dot}"/>'
            "</g>"
        )
        return g, (ww + 6 + 2 * dot_r) * scale

    # Horizontal (clair / sombre / monochrome)
    def horizontal(blue: str, red: str, bg: str | None) -> str:
        sym = symbol(blue, red, 0, 0, 1.0)
        wm, wmw = wordmark(blue, red, 128, 4, 0.92)
        w, h = 128 + wmw + 6, 125
        back = f'<rect width="{w:.0f}" height="{h}" rx="16" fill="{bg}"/>' if bg else ""
        return svg(w, h, back + sym + wm, name)

    files["coqoriko-horizontal.svg"] = horizontal(BLUE, RED, None)
    files["coqoriko-horizontal-dark.svg"] = horizontal(WHITE, RED, NIGHT)
    files["coqoriko-horizontal-mono.svg"] = horizontal("currentColor", "currentColor", None)

    # Vertical (avec slogan)
    def vertical(blue: str, red: str, sub: str, bg: str | None, with_slogan: bool = True) -> str:
        wm, wmw = wordmark(blue, red, 0, 0, 1.0)
        W = wmw + 40
        sym = symbol(blue, red, (W - 150) / 2, 0, 1.25)
        wm, _ = wordmark(blue, red, 20, 140, 1.0)
        body = sym + wm
        H = 290
        if with_slogan:
            sd, sw = text_path(font_medium, BRAND["slogan"].upper(), 30, 0, 0, tracking=7)
            body += f'<path d="{sd}" fill="{sub}" transform="translate({(W - sw) / 2:.1f} 300)"/>'
            H = 320
        back = f'<rect width="{W:.0f}" height="{H}" rx="24" fill="{bg}"/>' if bg else ""
        return svg(W, H, back + body, f"{name} — {BRAND['slogan']}")

    files["coqoriko-vertical.svg"] = vertical(BLUE, RED, GREY, None)
    files["coqoriko-vertical-dark.svg"] = vertical(WHITE, RED, "#CBD5E1", NIGHT)
    files["coqoriko-vertical-mono.svg"] = vertical("currentColor", "currentColor", "currentColor", None)

    # Mot-symbole seul (utilisé par l'interface)
    wm, wmw = wordmark(BLUE, RED, 0, 0, 1.0)
    files["coqoriko-wordmark.svg"] = svg(wmw, 125, wm, name)
    wm_dark, _ = wordmark(WHITE, RED, 0, 0, 1.0)
    files["coqoriko-wordmark-dark.svg"] = svg(wmw, 125, wm_dark, name)

    # Symbole seul
    files["coqoriko-symbol.svg"] = svg(120, 120, symbol(BLUE, RED), name)
    files["coqoriko-symbol-dark.svg"] = svg(120, 120, symbol(WHITE, RED), name)
    files["coqoriko-symbol-mono.svg"] = svg(120, 120, symbol("currentColor", "currentColor"), name)

    # Favicon (adaptatif au thème du navigateur)
    fav = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
        "<style>.b{fill:none;stroke:%s}.h{stroke:%s}"
        "@media (prefers-color-scheme:dark){.b{stroke:#FFFFFF}.h{stroke:#FFFFFF}}</style>"
        '<path d="M33 40 L27 15 L42 25 L49 5 L58 24 L73 12 L69 38 Z" fill="%s" stroke="%s" stroke-width="5" stroke-linejoin="round"/>'
        '<path d="M80 50 L103 59 L80 69 Z" fill="%s" stroke="%s" stroke-width="4" stroke-linejoin="round"/>'
        '<circle class="b" cx="52" cy="62" r="25" stroke-width="18"/>'
        '<path class="h" d="M72 82 L94 104" stroke-width="18" stroke-linecap="round"/></svg>\n'
    ) % (BLUE, BLUE, RED, RED, RED, RED)
    files["favicon.svg"] = fav

    # Icône d'application (mobile / navigateur)
    files["coqoriko-app-icon.svg"] = svg(
        512, 512,
        f'<rect width="512" height="512" rx="112" fill="{BLUE}"/>' + symbol(WHITE, RED, 26, 55, 3.6),
        name,
    )
    files["coqoriko-app-icon-maskable.svg"] = svg(
        512, 512, f'<rect width="512" height="512" fill="{BLUE}"/>' + symbol(WHITE, RED, 51, 77, 3.2), name
    )
    return files


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=DEFAULT_FONT_BLACK)
    ap.add_argument("--font-medium", default=DEFAULT_FONT_MEDIUM)
    a = ap.parse_args()
    files = build(a.font, a.font_medium)
    OUT.mkdir(parents=True, exist_ok=True)
    FRONT_PUBLIC.mkdir(parents=True, exist_ok=True)
    for fn, content in files.items():
        (OUT / fn).write_text(content, encoding="utf-8")
    for fn in ("favicon.svg", "coqoriko-app-icon.svg", "coqoriko-app-icon-maskable.svg"):
        (FRONT_PUBLIC / fn).write_text(files[fn], encoding="utf-8")
    print(f"{len(files)} fichiers générés dans {OUT}")


if __name__ == "__main__":
    main()
