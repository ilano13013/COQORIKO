"""Couche d'accès aux données — SQLite (développement, zéro installation) ou PostgreSQL (production).

Le SQL de l'application est écrit dans un sous-ensemble commun aux deux moteurs
(placeholders ``?`` traduits en ``%s`` pour PostgreSQL, ``ON CONFLICT`` pour les upserts).
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from .config import PACKAGE_DIR

MIGRATIONS_DIR = PACKAGE_DIR / "migrations"

_DIALECT_SUBST = {
    "sqlite": {
        "pk": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "blob": "BLOB",
        "float": "REAL",
        "bigint": "INTEGER",
        "without_rowid": "WITHOUT ROWID",
        "create_urlhash_fn": "",  # fonction Python enregistrée sur la connexion (voir url_hash)
    },
    "postgres": {
        "pk": "BIGSERIAL PRIMARY KEY",
        "blob": "BYTEA",
        "float": "DOUBLE PRECISION",
        "bigint": "BIGINT",
        "without_rowid": "",
        "create_urlhash_fn": "CREATE OR REPLACE FUNCTION coq_urlhash(u text) RETURNS bigint LANGUAGE sql IMMUTABLE "
                             "AS $f$ SELECT ('x' || substr(md5(u), 1, 16))::bit(64)::bigint $f$;",
    },
}


def url_hash(url: str) -> int:
    """Empreinte signée 64 bits d'une URL, identique en SQLite et en PostgreSQL (16 premiers
    caractères hexadécimaux du MD5 — usage non cryptographique : clé de recherche)."""
    v = int(hashlib.md5(url.encode("utf-8")).hexdigest()[:16], 16)
    return v - (1 << 64) if v >= (1 << 63) else v


class Database:
    def __init__(self, url: str):
        self.url = url
        self._lock = threading.RLock()
        self._tx_depth = 0
        if url.startswith("sqlite:///"):
            self.dialect = "sqlite"
            path = url[len("sqlite:///"):]
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.path = path
            self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=30)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute("PRAGMA busy_timeout=30000")
            self.conn.execute("PRAGMA cache_size=-65536")
            self.conn.create_function("coq_urlhash", 1, url_hash, deterministic=True)
        elif url.startswith(("postgresql://", "postgres://")):
            import psycopg  # import paresseux : dépendance facultative
            from psycopg.rows import dict_row

            self.dialect = "postgres"
            self.path = None
            self.conn = psycopg.connect(url, autocommit=True, row_factory=dict_row)
        else:
            raise ValueError(f"URL de base de données non prise en charge : {url}")

    # -- utilitaires -------------------------------------------------------
    def _sql(self, sql: str) -> str:
        if self.dialect == "postgres":
            return re.sub(r"\?", "%s", sql.replace("%", "%%"))
        return sql

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Exécute une requête et renvoie le nombre de lignes affectées."""
        with self._lock:
            cur = self.conn.execute(self._sql(sql), tuple(params))
            return cur.rowcount if cur.rowcount is not None else 0

    def insert(self, sql: str, params: Sequence[Any] = ()) -> int | None:
        """INSERT renvoyant l'identifiant créé (colonne ``id``)."""
        with self._lock:
            if self.dialect == "postgres":
                cur = self.conn.execute(self._sql(sql + " RETURNING id"), tuple(params))
                row = cur.fetchone()
                return row["id"] if row else None
            cur = self.conn.execute(sql, tuple(params))
            return cur.lastrowid

    def executemany(self, sql: str, seq: Iterable[Sequence[Any]]) -> None:
        with self._lock:
            if self.dialect == "postgres":
                with self.conn.cursor() as cur:
                    cur.executemany(self._sql(sql), [tuple(p) for p in seq])
            else:
                self.conn.executemany(sql, seq)

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        with self._lock:
            cur = self.conn.execute(self._sql(sql), tuple(params))
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> dict | None:
        with self._lock:
            cur = self.conn.execute(self._sql(sql), tuple(params))
            row = cur.fetchone()
        return dict(row) if row else None

    def scalar(self, sql: str, params: Sequence[Any] = (), default: Any = None) -> Any:
        row = self.query_one(sql, params)
        if not row:
            return default
        v = next(iter(row.values()))
        return default if v is None else v

    @contextmanager
    def transaction(self) -> Iterator["Database"]:
        with self._lock:
            outer = self._tx_depth == 0
            if outer:
                self.conn.execute("BEGIN")
            self._tx_depth += 1
            try:
                yield self
            except BaseException:
                self._tx_depth -= 1
                if outer:
                    self.conn.execute("ROLLBACK")
                raise
            else:
                self._tx_depth -= 1
                if outer:
                    self.conn.execute("COMMIT")

    def in_clause(self, values: Sequence[Any]) -> str:
        return ",".join("?" for _ in values) or "NULL"

    # -- migrations --------------------------------------------------------
    def migrate(self) -> list[str]:
        self.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at "
            + _DIALECT_SUBST[self.dialect]["float"] + ")"
        )
        done = {r["version"] for r in self.query("SELECT version FROM schema_migrations")}
        applied = []
        for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if f.stem in done:
                continue
            sql = f.read_text(encoding="utf-8")
            for k, v in _DIALECT_SUBST[self.dialect].items():
                sql = sql.replace("{" + k + "}", v)
            with self.transaction():
                for stmt in _split_sql(sql):
                    self.conn.execute(stmt)
                self.execute("INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)", (f.stem, time.time()))
            applied.append(f.stem)
        return applied

    def size_bytes(self) -> int:
        if self.dialect == "sqlite" and self.path and self.path != ":memory:":
            total = 0
            for suffix in ("", "-wal", "-shm"):
                p = Path(self.path + suffix)
                if p.exists():
                    total += p.stat().st_size
            return total
        if self.dialect == "postgres":
            return int(self.scalar("SELECT pg_database_size(current_database()) AS s", default=0))
        return 0

    def backup(self, dest: Path) -> Path:
        """Sauvegarde à chaud (SQLite). Pour PostgreSQL, utiliser pg_dump (voir DEPLOYMENT.md)."""
        if self.dialect != "sqlite":
            raise RuntimeError("Sauvegarde intégrée disponible pour SQLite uniquement ; utilisez pg_dump pour PostgreSQL.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            target = sqlite3.connect(str(dest))
            try:
                self.conn.backup(target)
            finally:
                target.close()
        return dest

    def close(self) -> None:
        with self._lock:
            self.conn.close()


def _split_sql(sql: str) -> list[str]:
    # Commentaires retirés AVANT le découpage : un « ; » dans un commentaire coupait une instruction.
    sql = "\n".join(ln for ln in sql.splitlines() if not ln.strip().startswith("--"))
    out = []
    for stmt in sql.split(";"):
        s = stmt.strip()
        if s:
            out.append(s)
    return out


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        from .config import get_settings

        _db = Database(get_settings().db_url)
        _db.migrate()
    return _db


def set_db(db: Database | None) -> None:
    global _db
    _db = db
