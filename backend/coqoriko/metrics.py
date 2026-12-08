"""Métriques réelles : latence des recherches, activité du robot, ressources système.

Aucune requête brute n'est conservée : seuls des agrégats horaires (nombre, résultats nuls,
histogramme de latence) sont stockés.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from collections import deque

from .db import Database

BUCKETS = [2, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 500, 750, 1000, 2000, 5000, float("inf")]


def percentile(sorted_vals: list[float], p: float) -> float | None:
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(sorted_vals) - 1)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo), 2)


def hist_percentile(hist: list[int], p: float) -> float | None:
    total = sum(hist)
    if not total:
        return None
    target = total * p
    acc = 0
    for i, c in enumerate(hist):
        acc += c
        if acc >= target:
            return BUCKETS[i] if BUCKETS[i] != float("inf") else 5000.0
    return None


class SearchMetrics:
    def __init__(self, db: Database, window: int = 10_000):
        self.db = db
        self.recent: deque[float] = deque(maxlen=window)
        self._pending: dict[int, list] = {}
        self._lock = threading.Lock()
        self._last_flush = time.time()

    def record(self, ms: float, zero: bool) -> None:
        hour = int(time.time() // 3600) * 3600
        with self._lock:
            self.recent.append(ms)
            agg = self._pending.setdefault(hour, [0, 0, 0.0, [0] * len(BUCKETS)])
            agg[0] += 1
            agg[1] += 1 if zero else 0
            agg[2] += ms
            for i, b in enumerate(BUCKETS):
                if ms <= b:
                    agg[3][i] += 1
                    break
        if time.time() - self._last_flush > 10:
            self.flush()

    def flush(self) -> None:
        with self._lock:
            pending, self._pending = self._pending, {}
            self._last_flush = time.time()
        for hour, (n, z, total, hist) in pending.items():
            row = self.db.query_one("SELECT searches, zero_results, total_ms, histogram FROM search_stats WHERE hour = ?", (hour,))
            if row:
                old = json.loads(row["histogram"] or "[]") or [0] * len(BUCKETS)
                hist = [a + b for a, b in zip(old, hist)]
                self.db.execute("UPDATE search_stats SET searches = ?, zero_results = ?, total_ms = ?, histogram = ? WHERE hour = ?",
                                (row["searches"] + n, row["zero_results"] + z, row["total_ms"] + total, json.dumps(hist), hour))
            else:
                self.db.execute("INSERT INTO search_stats(hour, searches, zero_results, total_ms, histogram) VALUES (?, ?, ?, ?, ?)",
                                (hour, n, z, total, json.dumps(hist)))

    def summary(self) -> dict:
        self.flush()
        vals = sorted(self.recent)
        since = time.time() - 86400
        rows = self.db.query("SELECT searches, zero_results, total_ms, histogram FROM search_stats WHERE hour >= ?", (since,))
        n = sum(r["searches"] for r in rows)
        z = sum(r["zero_results"] for r in rows)
        hist = [0] * len(BUCKETS)
        for r in rows:
            for i, c in enumerate(json.loads(r["histogram"] or "[]")):
                hist[i] += c
        return {
            "fenetre_recente": len(vals),
            "p50_ms": percentile(vals, 0.5), "p95_ms": percentile(vals, 0.95), "p99_ms": percentile(vals, 0.99),
            "moyenne_ms": round(sum(vals) / len(vals), 2) if vals else None,
            "recherches_24h": n, "sans_resultat_24h": z,
            "taux_sans_resultat_24h": round(z / n, 4) if n else None,
            "p95_24h_ms_borne": hist_percentile(hist, 0.95),
        }


_cpu_prev: tuple[float, float] | None = None


def system_metrics(data_dir: str, db: Database) -> dict:
    """Lecture directe de /proc (Linux). Renvoie None pour les valeurs indisponibles."""
    global _cpu_prev
    out: dict = {"cpu_pct": None, "ram_total_mo": None, "ram_utilisee_mo": None, "processus_rss_mo": None,
                 "reseau_rx_mo": None, "reseau_tx_mo": None, "charge_1min": None}
    try:
        with open("/proc/stat") as f:
            parts = [float(x) for x in f.readline().split()[1:]]
        idle, total = parts[3] + (parts[4] if len(parts) > 4 else 0), sum(parts)
        if _cpu_prev:
            di, dt = idle - _cpu_prev[0], total - _cpu_prev[1]
            out["cpu_pct"] = round(100 * (1 - di / dt), 1) if dt > 0 else None
        _cpu_prev = (idle, total)
    except (OSError, ValueError, IndexError):
        pass
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.strip().split()[0])
        out["ram_total_mo"] = round(mem["MemTotal"] / 1024)
        out["ram_utilisee_mo"] = round((mem["MemTotal"] - mem.get("MemAvailable", mem.get("MemFree", 0))) / 1024)
    except (OSError, KeyError, ValueError):
        pass
    try:
        with open(f"/proc/{os.getpid()}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    out["processus_rss_mo"] = round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    try:
        rx = tx = 0
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                name, data = line.split(":", 1)
                if name.strip() == "lo":
                    continue
                cols = data.split()
                rx += int(cols[0])
                tx += int(cols[8])
        out["reseau_rx_mo"] = round(rx / 1e6, 1)
        out["reseau_tx_mo"] = round(tx / 1e6, 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        out["charge_1min"] = os.getloadavg()[0]
    except OSError:
        pass
    du = shutil.disk_usage(data_dir)
    out["disque_libre_go"] = round(du.free / 1e9, 1)
    out["base_donnees_mo"] = round(db.size_bytes() / 1e6, 2)
    return out
