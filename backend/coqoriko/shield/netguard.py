"""COQORIKO Shield — protection SSRF du robot d'exploration.

Principes :
* seuls les schémas http/https et les ports autorisés sont acceptés ;
* toute adresse IP non routable publiquement est refusée (réseaux privés, boucle locale,
  lien local — dont 169.254.169.254 utilisé par les services de métadonnées cloud —,
  CGNAT, multicast, réservées, IPv6 ULA, IPv4 encapsulée dans IPv6…) ;
* la vérification se fait **au moment de la résolution DNS utilisée pour la connexion**
  (résolveur personnalisé), ce qui empêche les attaques par changement de résolution
  DNS (DNS rebinding) entre la vérification et la connexion ;
* chaque redirection est revalidée (voir ``bot/fetcher.py``).
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from aiohttp.abc import AbstractResolver
from aiohttp.resolver import DefaultResolver


class BlockedDestination(Exception):
    """Destination refusée par la politique réseau."""


_EXTRA_BLOCKED = [
    ipaddress.ip_network(n)
    for n in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
        "192.0.0.0/24", "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24",
        "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
        "::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8", "64:ff9b::/96", "100::/64", "2001:db8::/32",
    )
]

_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata", "metadata.google.internal", "instance-data"}


def ip_is_public(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip_is_public(str(ip.ipv4_mapped))
        if ip.sixtofour is not None:
            return ip_is_public(str(ip.sixtofour))
        if ip.teredo is not None:
            return False
    if not ip.is_global:
        return False
    return not any(ip in net for net in _EXTRA_BLOCKED if net.version == ip.version)


class NetPolicy:
    def __init__(self, allowed_ports=(80, 443), allow_private_hosts=()):
        self.allowed_ports = set(allowed_ports)
        # entrées "hôte" ou "hôte:port" explicitement autorisées (tests/dev uniquement)
        self.allow_private = {h.lower() for h in allow_private_hosts}

    def _explicitly_allowed(self, host: str, port: int | None) -> bool:
        host = host.lower().strip("[]")
        return host in self.allow_private or (port is not None and f"{host}:{port}" in self.allow_private)

    def check_url(self, url: str) -> None:
        """Vérifie syntaxiquement une URL avant toute requête."""
        try:
            parts = urlsplit(url)
        except ValueError as e:
            raise BlockedDestination(f"URL invalide : {e}") from e
        if parts.scheme not in ("http", "https"):
            raise BlockedDestination(f"schéma interdit : {parts.scheme}")
        if parts.username or parts.password:
            raise BlockedDestination("identifiants dans l'URL interdits")
        host = (parts.hostname or "").lower()
        if not host:
            raise BlockedDestination("hôte manquant")
        try:
            port = parts.port or (443 if parts.scheme == "https" else 80)
        except ValueError as e:
            raise BlockedDestination("port invalide") from e
        if self._explicitly_allowed(host, port):
            return
        if port not in self.allowed_ports:
            raise BlockedDestination(f"port interdit : {port}")
        if host in _BLOCKED_HOSTNAMES or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
            raise BlockedDestination(f"nom d'hôte interne interdit : {host}")
        try:
            ipaddress.ip_address(host)
            if not ip_is_public(host):
                raise BlockedDestination(f"adresse IP non publique : {host}")
        except ValueError:
            pass  # nom de domaine : vérifié à la résolution

    def filter_addresses(self, host: str, port: int, addrs: list[dict]) -> list[dict]:
        if self._explicitly_allowed(host, port):
            return addrs
        ok = [a for a in addrs if ip_is_public(a["host"])]
        if not ok:
            raise BlockedDestination(f"{host} résout vers des adresses non publiques uniquement")
        return ok


class GuardedResolver(AbstractResolver):
    """Résolveur aiohttp qui ne renvoie que des adresses autorisées par la politique."""

    def __init__(self, policy: NetPolicy):
        self.policy = policy
        self._inner = DefaultResolver()

    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_INET):
        addrs = await self._inner.resolve(host, port, family)
        return self.policy.filter_addresses(host, port, list(addrs))

    async def close(self) -> None:
        await self._inner.close()
