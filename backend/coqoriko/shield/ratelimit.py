"""Limitation de débit en mémoire (seau à jetons par client).

Les adresses IP ne sont jamais stockées en clair : la clé est un HMAC tronqué
renouvelé à chaque redémarrage du processus.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time


class RateLimiter:
    def __init__(self, per_minute: int, burst: int | None = None, max_keys: int = 100_000):
        self.rate = per_minute / 60.0
        self.capacity = float(burst or max(per_minute // 2, 10))
        self.max_keys = max_keys
        self._salt = secrets.token_bytes(16)
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def _key(self, ident: str) -> str:
        return hmac.new(self._salt, ident.encode(), hashlib.sha256).hexdigest()[:24]

    def allow(self, ident: str, cost: float = 1.0) -> bool:
        k = self._key(ident)
        now = time.monotonic()
        with self._lock:
            tokens, ts = self._buckets.get(k, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - ts) * self.rate)
            if tokens < cost:
                self._buckets[k] = (tokens, now)
                return False
            self._buckets[k] = (tokens - cost, now)
            if len(self._buckets) > self.max_keys:
                # purge des seaux pleins (clients inactifs)
                for kk in [kk for kk, (t, s) in self._buckets.items() if now - s > 600][: self.max_keys // 2]:
                    self._buckets.pop(kk, None)
            return True
