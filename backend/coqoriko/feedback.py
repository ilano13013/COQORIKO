"""Avis du mode essai : la personne qui teste note les résultats ; les avis s'exportent en jeu de
jugements (même format que ``bench/qrels_*.json``) et en rapport lisible.

Notes : 2 = bon, 1 = moyen, 0 = KO. Une page signalée comme manquante vaut 3 dans le jeu exporté
(c'est la réponse attendue)."""
from __future__ import annotations

import time
from datetime import datetime
from urllib.parse import unquote

from .db import Database

GRADES = {2: "bon", 1: "moyen", 0: "KO"}


def _norm_query(q: str) -> str:
    return " ".join(q.split())[:500]


def record_result(db: Database, query: str, url: str, rank: int | None, grade: int, comment: str = "") -> None:
    """Un seul avis par (requête, résultat) : le dernier remplace le précédent."""
    q = _norm_query(query)
    with db.transaction():
        db.execute("DELETE FROM feedback WHERE kind = 'result' AND query = ? AND url = ?", (q, url))
        db.execute("INSERT INTO feedback(created_at, query, kind, url, rank, grade, comment) VALUES (?, ?, 'result', ?, ?, ?, ?)",
                   (time.time(), q, url, rank, grade, comment.strip()[:1000]))


def record_missing(db: Database, query: str, url: str, comment: str = "") -> None:
    q = _norm_query(query)
    with db.transaction():
        db.execute("DELETE FROM feedback WHERE kind = 'missing' AND query = ? AND url = ?", (q, url))
        db.execute("INSERT INTO feedback(created_at, query, kind, url, rank, grade, comment) VALUES (?, ?, 'missing', ?, NULL, 3, ?)",
                   (time.time(), q, url, comment.strip()[:1000]))


def for_query(db: Database, query: str) -> list[dict]:
    return db.query("SELECT kind, url, grade, comment FROM feedback WHERE query = ? ORDER BY id", (_norm_query(query),))


def _grouped(db: Database) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in db.query("SELECT query, kind, url, rank, grade, comment, created_at FROM feedback ORDER BY query, id"):
        out.setdefault(r["query"], []).append(r)
    return out


def export_qrels(db: Database) -> dict:
    """Jeu de jugements utilisable par ``coqoriko bench --qrels``. Les requêtes sans aucun résultat jugé
    bon, moyen ou attendu n'ont pas de « bonne réponse » : elles figurent dans ``sans_reponse_connue``."""
    queries, unanswered = [], []
    for q, rows in _grouped(db).items():
        relevant = {r["url"]: (3 if r["kind"] == "missing" else r["grade"]) for r in rows if (r["grade"] or 0) > 0}
        ko = [{"url": r["url"], "rang": r["rank"], "commentaire": r["comment"] or ""} for r in rows
              if r["kind"] == "result" and r["grade"] == 0]
        item = {"q": q, "relevant": relevant}
        if ko:
            item["ko"] = ko
        (queries if relevant else unanswered).append(item)
    return {
        "name": f"avis-essai-{datetime.now().strftime('%Y-%m-%d')}",
        "description": "Avis saisis en mode essai (2 = bon, 1 = moyen, 3 = page signalée comme attendue ; les résultats "
                       "KO sont listés à part). Jugements d'une seule personne : indicatifs.",
        "queries": queries,
        "sans_reponse_connue": unanswered,
    }


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n <= 1 else many}"


def export_markdown(db: Database) -> str:
    groups = _grouped(db)
    n_ko = sum(1 for rows in groups.values() for r in rows if r["kind"] == "result" and r["grade"] == 0)
    n_missing = sum(1 for rows in groups.values() for r in rows if r["kind"] == "missing")
    lines = [f"# Avis sur COQORIKO — {datetime.now().strftime('%d/%m/%Y %H:%M')}", "",
             f"{_n(len(groups), 'requête jugée', 'requêtes jugées')} · {_n(n_ko, 'résultat KO', 'résultats KO')} · "
             f"{_n(n_missing, 'page manquante signalée', 'pages manquantes signalées')}.", ""]
    # Les requêtes avec un problème d'abord
    def has_problem(rows):
        return any(r["kind"] == "missing" or r["grade"] == 0 for r in rows)
    for q in sorted(groups, key=lambda k: (not has_problem(groups[k]), k)):
        rows = groups[q]
        lines.append(f"## « {q} »" + ("  ⚠" if has_problem(rows) else ""))
        for r in rows:
            note = r["comment"] and f" — {r['comment']}" or ""
            if r["kind"] == "missing":
                lines.append(f"- **MANQUANTE** : {unquote(r['url'])}{note}")
            else:
                rang = f"rang {r['rank']}" if r["rank"] else "rang ?"
                lines.append(f"- {GRADES.get(r['grade'], '?')} ({rang}) : {unquote(r['url'])}{note}")
        lines.append("")
    return "\n".join(lines)
