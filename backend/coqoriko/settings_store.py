"""Paramètres dynamiques persistés en base (modifiables depuis COQORIKO Console)."""
from __future__ import annotations

import json
import time
from typing import Any

from .db import Database


def get_setting(db: Database, key: str, default: Any = None) -> Any:
    row = db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except ValueError:
        return default


def set_setting(db: Database, key: str, value: Any) -> None:
    db.execute(
        "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (key, json.dumps(value, ensure_ascii=False), time.time()),
    )


def audit(db: Database, username: str | None, action: str, detail: Any = None) -> None:
    db.execute(
        "INSERT INTO audit_log(ts, username, action, detail) VALUES (?, ?, ?, ?)",
        (time.time(), username, action, json.dumps(detail, ensure_ascii=False) if detail is not None else None),
    )
