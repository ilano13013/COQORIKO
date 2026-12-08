"""Détection des doublons exacts (SHA-256 du texte normalisé) et des quasi-doublons (SimHash 64 bits)."""
from __future__ import annotations

import hashlib

from ..text import fold, words


def content_hash(text: str) -> str:
    norm = " ".join(fold(w) for w in words(text))
    return hashlib.sha256(norm.encode()).hexdigest()


def _h64(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "big")


def simhash(text: str, shingle: int = 3, max_tokens: int = 5000) -> int:
    toks = [fold(w) for w in words(text)][:max_tokens]
    if not toks:
        return 0
    v = [0] * 64
    grams = [" ".join(toks[i:i + shingle]) for i in range(max(1, len(toks) - shingle + 1))]
    for g in grams:
        h = _h64(g)
        for i in range(64):
            v[i] += 1 if (h >> i) & 1 else -1
    out = 0
    for i in range(64):
        if v[i] > 0:
            out |= 1 << i
    return out


def to_signed(h: int) -> int:
    """Conversion en entier signé 64 bits (stockage SQL BIGINT)."""
    return h - (1 << 64) if h >= (1 << 63) else h


def to_unsigned(h: int) -> int:
    return h + (1 << 64) if h < 0 else h


def bands(h: int) -> list[tuple[int, int]]:
    h = to_unsigned(h)
    return [(i, (h >> (16 * i)) & 0xFFFF) for i in range(4)]


def hamming(a: int, b: int) -> int:
    return bin(to_unsigned(a) ^ to_unsigned(b)).count("1")
