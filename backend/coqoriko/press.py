"""Publications de presse : droit voisin des éditeurs (art. L211-3-1 et L218-2 du code de la propriété intellectuelle).

La loi autorise les hyperliens et l'utilisation de « mots isolés ou de très courts extraits » ; au-delà, une
autorisation des éditeurs est nécessaire. Par précaution, pour les sites de presse COQORIKO :
- n'affiche qu'un très court extrait (110 caractères par défaut, réglable par COQORIKO_PRESS_SNIPPET ; 0 = aucun) ;
- n'affiche pas leurs images dans l'onglet Images ;
- n'utilise pas leurs textes dans les réponses de COQORIKO AI (seul le lien peut apparaître dans les résultats).
Cette liste n'est pas exhaustive : un éditeur peut aussi refuser l'indexation par robots.txt (toujours respecté)
ou limiter les extraits par la directive « nosnippet ». À faire valider par un juriste.
"""
from __future__ import annotations

import os

PRESS_DOMAINS: frozenset[str] = frozenset({
    "01net.com", "20minutes.fr", "60millions-mag.com", "allocine.fr", "arte.tv", "bfmtv.com",
    "capital.fr", "challenges.fr", "charentelibre.fr", "corsematin.com", "courrierinternational.com", "dna.fr",
    "elle.fr", "estrepublicain.fr", "europe1.fr", "france24.com", "francebleu.fr", "franceculture.fr",
    "franceinfo.fr", "franceinter.fr", "francetvinfo.fr", "frandroid.com", "futura-sciences.com", "geo.fr",
    "huffingtonpost.fr", "humanite.fr", "journaldesfemmes.fr", "journaldugeek.com", "konbini.com", "la-croix.com",
    "ladepeche.fr", "lalsace.fr", "lamontagne.fr", "lanouvellerepublique.fr", "lapresse.ca", "larepubliquedespyrenees.fr",
    "latribune.fr", "lavoixdunord.fr", "lci.fr", "ledauphine.com", "ledevoir.com", "lefigaro.fr",
    "lemonde.fr", "lemondeinformatique.fr", "leparisien.fr", "lepoint.fr", "leprogres.fr", "lequipe.fr",
    "lesechos.fr", "lesinrocks.com", "lesoir.be", "letelegramme.fr", "letemps.ch", "lexpress.fr",
    "liberation.fr", "marianne.net", "marieclaire.fr", "mediapart.fr", "midilibre.fr", "nationalgeographic.fr",
    "nicematin.com", "nouvelobs.com", "numerama.com", "ouest-france.fr", "paris-normandie.fr", "parismatch.com",
    "public.fr", "radiofrance.fr", "republicain-lorrain.fr", "rfi.fr", "rtbf.be", "rtl.fr",
    "sciencesetavenir.fr", "slate.fr", "sudouest.fr", "telerama.fr", "tf1info.fr", "tv5monde.com",
    "zdnet.fr",
})


def _snippet_chars() -> int:
    try:
        return max(0, int(os.environ.get("COQORIKO_PRESS_SNIPPET", "110")))
    except ValueError:
        return 110


PRESS_SNIPPET_CHARS = _snippet_chars()


def is_press(domain: str | None) -> bool:
    d = (domain or "").lower().rstrip(".")
    if d.startswith("www."):
        d = d[4:]
    while d:
        if d in PRESS_DOMAINS:
            return True
        if "." not in d:
            return False
        d = d.split(".", 1)[1]
    return False
