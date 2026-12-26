from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    AuditLog,
    Complaint,
    Domain,
    EvidenceItem,
    Website,
    WebsiteInspection,
)
from app.services.url_security import (
    UrlSecurityError,
    default_dns_resolver,
    validate_redirect_chain,
    validate_url_and_dns,
)

SUSPICIOUS_CLAIM_PATTERNS = [
    (re.compile(r"\b(?:kyc|aadhaar|pan)\s*(?:update|suspended|blocked|verify)\b", re.I), "Urgent KYC/identity verification claim"),
    (re.compile(r"\b(?:account|rc|sim|electricity)\s*(?:will\s*be\s*)?(?:blocked|suspended|disconnected)\b", re.I), "Coercive account/service suspension threat"),
    (re.compile(r"\bguaranteed\s*(?:return|profit|income)\b", re.I), "Guaranteed investment return claim"),
    (re.compile(r"\binstant\s*loan\s*(?:approved|without\s*documents)\b", re.I), "Unverified instant-loan approval claim"),
    (re.compile(r"\b(?:pay|deposit)\s*(?:processing|registration|refund)\s*fee\b", re.I), "Upfront processing/refund fee demand"),
]


def verify_isolation_ready() -> tuple[bool, str]:
    """
    Verify that the isolated Dockerized Playwright worker is configured AND healthy
    with egress proxy enforcement active. Never falls back to host Playwright.
    """
    worker_url = settings.INSPECTOR_WORKER_URL.strip()
    if not worker_url:
        return (
            False,
            "Isolated Playwright worker is not configured (INSPECTOR_WORKER_URL is unset). "
            "Host-machine Playwright execution is disabled for security.",
        )
    try:
        resp = httpx.get(f"{worker_url.rstrip('/')}/health", timeout=3.0)
        resp.raise_for_status()
        data = resp.json()
        if not (data.get("isolated") is True and data.get("egress_proxy_configured") is True):
            return (
                False,
                "Inspector worker responded but did not verify container isolation and egress proxy enforcement.",
            )
        return True, "Isolated browser container verified."
    except Exception as exc:
        return (
            False,
            f"Isolated Playwright worker is unreachable ({exc}). "
            "Live inspection disabled; host fallback is prohibited.",
        )


def _classify_outcome(raw_result: Dict[str, Any]) -> str:
    explicit = raw_result.get("inspection_status")
    if explicit:
        return str(explicit)

    http_status = raw_result.get("http_status")
    text = (raw_result.get("visible_text") or "").lower()
    title = (raw_result.get("page_title") or "").lower()

    if any(k in text or k in title for k in ("captcha", "verify you are human", "cloudflare", "just a moment", "bot protection")):
        return "captcha_bot_protection"
    if any(k in text for k in ("this site has been suspended", "account suspended", "domain expired")):
        return "suspended_website"
    if any(k in text for k in ("not available in your country", "geo-blocked", "access from your region")):
        return "geo_blocked"
    if http_status in (401, 403):
        return "access_denied"
    if http_status and http_status >= 400:
        return "website_unavailable"
    if raw_result.get("login_fields") and not raw_result.get("visible_text"):
        return "login_required"
    return "successfully_inspected"


def _extract_suspicious_claims(text: str) -> List[str]:
    if not text:
        return []
    claims: List[str] = []
    for pattern, label in SUSPICIOUS_CLAIM_PATTERNS:
        if pattern.search(text) and label not in claims:
            claims.append(label)
    return claims


