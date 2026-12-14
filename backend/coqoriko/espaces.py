"""« Moteur pour votre site » : espaces clients.

Un espace = un client (mairie, entreprise, association…) avec :
- ses domaines : la recherche ne renvoie que des pages de ces sites (sous-domaines compris) ;
- une clé publique, placée dans le widget du site du client (elle n'est pas secrète : elle
  identifie l'espace, comme l'identifiant d'un compteur ; la protection vient des domaines
  autorisés, des origines autorisées et du quota) ;
- les origines (adresses de sites) autorisées à appeler la recherche depuis un navigateur ;
- un quota mensuel facultatif et un compteur de recherches par mois, pour la facturation.

Aucune donnée sur les visiteurs n'est conservée : ni adresse IP, ni requête, ni cookie.
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from .db import Database

HOST_RE = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:\d{1,5})?$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
CLE_RE = re.compile(r"^cq_[A-Za-z0-9_-]{16,64}$")
MAX_DOMAINES = 50


class EspaceInvalide(ValueError):
    pass


def normalize_host(value: str) -> str:
    """« https://www.Mairie-Exemple.fr/accueil » → « mairie-exemple.fr ». Le « www. » est retiré :
    les sous-domaines sont toujours inclus, donc www.mairie-exemple.fr reste couvert."""
    v = (value or "").strip().lower()
    if not v:
        raise EspaceInvalide("domaine vide")
    if "://" not in v:
        v = "http://" + v
    parts = urlsplit(v)
    host = parts.hostname or ""
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as e:
        raise EspaceInvalide(f"domaine invalide : {value}") from e
    if host.startswith("www."):
        host = host[4:]
    try:
        port = parts.port
    except ValueError as e:
        raise EspaceInvalide(f"port invalide : {value}") from e
    if port:
        host = f"{host}:{port}"
    if not HOST_RE.match(host):
        raise EspaceInvalide(f"domaine invalide : {value}")
    return host


def normalize_origin(value: str) -> str:
    """« https://www.mairie.fr/page » → « https://www.mairie.fr »."""
    v = (value or "").strip()
    parts = urlsplit(v)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise EspaceInvalide(f"origine invalide (attendu : https://exemple.fr) : {value}")
    host = parts.hostname.encode("idna").decode("ascii").lower()
    try:
        port = parts.port
    except ValueError as e:
        raise EspaceInvalide(f"port invalide : {value}") from e
    return f"{parts.scheme}://{host}" + (f":{port}" if port else "")


def default_origins(domaines: list[str]) -> list[str]:
    out: list[str] = []
    for d in domaines:
        for o in (f"https://{d}", f"https://www.{d}"):
            if o not in out:
                out.append(o)
    return out


def seed_urls(esp: "Espace") -> list[str]:
    """Pages d'accueil à explorer en priorité pour un espace (avec « www. » pour un domaine nu)."""
    out = []
    for d in esp.domaines:
        out.append(f"https://{d}/")
        if d.split(":")[0].count(".") == 1:
            out.append(f"https://www.{d}/")
    return out


def host_matches(domain: str, hosts: tuple[str, ...]) -> bool:
    """Le domaine d'un document (éventuellement avec port) appartient-il à l'un des hôtes ?"""
    d = (domain or "").lower()
    bare = d.split(":")[0]
    for h in hosts:
        if d == h or bare == h or d.endswith("." + h) or bare.endswith("." + h):
            return True
    return False


def domain_sql(hosts: tuple[str, ...], col: str = "domain") -> tuple[str, list[str]]:
    """Condition SQL équivalente à host_matches (sur la colonne ``col``)."""
    conds, params = [], []
    for h in hosts:
        conds.append(f"{col} = ? OR {col} LIKE ?")
        params += [h, "%." + h]
        if ":" not in h:
            conds.append(f"{col} LIKE ? OR {col} LIKE ?")
            params += [h + ":%", "%." + h + ":%"]
    return "(" + " OR ".join(conds) + ")", params


def month(ts: float | None = None) -> str:
    return time.strftime("%Y-%m", time.gmtime(ts or time.time()))


