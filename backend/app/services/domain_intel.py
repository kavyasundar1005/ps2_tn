from __future__ import annotations

import socket
import ssl
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import dns.resolver
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import AuditLog, Domain, DomainIntelligence

CDN_NS_HINTS = {
    "cloudflare.com": "Cloudflare",
    "awsdns": "Amazon CloudFront / Route53",
    "akam": "Akamai",
    "fastly": "Fastly",
    "azure-dns": "Microsoft Azure",
}


def _query_dns(domain_name: str, timeout: float = 4.0) -> Dict[str, List[str]]:
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    records: Dict[str, List[str]] = {"A": [], "AAAA": [], "MX": [], "NS": [], "CNAME": []}
    for rtype in records:
        try:
            answers = resolver.resolve(domain_name, rtype)
            records[rtype] = [str(r).rstrip(".") for r in answers]
        except Exception:
            records[rtype] = []
    return records


def _query_ssl(domain_name: str, timeout: float = 5.0) -> Dict[str, Any]:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((domain_name, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain_name) as ssock:
                cert = ssock.getpeercert()
                der = ssock.getpeercert(binary_form=True)
                import hashlib
                fp = hashlib.sha256(der).hexdigest() if der else None
                issuer_parts = dict(x[0] for x in cert.get("issuer", [])) if cert else {}
                issuer = issuer_parts.get("organizationName") or issuer_parts.get("commonName")
                return {
                    "https_available": True,
                    "ssl_issuer": issuer,
                    "ssl_valid_from": cert.get("notBefore") if cert else None,
                    "ssl_valid_to": cert.get("notAfter") if cert else None,
                    "ssl_fingerprint_sha256": fp,
                    "ssl_error": None,
                }
    except ssl.SSLCertVerificationError as exc:
        return {"https_available": False, "ssl_error": f"Certificate verification error: {exc}"}
    except Exception as exc:
        return {"https_available": False, "ssl_error": f"HTTPS unavailable: {exc}"}


def _query_rdap_domain(domain_name: str, timeout: float = 6.0) -> Dict[str, Any]:
    try:
        resp = httpx.get(f"https://rdap.org/domain/{domain_name}", timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        events = {ev.get("eventAction"): ev.get("eventDate") for ev in data.get("events", []) if isinstance(ev, dict)}
        creation = events.get("registration")
        expiry = events.get("expiration")
        age_days = None
        if creation:
            try:
                dt = datetime.fromisoformat(creation.replace("Z", "+00:00"))
                age_days = max(0, (datetime.now(timezone.utc) - dt).days)
            except Exception:
                pass

        registrar = None
        abuse_contact = None
        registrar_contact = None
        for ent in data.get("entities", []):
            roles = ent.get("roles", [])
            vcard = ent.get("vcardArray", [None, []])[1] if isinstance(ent.get("vcardArray"), list) and len(ent.get("vcardArray")) > 1 else []
            fn = next((item[3] for item in vcard if len(item) >= 4 and item[0] == "fn"), None)
            email = next((item[3] for item in vcard if len(item) >= 4 and item[0] == "email"), None)
            if "registrar" in roles:
                registrar = fn or registrar
                registrar_contact = email or registrar_contact
            if "abuse" in roles:
                abuse_contact = email or abuse_contact

        return {
            "registrar": registrar,
            "creation_date": creation,
            "expiry_date": expiry,
            "domain_age_days": age_days,
            "domain_status": data.get("status") or [],
            "abuse_contact": abuse_contact,
            "registrar_contact": registrar_contact,
            "rdap_raw": {"handle": data.get("handle"), "ldhName": data.get("ldhName")},
        }
    except Exception as exc:
        return {"rdap_error": str(exc)}


def _query_ip_asn(ip: str, timeout: float = 5.0) -> Dict[str, Any]:
    try:
        resp = httpx.get(f"https://rdap.arin.net/registry/ip/{ip}", timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        return {
            "hosting_provider": data.get("name"),
            "asn": data.get("handle"),
        }
    except Exception:
        return {}


def enrich_domain_intelligence(
    db: Session,
    domain_name: str,
    actor_name: str,
    force_refresh: bool = False,
    dns_fn: Callable[[str], Dict[str, List[str]]] = _query_dns,
    ssl_fn: Callable[[str], Dict[str, Any]] = _query_ssl,
    rdap_fn: Callable[[str], Dict[str, Any]] = _query_rdap_domain,
    ip_asn_fn: Callable[[str], Dict[str, Any]] = _query_ip_asn,
) -> DomainIntelligence:
    norm_dom = domain_name.strip().lower()
    dom = db.scalar(select(Domain).where(Domain.domain_name == norm_dom))
    if not dom:
        dom = Domain(domain_name=norm_dom)
        db.add(dom)
        db.flush()

    if not force_refresh:
        cached = db.scalar(
            select(DomainIntelligence)
            .where(DomainIntelligence.domain_id == dom.id)
            .order_by(DomainIntelligence.fetched_at.desc())
        )
        if cached and cached.fetched_at:
            age_secs = (datetime.now(timezone.utc) - cached.fetched_at.replace(tzinfo=timezone.utc)).total_seconds()
            if age_secs < 86400:
                return cached

    dns_res = dns_fn(norm_dom)
    ssl_res = ssl_fn(norm_dom)
    rdap_res = rdap_fn(norm_dom)

    resolved_ips = list(dict.fromkeys((dns_res.get("A") or []) + (dns_res.get("AAAA") or [])))
    primary_ip = resolved_ips[0] if resolved_ips else None
    asn_res = ip_asn_fn(primary_ip) if primary_ip else {}

    cdn_hints: List[str] = []
    for ns in dns_res.get("NS") or []:
        for hint, provider in CDN_NS_HINTS.items():
            if hint in ns.lower() and provider not in cdn_hints:
                cdn_hints.append(provider)

    any_success = bool(resolved_ips or rdap_res.get("registrar") or ssl_res.get("https_available"))
    if any_success and not rdap_res.get("rdap_error") and not ssl_res.get("ssl_error"):
        ret_status = "success"
    elif any_success:
        ret_status = "partial"
    else:
        ret_status = "unavailable"

    intel = DomainIntelligence(
        domain_id=dom.id,
        registrar=rdap_res.get("registrar"),
        creation_date=rdap_res.get("creation_date"),
        expiry_date=rdap_res.get("expiry_date"),
        domain_age_days=rdap_res.get("domain_age_days"),
        domain_status=rdap_res.get("domain_status"),
        abuse_contact=rdap_res.get("abuse_contact"),
        registrar_contact=rdap_res.get("registrar_contact"),
        dns_records=dns_res,
        resolved_ips=resolved_ips,
        hosting_ip=primary_ip,
        hosting_provider=asn_res.get("hosting_provider"),
        asn=asn_res.get("asn"),
        cdn_proxy_indicators=cdn_hints,
        ssl_issuer=ssl_res.get("ssl_issuer"),
        ssl_valid_from=ssl_res.get("ssl_valid_from"),
        ssl_valid_to=ssl_res.get("ssl_valid_to"),
        ssl_error=ssl_res.get("ssl_error"),
        https_available=ssl_res.get("https_available"),
        ssl_fingerprint_sha256=ssl_res.get("ssl_fingerprint_sha256"),
        source="Public DNS + RDAP + Direct TLS",
        retrieval_status=ret_status,
        whois_raw=rdap_res.get("rdap_raw"),
        fetched_at=datetime.now(timezone.utc),
    )
    db.add(intel)
    db.add(
        AuditLog(
            actor_name=actor_name,
            action="domain_intel_enriched",
            entity_type="domain",
            entity_id=dom.id,
            details={"domain": norm_dom, "retrieval_status": ret_status},
        )
    )
    db.commit()
    db.refresh(intel)
    return intel
