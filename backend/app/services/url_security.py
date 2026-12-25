from __future__ import annotations

import ipaddress
import socket
from typing import Callable, List, Tuple
from urllib.parse import urlparse

ALLOWED_SCHEMES = {"http", "https"}

# Extra reserved ranges beyond Python's is_private / is_loopback / is_link_local
_EXTRA_BLOCKED_NETS = [
    ipaddress.ip_network("100.64.0.0/10"),   # CGNAT
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local & Cloud Metadata
    ipaddress.ip_network("0.0.0.0/8"),       # "This" network
    ipaddress.ip_network("fe80::/10"),       # IPv6 link-local
    ipaddress.ip_network("fc00::/7"),        # IPv6 ULA
]


class UrlSecurityError(ValueError):
    def __init__(self, status_code: str, message: str):
        super().__init__(message)
        self.status_code = status_code


def is_ip_blocked(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True

    for net in _EXTRA_BLOCKED_NETS:
        if ip_obj in net:
            return True
    return False


def default_dns_resolver(hostname: str) -> List[str]:
    infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    ips: List[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in ips:
            ips.append(addr)
    return ips


def validate_url_and_dns(
    url: str,
    resolver: Callable[[str], List[str]] = default_dns_resolver,
) -> Tuple[str, List[str]]:
    """
    Validate URL scheme, hostname, and resolved IPs against SSRF/private/metadata blocklists.
    Returns (normalized_hostname, validated_ips).
    """
    raw = (url or "").strip()
    if not raw:
        raise UrlSecurityError("invalid_url", "URL is empty.")

    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UrlSecurityError(
            "invalid_url",
            f"Blocked URL scheme '{parsed.scheme or 'none'}'. Only http and https are permitted.",
        )

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise UrlSecurityError("invalid_url", "URL has no valid hostname.")

    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise UrlSecurityError(
            "blocked_ssrf",
            f"Blocked internal/localhost hostname '{host}'.",
        )

    # Check if host is directly an IP literal
    is_ip_literal = False
    try:
        ipaddress.ip_address(host)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if is_ip_blocked(host):
            raise UrlSecurityError(
                "blocked_ssrf",
                f"Blocked private, loopback, or metadata IP address '{host}'.",
            )
        return host, [host]

    # Resolve DNS once and validate all returned IPs (prevents DNS rebinding to private IPs)
    try:
        ips = resolver(host)
    except Exception as exc:
        raise UrlSecurityError("dns_failure", f"DNS resolution failed for '{host}': {exc}") from exc

    if not ips:
        raise UrlSecurityError("dns_failure", f"No DNS records resolved for '{host}'.")

    for ip in ips:
        if is_ip_blocked(ip):
            raise UrlSecurityError(
                "blocked_ssrf",
                f"Hostname '{host}' resolved to blocked internal/private IP '{ip}'.",
            )

    return host, ips


def validate_redirect_chain(
    redirect_urls: List[str],
    max_redirects: int = 5,
    resolver: Callable[[str], List[str]] = default_dns_resolver,
) -> None:
    if len(redirect_urls) > max_redirects:
        raise UrlSecurityError(
            "redirect_limit_exceeded",
            f"Redirect chain exceeded maximum of {max_redirects} hops.",
        )
    for hop_url in redirect_urls:
        validate_url_and_dns(hop_url, resolver=resolver)