@dataclass(frozen=True)
class Espace:
    id: int
    cle: str
    nom: str
    domaines: tuple[str, ...]
    origines: tuple[str, ...]
    couleur: str
    quota_mensuel: int | None
    actif: bool
    created_at: float

    @classmethod
    def from_row(cls, r: dict) -> "Espace":
        return cls(int(r["id"]), r["cle"], r["nom"], tuple(x for x in r["domaines"].split("\n") if x),
                   tuple(x for x in (r["origines"] or "").split("\n") if x), r["couleur"],
                   int(r["quota_mensuel"]) if r.get("quota_mensuel") is not None else None, bool(r["actif"]),
                   float(r["created_at"]))

    def public(self) -> dict:
        return {"nom": self.nom, "couleur": self.couleur, "domaines": list(self.domaines)}

    def to_dict(self) -> dict:
        return {"id": self.id, "cle": self.cle, "nom": self.nom, "domaines": list(self.domaines),
                "origines": list(self.origines), "couleur": self.couleur, "quota_mensuel": self.quota_mensuel,
                "actif": self.actif, "created_at": self.created_at}


class Espaces:
    """Accès aux espaces clients, avec un petit cache et un compteur d'usage tamponné
    (une écriture en base toutes les quelques secondes, pas une par recherche)."""

    def __init__(self, db: Database, cache_ttl: float = 30.0, flush_every: float = 10.0):
        self.db = db
        self.cache_ttl = cache_ttl
        self.flush_every = flush_every
        self._cache: dict[str, tuple[float, Espace | None]] = {}
        self._pending: dict[tuple[int, str], int] = {}
        self._last_flush = time.monotonic()
        self._lock = threading.Lock()

    # -------------------------------------------------------------- lecture
    def by_key(self, cle: str) -> Espace | None:
        if not CLE_RE.match(cle or ""):
            return None
        now = time.monotonic()
        hit = self._cache.get(cle)
        if hit and now - hit[0] < self.cache_ttl:
            return hit[1]
        row = self.db.query_one("SELECT * FROM espaces WHERE cle = ?", (cle,))
        esp = Espace.from_row(row) if row else None
        self._cache[cle] = (now, esp)
        return esp

    def get(self, ident: int | str) -> Espace | None:
        if isinstance(ident, int) or str(ident).isdigit():
            row = self.db.query_one("SELECT * FROM espaces WHERE id = ?", (int(ident),))
        else:
            row = self.db.query_one("SELECT * FROM espaces WHERE cle = ?", (str(ident),))
        return Espace.from_row(row) if row else None

    def list(self) -> list[Espace]:
        return [Espace.from_row(r) for r in self.db.query("SELECT * FROM espaces ORDER BY created_at DESC")]

    # ------------------------------------------------------------- écriture
    def _validate(self, nom: str | None, domaines: list[str] | None, origines: list[str] | None,
                  couleur: str | None, quota: int | None) -> dict:
        out: dict = {}
        if nom is not None:
            nom = nom.strip()
            if not 1 <= len(nom) <= 120:
                raise EspaceInvalide("nom : 1 à 120 caractères")
            out["nom"] = nom
        if domaines is not None:
            hosts = list(dict.fromkeys(normalize_host(d) for d in domaines if d.strip()))
            if not hosts:
                raise EspaceInvalide("au moins un domaine est requis")
            if len(hosts) > MAX_DOMAINES:
                raise EspaceInvalide(f"au plus {MAX_DOMAINES} domaines")
            out["domaines"] = hosts
        if origines is not None:
            out["origines"] = list(dict.fromkeys(normalize_origin(o) for o in origines if o.strip()))
        if couleur is not None:
            if not COLOR_RE.match(couleur):
                raise EspaceInvalide("couleur : format #RRVVBB attendu")
            out["couleur"] = couleur.lower()
        if quota is not None and quota < 0:
            raise EspaceInvalide("quota : nombre positif attendu (0 = aucun quota)")
        return out

    def create(self, nom: str, domaines: list[str], origines: list[str] | None = None, couleur: str = "#002395",
               quota_mensuel: int | None = None) -> Espace:
        v = self._validate(nom, domaines, origines, couleur, quota_mensuel)
        origs = v.get("origines") or default_origins(v["domaines"])
        cle = "cq_" + secrets.token_urlsafe(18)
        self.db.insert(
            "INSERT INTO espaces(cle, nom, domaines, origines, couleur, quota_mensuel, actif, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (cle, v["nom"], "\n".join(v["domaines"]), "\n".join(origs), v["couleur"], quota_mensuel or None, time.time()))
        return self.get(cle)  # type: ignore[return-value]

    def update(self, ident: int | str, *, nom: str | None = None, domaines: list[str] | None = None,
               origines: list[str] | None = None, couleur: str | None = None, quota_mensuel: int | None = None,
               actif: bool | None = None, nouvelle_cle: bool = False) -> Espace:
        esp = self.get(ident)
        if not esp:
            raise KeyError(ident)
        v = self._validate(nom, domaines, origines, couleur, quota_mensuel)
        sets, params = [], []
        for k in ("nom", "couleur"):
            if k in v:
                sets.append(f"{k} = ?")
                params.append(v[k])
        for k in ("domaines", "origines"):
            if k in v:
                sets.append(f"{k} = ?")
                params.append("\n".join(v[k]))
        if quota_mensuel is not None:
            sets.append("quota_mensuel = ?")
            params.append(quota_mensuel or None)
        if actif is not None:
            sets.append("actif = ?")
            params.append(1 if actif else 0)
        if nouvelle_cle:
            sets.append("cle = ?")
            params.append("cq_" + secrets.token_urlsafe(18))
        if sets:
            self.db.execute(f"UPDATE espaces SET {', '.join(sets)} WHERE id = ?", (*params, esp.id))
        self._cache.clear()
        return self.get(esp.id)  # type: ignore[return-value]

    def delete(self, ident: int | str) -> bool:
        esp = self.get(ident)
        if not esp:
            return False
        self.flush()
        self.db.execute("DELETE FROM espaces_usage WHERE espace_id = ?", (esp.id,))
        self.db.execute("DELETE FROM espaces WHERE id = ?", (esp.id,))
        self._cache.clear()
        return True

    # ---------------------------------------------------------------- usage
    def record(self, esp: Espace) -> None:
        with self._lock:
            k = (esp.id, month())
            self._pending[k] = self._pending.get(k, 0) + 1
            due = time.monotonic() - self._last_flush >= self.flush_every
        if due:
            self.flush()

    def flush(self) -> None:
        with self._lock:
            pending, self._pending = self._pending, {}
            self._last_flush = time.monotonic()
        for (eid, mois), n in pending.items():
            try:
                self.db.execute(
                    "INSERT INTO espaces_usage(espace_id, mois, recherches) VALUES (?, ?, ?) "
                    "ON CONFLICT(espace_id, mois) DO UPDATE SET recherches = espaces_usage.recherches + excluded.recherches",
                    (eid, mois, n))
            except Exception:
                # espace supprimé entre-temps : son compteur disparaît avec lui
                if self.db.query_one("SELECT id FROM espaces WHERE id = ?", (eid,)):
                    raise

    def used(self, esp: Espace, mois: str | None = None) -> int:
        mois = mois or month()
        n = int(self.db.scalar("SELECT recherches FROM espaces_usage WHERE espace_id = ? AND mois = ?",
                               (esp.id, mois), default=0))
        with self._lock:
            return n + self._pending.get((esp.id, mois), 0)

    def usage(self, esp: Espace, months: int = 12) -> list[dict]:
        self.flush()
        return self.db.query("SELECT mois, recherches FROM espaces_usage WHERE espace_id = ? ORDER BY mois DESC LIMIT ?",
                             (esp.id, months))

    def over_quota(self, esp: Espace) -> bool:
        return bool(esp.quota_mensuel) and self.used(esp) >= (esp.quota_mensuel or 0)

    def documents(self, esp: Espace) -> int:
        cond, params = domain_sql(esp.domaines)
        return int(self.db.scalar(f"SELECT COUNT(*) AS n FROM documents WHERE indexed_at IS NOT NULL AND {cond}",
                                  params, default=0))
