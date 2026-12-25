from __future__ import annotations

from typing import List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    AuditLog,
    BlacklistLookup,
    Complaint,
    Domain,
    LocalIntelligenceRecord,
)

LOCAL_STATUS_TO_OUTCOME = {
    "blacklisted": "confirmed_blacklisted",
    "previously_reported": "reported",
    "under_monitoring": "suspected",
    "previously_actioned": "confirmed_blacklisted",
    "whitelisted_benign": "not_found",
    "new": "not_found",
    "unknown": "unknown",
    "not_checked": "unknown",
}


def run_blacklist_lookup(
    db: Session,
    indicator_value: str,
    actor_name: str,
    complaint: Optional[Complaint] = None,
) -> List[BlacklistLookup]:
    """
    Separately record local officer-submitted intelligence and authorised external threat-intel lookups.
    Never fabricates hits and never treats failed/unconfigured lookups as safe.
    """
    norm_val = indicator_value.strip().lower()
    dom = db.scalar(select(Domain).where(Domain.domain_name == norm_val))
    lookups: List[BlacklistLookup] = []

    # 1. Local Officer Intelligence (kept strictly separate from external feeds)
    local_recs = db.scalars(
        select(LocalIntelligenceRecord).where(
            LocalIntelligenceRecord.normalized_value == norm_val
        )
    ).all()
    if local_recs:
        for rec in local_recs:
            bl = BlacklistLookup(
                domain_id=dom.id if dom else None,
                complaint_id=complaint.id if complaint else None,
                indicator_value=norm_val,
                source_scope="local_officer",
                source_name=rec.source,
                reported_category=rec.status,
                source_confidence="Officer / Local Record",
                source_reference=rec.reference,
                outcome=LOCAL_STATUS_TO_OUTCOME.get(rec.status, "unknown"),
                raw_status=rec.reason or rec.status,
            )
            db.add(bl)
            lookups.append(bl)
    else:
        bl = BlacklistLookup(
            domain_id=dom.id if dom else None,
            complaint_id=complaint.id if complaint else None,
            indicator_value=norm_val,
            source_scope="local_officer",
            source_name="Local Officer Intelligence Store",
            outcome="not_found",
            raw_status="No officer-verified local intelligence record for this indicator.",
        )
        db.add(bl)
        lookups.append(bl)

    # 2. Authorised External Threat-Intel Source (only if configured)
    api_url = settings.THREAT_INTEL_API_URL.strip()
    api_key = settings.THREAT_INTEL_API_KEY.strip()
    if not api_url or not api_key:
        ext_bl = BlacklistLookup(
            domain_id=dom.id if dom else None,
            complaint_id=complaint.id if complaint else None,
            indicator_value=norm_val,
            source_scope="authorised_external",
            source_name=settings.THREAT_INTEL_SOURCE_NAME,
            outcome="unknown",
            raw_status="unavailable_not_configured",
        )
        db.add(ext_bl)
        lookups.append(ext_bl)
    else:
        try:
            resp = httpx.post(
                api_url,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"indicator": norm_val},
                timeout=6.0,
            )
            resp.raise_for_status()
            data = resp.json()
            outcome = str(data.get("outcome", "unknown"))
            if outcome not in ("confirmed_blacklisted", "reported", "suspected", "not_found", "unknown"):
                outcome = "unknown"
            ext_bl = BlacklistLookup(
                domain_id=dom.id if dom else None,
                complaint_id=complaint.id if complaint else None,
                indicator_value=norm_val,
                source_scope="authorised_external",
                source_name=data.get("source_name", settings.THREAT_INTEL_SOURCE_NAME),
                reported_category=data.get("category"),
                source_confidence=data.get("confidence"),
                source_reference=data.get("reference"),
                outcome=outcome,
                raw_status="external_lookup_completed",
            )
        except Exception as exc:
            ext_bl = BlacklistLookup(
                domain_id=dom.id if dom else None,
                complaint_id=complaint.id if complaint else None,
                indicator_value=norm_val,
                source_scope="authorised_external",
                source_name=settings.THREAT_INTEL_SOURCE_NAME,
                outcome="unknown",
                raw_status=f"external_lookup_failed: {exc}",
            )
        db.add(ext_bl)
        lookups.append(ext_bl)

    db.add(
        AuditLog(
            actor_name=actor_name,
            action="blacklist_lookup_executed",
            entity_type="domain" if dom else "indicator",
            entity_id=dom.id if dom else norm_val,
            details={"indicator": norm_val, "results": [b.outcome for b in lookups]},
        )
    )
    db.commit()
    for b in lookups:
        db.refresh(b)
    return lookups