def _save_screenshot_evidence(
    db: Session,
    complaint_id: str,
    screenshot_b64: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    if not screenshot_b64:
        return None, None
    raw_bytes = base64.b64decode(screenshot_b64)
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    settings.ensure_storage_dirs()
    ev_dir = Path(settings.EVIDENCE_STORAGE_DIR)
    try:
        ev_dir.chmod(0o700)
    except OSError:
        pass
    file_path = ev_dir / f"{sha256[:16]}_{complaint_id[:8]}.png"
    file_path.write_bytes(raw_bytes)
    try:
        file_path.chmod(0o600)
    except OSError:
        pass

    ev = EvidenceItem(
        complaint_id=complaint_id,
        evidence_type="website_screenshot",
        original_filename=file_path.name,
        storage_path=str(file_path),
        sha256_hash=sha256,
        mime_type="image/png",
        file_size_bytes=len(raw_bytes),
        access_restricted=True,
    )
    db.add(ev)
    db.flush()
    return ev.id, sha256


def inspect_website_for_complaint(
    db: Session,
    complaint: Complaint,
    url: str,
    actor_name: str,
    dns_resolver: Callable[[str], List[str]] = default_dns_resolver,
    worker_runner: Optional[Callable[[str, List[str]], Dict[str, Any]]] = None,
) -> WebsiteInspection:
    """
    Safely inspect a URL associated with a complaint.
    - Enforces URL/SSRF/DNS validation before any network action.
    - Requires verified isolated container unless a safe test fixture worker_runner is injected.
    - Stores screenshots on disk with 0600 perms and SHA-256 hash in EvidenceItem.
    """
    # 1. If running in live mode (no test fixture), verify container isolation BEFORE any host DNS/network call
    if worker_runner is None:
        isolated_ok, isolation_msg = verify_isolation_ready()
        if not isolated_ok:
            rec = WebsiteInspection(
                complaint_id=complaint.id,
                original_url=url,
                inspection_status="inspection_disabled_unverified_isolation",
                failure_reason=isolation_msg,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

    # 2. Pre-flight URL & DNS validation
    try:
        host, validated_ips = validate_url_and_dns(url, resolver=dns_resolver)
    except UrlSecurityError as exc:
        rec = WebsiteInspection(
            complaint_id=complaint.id,
            original_url=url,
            inspection_status=exc.status_code,
            failure_reason=str(exc),
        )
        db.add(rec)
        db.add(
            AuditLog(
                actor_name=actor_name,
                action="website_inspection_blocked",
                entity_type="complaint",
                entity_id=complaint.id,
                details={"url": url, "status": exc.status_code, "reason": str(exc)},
            )
        )
        db.commit()
        db.refresh(rec)
        return rec

    # Ensure Domain & Website rows exist
    dom = db.query(Domain).filter(Domain.domain_name == host).first()
    if not dom:
        dom = Domain(domain_name=host)
        db.add(dom)
        db.flush()
    site = db.query(Website).filter(Website.url == url).first()
    if not site:
        site = Website(domain_id=dom.id, url=url)
        db.add(site)
        db.flush()

    # 2. Execute via injected safe test fixture OR verified isolated Docker worker
    if worker_runner is not None:
        raw_result = worker_runner(url, validated_ips)
    else:
        isolated_ok, isolation_msg = verify_isolation_ready()
        if not isolated_ok:
            rec = WebsiteInspection(
                complaint_id=complaint.id,
                website_id=site.id,
                original_url=url,
                inspection_status="inspection_disabled_unverified_isolation",
                failure_reason=isolation_msg,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        try:
            resp = httpx.post(
                f"{settings.INSPECTOR_WORKER_URL.rstrip('/')}/inspect",
                json={
                    "url": url,
                    "validated_ips": validated_ips,
                    "timeout_seconds": settings.INSPECTOR_TIMEOUT_SECONDS,
                    "max_redirects": settings.INSPECTOR_MAX_REDIRECTS,
                    "max_body_mb": settings.INSPECTOR_MAX_BODY_MB,
                },
                timeout=settings.INSPECTOR_TIMEOUT_SECONDS + 5,
            )
            resp.raise_for_status()
            raw_result = resp.json()
        except httpx.TimeoutException:
            raw_result = {
                "inspection_status": "timeout",
                "failure_reason": f"Isolated browser inspection timed out after {settings.INSPECTOR_TIMEOUT_SECONDS}s.",
            }
        except Exception as exc:
            raw_result = {
                "inspection_status": "website_unavailable",
                "failure_reason": f"Inspector worker error: {exc}",
            }

    # 3. Validate any redirect chain returned by the runner
    redirect_chain: List[str] = raw_result.get("redirect_chain") or []
    try:
        if redirect_chain:
            validate_redirect_chain(
                redirect_chain,
                max_redirects=settings.INSPECTOR_MAX_REDIRECTS,
                resolver=dns_resolver,
            )
        if raw_result.get("final_url"):
            validate_url_and_dns(raw_result["final_url"], resolver=dns_resolver)
    except UrlSecurityError as exc:
        rec = WebsiteInspection(
            complaint_id=complaint.id,
            website_id=site.id,
            original_url=url,
            final_url=raw_result.get("final_url"),
            redirect_chain=redirect_chain,
            inspection_status=exc.status_code,
            failure_reason=str(exc),
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    # 4. Persist screenshot evidence & extracted inspection fields
    ev_id, sha256 = _save_screenshot_evidence(
        db, complaint.id, raw_result.get("screenshot_base64")
    )
    visible_text = raw_result.get("visible_text")
    claims = raw_result.get("suspicious_claims") or _extract_suspicious_claims(visible_text or "")
    status_val = _classify_outcome(raw_result)

    site.final_url = raw_result.get("final_url") or url
    site.inspection_outcome = status_val
    site.failure_reason = raw_result.get("failure_reason")

    rec = WebsiteInspection(
        complaint_id=complaint.id,
        website_id=site.id,
        original_url=url,
        final_url=raw_result.get("final_url") or url,
        http_status=raw_result.get("http_status"),
        page_title=raw_result.get("page_title"),
        inspection_status=status_val,
        failure_reason=raw_result.get("failure_reason"),
        redirect_chain=redirect_chain,
        visible_text=visible_text,
        detected_forms=raw_result.get("detected_forms") or [],
        login_fields=raw_result.get("login_fields") or [],
        payment_sections=raw_result.get("payment_sections") or [],
        contact_info=raw_result.get("contact_info") or [],
        suspicious_claims=claims,
        screenshot_evidence_id=ev_id,
        screenshot_sha256=sha256,
    )
    db.add(rec)
    db.add(
        AuditLog(
            actor_name=actor_name,
            action="website_inspected",
            entity_type="complaint",
            entity_id=complaint.id,
            details={"url": url, "status": status_val, "evidence_id": ev_id},
        )
    )
    db.commit()
    db.refresh(rec)
    return rec
