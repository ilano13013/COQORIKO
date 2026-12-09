"""Test de charge de l'index — CORPUS SYNTHÉTIQUE.

Les documents générés ici sont du texte aléatoire (mots tirés selon une loi de Zipf).
Ils servent UNIQUEMENT à mesurer la latence et le volume de l'index à une taille donnée,
jamais la pertinence. La base est créée dans un répertoire temporaire et jetée ensuite.

Usage : python bench/loadtest.py --docs 50000 --queries 300 [--db-url postgresql://...]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import string
import tempfile
import time
from pathlib import Path


def pseudo_words(n: int, rng: random.Random) -> list[str]:
    seen: set[str] = set()
    out = []
    while len(out) < n:
        w = "".join(rng.choice("aeiou" if i % 2 else "bcdfglmnprstv") for i in range(rng.randint(4, 10)))
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=int, default=50_000)
    ap.add_argument("--words", type=int, default=250, help="mots par document")
    ap.add_argument("--vocab", type=int, default=60_000)
    ap.add_argument("--queries", type=int, default=300)
    ap.add_argument("--db-url", default="")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="coq-load-"))
    os.environ["COQORIKO_DATA_DIR"] = str(tmp)
    os.environ["COQORIKO_DB_URL"] = a.db_url or f"sqlite:///{tmp / 'load.db'}"
    os.environ["COQORIKO_ENV_FILE"] = str(tmp / "absent.env")
    from coqoriko.bot.extract import Extracted
    from coqoriko.config import load_settings
    from coqoriko.core import Core
    from coqoriko.db import Database
    from coqoriko.rank.authority import compute_authority

    s = load_settings()
    db = Database(s.db_url)
    if db.dialect == "postgres":
        db.execute("DROP SCHEMA public CASCADE")
        db.execute("CREATE SCHEMA public")
    core = Core.build(s, db)
    core.search.cache_ttl = 0  # mesure à froid : pas de cache de résultats

    rng = random.Random(a.seed)
    vocab = pseudo_words(a.vocab, rng)
    weights = [1 / (r + 1) for r in range(len(vocab))]  # Zipf
    cum = list(__import__("itertools").accumulate(weights))

    def draw(k: int) -> list[str]:
        return rng.choices(vocab, cum_weights=cum, k=k)

    t0 = time.perf_counter()
    for i in range(a.docs):
        host = f"site{i % 2000}.synthetique.test"
        body = draw(a.words)
        sentences = [" ".join(body[j:j + 15]).capitalize() + "." for j in range(0, len(body), 15)]
        ex = Extracted(url=f"https://{host}/page/{i}", title=" ".join(draw(6)).capitalize(),
                       description=" ".join(draw(20)), text="\n".join(sentences), lang="fr",
                       word_count=len(body), paragraphs=len(sentences) // 4 + 1)
        core.indexer.index(ex)
        if (i + 1) % 5000 == 0:
            print(f"  {i + 1} documents indexés ({time.perf_counter() - t0:.0f} s)", flush=True)
    index_s = time.perf_counter() - t0
    compute_authority(db)
    core.lang.refresh(force=True)

    # Requêtes : 1 à 3 mots, mélange de termes fréquents (têtes de Zipf) et rares
    queries = []
    for _ in range(a.queries):
        k = rng.choice([1, 2, 2, 3])
        queries.append(" ".join(rng.choice(vocab[:200] if rng.random() < .5 else vocab[200:20000]) for _ in range(k)))
    for q in queries[:20]:  # échauffement
        core.search.search(q, record=False)
    lat = []
    for q in queries:
        t = time.perf_counter()
        core.search.search(q, record=False)
        lat.append((time.perf_counter() - t) * 1000)
    lat.sort()
    pct = lambda p: round(lat[min(len(lat) - 1, int(p / 100 * len(lat)))], 1)
    print(json.dumps({
        "corpus": "SYNTHÉTIQUE (texte aléatoire, mesure de performance uniquement)",
        "base": db.dialect,
        "documents": db.scalar("SELECT COUNT(*) FROM documents"),
        "termes": db.scalar("SELECT COUNT(*) FROM terms"),
        "postings": db.scalar("SELECT COUNT(*) FROM postings"),
        "taille_base_mo": round(db.size_bytes() / 1e6, 1),
        "indexation_docs_par_s": round(a.docs / index_s, 1),
        "requetes": len(lat),
        "latence_p50_ms": pct(50), "latence_p95_ms": pct(95), "latence_p99_ms": pct(99),
        "latence_moy_ms": round(statistics.mean(lat), 1),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
