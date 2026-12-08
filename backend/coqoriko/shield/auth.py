"""COQORIKO Shield — authentification de l'administration.

* Mots de passe : scrypt (stdlib) salé, paramètres N=2^15, r=8, p=1.
* Double authentification : TOTP RFC 6238 (SHA-1, 6 chiffres, 30 s), implémentation stdlib.
* Sessions : jeton aléatoire 256 bits en cookie HttpOnly/SameSite=Strict, stocké haché (SHA-256).
* CSRF : jeton par session, exigé dans l'en-tête X-CSRF-Token pour toute requête modifiante.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from ..db import Database

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
LOCK_THRESHOLD = 5
LOCK_SECONDS = 15 * 60


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Le mot de passe doit contenir au moins 12 caractères.")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=64 * 1024 * 1024, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                              maxmem=64 * 1024 * 1024, dklen=len(bytes.fromhex(dk)))
        return hmac.compare_digest(calc, bytes.fromhex(dk))
    except (ValueError, TypeError):
        return False


# -- TOTP -----------------------------------------------------------------
def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _b32decode(secret: str) -> bytes:
    s = secret.upper().replace(" ", "")
    return base64.b32decode(s + "=" * (-len(s) % 8))


def totp(secret: str, at: float | None = None, step: int = 30, digits: int = 6) -> str:
    counter = int((at if at is not None else time.time()) // step)
    mac = hmac.new(_b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, at: float | None = None) -> bool:
    if not code or not code.strip().isdigit():
        return False
    now = at if at is not None else time.time()
    return any(hmac.compare_digest(totp(secret, now + i * 30), code.strip()) for i in range(-window, window + 1))


def totp_uri(secret: str, username: str, issuer: str = "COQORIKO") -> str:
    return f"otpauth://totp/{quote(issuer)}:{quote(username)}?secret={secret}&issuer={quote(issuer)}"


# -- Utilisateurs et sessions ----------------------------------------------
def create_admin(db: Database, username: str, password: str, role: str = "admin", with_totp: bool = True) -> dict:
    if role not in ("admin", "operator", "viewer"):
        raise ValueError("rôle inconnu")
    secret = new_totp_secret() if with_totp else None
    db.execute(
        "INSERT INTO admin_users(username, password_hash, totp_secret, role, created_at) VALUES (?, ?, ?, ?, ?)",
        (username, hash_password(password), secret, role, time.time()),
    )
    return {"username": username, "role": role, "totp_secret": secret, "totp_uri": totp_uri(secret, username) if secret else None}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db: Database, username: str, password: str, code: str | None, require_mfa: bool) -> dict | None:
    """Renvoie l'utilisateur si les identifiants sont valides. Applique un verrouillage progressif."""
    user = db.query_one("SELECT * FROM admin_users WHERE username = ?", (username,))
    now = time.time()
    if not user:
        verify_password(password, "scrypt$32768$8$1$" + "00" * 16 + "$" + "00" * 32)  # temps constant
        return None
    if (user.get("locked_until") or 0) > now:
        return None
    ok = verify_password(password, user["password_hash"])
    if ok and (user.get("totp_secret") or require_mfa):
        ok = bool(user.get("totp_secret")) and verify_totp(user["totp_secret"], code or "")
    if not ok:
        fails = (user.get("failed_logins") or 0) + 1
        locked = now + LOCK_SECONDS if fails >= LOCK_THRESHOLD else 0
        db.execute("UPDATE admin_users SET failed_logins = ?, locked_until = ? WHERE id = ?",
                   (0 if locked else fails, locked, user["id"]))
        return None
    db.execute("UPDATE admin_users SET failed_logins = 0, locked_until = 0, last_login_at = ? WHERE id = ?", (now, user["id"]))
    return user


def create_session(db: Database, user_id: int, ttl: int) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    now = time.time()
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    db.execute("INSERT INTO sessions(token_hash, user_id, csrf_token, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
               (_token_hash(token), user_id, csrf, now, now + ttl))
    return token, csrf


def get_session(db: Database, token: str | None) -> dict | None:
    if not token:
        return None
    row = db.query_one(
        "SELECT s.csrf_token, s.expires_at, u.id AS user_id, u.username, u.role FROM sessions s "
        "JOIN admin_users u ON u.id = s.user_id WHERE s.token_hash = ?",
        (_token_hash(token),),
    )
    if not row or row["expires_at"] < time.time():
        return None
    return row


def delete_session(db: Database, token: str | None) -> None:
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
