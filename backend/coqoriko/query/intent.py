"""Détection de l'intention de recherche (règles linguistiques explicables).

Intentions : informationnelle, navigationnelle, commerciale, transactionnelle, locale,
technique, éducative, actualité. Plusieurs intentions peuvent coexister ; la principale
est celle de plus fort score.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..text import fold, words

_LEX = {
    "commerciale": {"meilleur", "meilleure", "meilleurs", "comparatif", "avis", "test", "prix", "pas", "cher", "promo",
                    "promotion", "euros", "euro", "eur", "budget", "moins", "top", "vs", "versus", "best", "review",
                    "cheap", "solde", "soldes", "marque"},
    "transactionnelle": {"acheter", "achat", "commander", "reserver", "reservation", "telecharger", "download",
                         "abonnement", "inscription", "louer", "location", "buy", "order", "devis", "livraison"},
    "locale": {"pres", "proche", "autour", "ouvert", "horaires", "horaire", "adresse", "itineraire", "near", "plan",
               "restaurant", "restau", "resto", "boulangerie", "pharmacie", "hotel", "garage", "coiffeur", "plombier",
               "mairie", "boutique"},
    "technique": {"erreur", "error", "bug", "reparer", "installer", "installation", "configurer", "configuration",
                  "windows", "linux", "macos", "android", "ios", "python", "javascript", "java", "rust", "sql", "api",
                  "wifi", "driver", "pilote", "code", "commande", "terminal", "plantage", "crash", "mise", "jour",
                  "update", "debug", "compiler", "serveur", "logiciel", "fix"},
    "educative": {"definition", "definir", "cours", "exercice", "exercices", "lecon", "apprendre", "explication",
                  "expliquer", "histoire", "resume", "theoreme", "formule", "signification", "tutoriel", "tuto",
                  "difference", "pourquoi"},
    "actualite": {"actualite", "actualites", "news", "dernier", "derniere", "derniers", "aujourd", "hui", "hier",
                  "resultat", "resultats", "score", "match", "election", "elections", "direct", "live", "breaking",
                  "gagne", "annonce", "officiel", "nouveau", "nouvelle"},
}
_QUESTION = {"comment", "pourquoi", "quand", "qui", "quoi", "quel", "quelle", "quels", "quelles", "combien", "ou",
             "est-ce", "how", "why", "what", "when", "who", "where", "which"}
# Grandes villes françaises (signal local)
_CITIES = {"paris", "marseille", "lyon", "toulouse", "nice", "nantes", "montpellier", "strasbourg", "bordeaux", "lille",
           "rennes", "reims", "toulon", "grenoble", "dijon", "angers", "nimes", "brest", "tours", "limoges", "amiens",
           "perpignan", "metz", "besancon", "orleans", "rouen", "mulhouse", "caen", "nancy", "avignon", "poitiers",
           "pau", "calais", "ajaccio", "bastia", "brest", "annecy", "clermont", "versailles", "nanterre"}


@dataclass
class Intent:
    primary: str
    scores: dict[str, float] = field(default_factory=dict)
    navigational_target: str | None = None
    question: bool = False


def detect_intent(query: str, known_sites: set[str] | None = None) -> Intent:
    toks = [fold(w) for w in words(query)]
    scores = {k: 0.0 for k in _LEX}
    scores["informationnelle"] = 0.3
    scores["navigationnelle"] = 0.0
    for t in toks:
        for k, lex in _LEX.items():
            if t in lex:
                scores[k] += 1.0
        if t in _CITIES:
            scores["locale"] += 0.8
    if re.search(r"\b(19|20)\d{2}\b", query):
        scores["actualite"] += 0.3
    if re.search(r"\d+\s*(€|euros?|eur)\b", query, re.I):
        scores["commerciale"] += 1.0
    question = bool(toks) and (toks[0] in _QUESTION or query.strip().endswith("?"))
    if question:
        scores["informationnelle"] += 1.0
    nav_target = None
    q = query.strip().lower()
    if re.fullmatch(r"(www\.)?[a-z0-9-]+(\.[a-z]{2,})+/?", q):
        scores["navigationnelle"] += 3.0
        nav_target = re.sub(r"^www\.", "", q.rstrip("/"))
    elif known_sites and len(toks) <= 3:
        joined = "".join(toks)
        for site in known_sites:
            label = site.split(":")[0].replace("www.", "").split(".")[0]
            if label and (joined == label or (len(toks) == 1 and toks[0] == label)):
                scores["navigationnelle"] += 2.5
                nav_target = site
                break
    primary = max(scores.items(), key=lambda kv: kv[1])[0]
    return Intent(primary, {k: round(v, 2) for k, v in scores.items() if v > 0}, nav_target, question)
