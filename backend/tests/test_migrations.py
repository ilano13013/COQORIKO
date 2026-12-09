"""Migration 0002 : graphe de liens indexé par empreinte, données existantes conservées."""
from __future__ import annotations

import shutil

from coqoriko import db as dbmod
from coqoriko.db import Database, url_hash


def test_url_hash_is_stable_signed_64_bits():
    # Valeur de référence : identique au calcul PostgreSQL ('x' || substr(md5(u),1,16))::bit(64)::bigint
    assert url_hash("https://example.fr/a") == 5435757170930158117
    for u in ("https://a.fr/", "https://b.fr/x?y=1", "https://é.fr/ü"):
        assert -(1 << 63) <= url_hash(u) < (1 << 63)


def test_upgrade_from_0001_keeps_links(tmp_path, monkeypatch):
    only_first = tmp_path / "mig"
    only_first.mkdir()
    shutil.copy(dbmod.MIGRATIONS_DIR / "0001_initial.sql", only_first)
    path = tmp_path / "old.db"
    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", only_first)
    old = Database(f"sqlite:///{path}")
    assert old.migrate() == ["0001_initial"]
    old.executemany(
        "INSERT INTO links(src_doc_id, dst_url, anchor, nofollow, internal) VALUES (?, ?, ?, ?, ?)",
        [(1, "https://a.fr/p", "Page A", 0, 1), (2, "https://a.fr/p", "Autre", 0, 0), (2, "https://b.fr/", "B", 1, 0)],
    )
    old.close()

    monkeypatch.undo()
    new = Database(f"sqlite:///{path}")
    assert "0002_compact_links_postings" in new.migrate()
    rows = new.query("SELECT src_doc_id, anchor FROM links WHERE dst_hash = ? AND dst_url = ? ORDER BY src_doc_id",
                     (url_hash("https://a.fr/p"), "https://a.fr/p"))
    assert [(r["src_doc_id"], r["anchor"]) for r in rows] == [(1, "Page A"), (2, "Autre")]
    assert new.scalar("SELECT COUNT(*) AS n FROM links", default=0) == 3
