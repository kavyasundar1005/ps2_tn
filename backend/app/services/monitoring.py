from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import (
    AuditLog,
    Complaint,
    MonitoringAlert,
    MonitoringRecord,
    MonitoringRun,
)
from app.services.blacklist_intel import run_blacklist_lookup
from app.services.domain_intel import enrich_domain_intelligence
from app.services.inspector import inspect_website_for_complaint


def _create_alert_if_new(
    db: Session,
    record_id: str,
    alert_type: str,
    prev_val: str,
    curr_val: str,
) -> Optional[MonitoringAlert]:
    # Prevent duplicate alerts for identical unchanged transition
    existing = db.scalar(
        select(MonitoringAlert).where(
            MonitoringAlert.monitoring_record_id == record_id,
            MonitoringAlert.alert_type == alert_type,
            MonitoringAlert.previous_value == prev_val,
            MonitoringAlert.current_value == curr_val,
            MonitoringAlert.status != "resolved",
        )
    )
    if existing:
        return None

    alert = MonitoringAlert(
        monitoring_record_id=record_id,
        alert_type=alert_type,
        previous_value=prev_val,
        current_value=curr_val,
        details={
            "observation": "Monitoring observation requiring officer review; change alone is not proof of fraud."
        },
        is_read=False,
        is_acknowledged=False,
        status="open",
    )
    db.add(alert)
    return alert


def run_monitoring_check(
    db: Session,
    record: MonitoringRecord,
    actor_name: str,
    domain_intel_fn: Optional[Callable[[Session, str, str], Any]] = None,
    blacklist_fn: Optional[Callable[[Session, str, str, Complaint], Any]] = None,
    website_inspect_fn: Optional[Callable[[Session, Complaint, str, str], Any]] = None,
) -> tuple[MonitoringRun, List[MonitoringAlert]]:
    """
    Execute a single safe monitoring check for a MonitoringRecord.
    Compares new snapshot against record.last_snapshot and creates deduplicated alerts.
    """
    cmp = db.get(Complaint, record.complaint_id)
    new_snapshot: Dict[str, Any] = {}
    errors: List[str] = []

    try:
        if record.domain_name:
            di = (
                domain_intel_fn(db, record.domain_name, actor_name)
                if domain_intel_fn
                else enrich_domain_intelligence(db, record.domain_name, actor_name, force_refresh=True)
            )
            new_snapshot["hosting_ip"] = di.hosting_ip
            new_snapshot["asn"] = di.asn
            new_snapshot["ssl_fingerprint"] = di.ssl_fingerprint_sha256
            new_snapshot["ssl_error"] = di.ssl_error
            new_snapshot["registrar"] = di.registrar

            bl_list = (
                blacklist_fn(db, record.domain_name, actor_name, cmp)
                if blacklist_fn
                else run_blacklist_lookup(db, record.domain_name, actor_name, complaint=cmp)
            )
            new_snapshot["blacklist_outcomes"] = {b.source_name: b.outcome for b in bl_list}

        if record.target_url and cmp:
            insp = (
                website_inspect_fn(db, cmp, record.target_url, actor_name)
                if website_inspect_fn
                else inspect_website_for_complaint(db, cmp, record.target_url, actor_name)
            )
            new_snapshot["website_status"] = insp.inspection_status
            if insp.visible_text:
                new_snapshot["content_hash"] = hashlib.sha256(insp.visible_text.encode("utf-8")).hexdigest()
            elif insp.inspection_status == "inspection_disabled_unverified_isolation":
                new_snapshot["website_status"] = "disabled_unverified_isolation"

        prev = record.last_snapshot or {}
        created_alerts: List[MonitoringAlert] = []
        if prev:
            watch_keys = [
                ("hosting_ip", "ip_changed"),
                ("asn", "asn_hosting_changed"),
                ("ssl_fingerprint", "ssl_certificate_changed"),
                ("website_status", "website_availability_changed"),
                ("content_hash", "website_content_changed"),
                ("blacklist_outcomes", "blacklist_status_changed"),
            ]
            for key, alert_type in watch_keys:
                old_v = prev.get(key)
                new_v = new_snapshot.get(key)
                if old_v is not None and new_v is not None and old_v != new_v:
                    al = _create_alert_if_new(db, record.id, alert_type, str(old_v), str(new_v))
                    if al:
                        created_alerts.append(al)

        now = datetime.now(timezone.utc)
        record.last_snapshot = new_snapshot
        record.last_status = "completed"
        record.last_error = None
        record.last_checked_at = now

        run_row = MonitoringRun(
            monitoring_record_id=record.id,
            status="completed",
            changes_detected=len(created_alerts) > 0,
            snapshot=new_snapshot,
            checked_at=now,
        )
        db.add(run_row)
        db.commit()
        db.refresh(run_row)
        for al in created_alerts:
            db.refresh(al)
        return run_row, created_alerts

    except Exception as exc:
        db.rollback()
        now = datetime.now(timezone.utc)
        record.last_status = "failed"
        record.last_error = str(exc)
        record.last_checked_at = now
        run_row = MonitoringRun(
            monitoring_record_id=record.id,
            status="failed",
            changes_detected=False,
            error_message=str(exc),
            checked_at=now,
        )
        db.add(run_row)
        db.add(
            AuditLog(
                actor_name=actor_name,
                action="monitoring_check_failed",
                entity_type="monitoring_record",
                entity_id=record.id,
                details={"error": str(exc)},
            )
        )
        db.commit()
        db.refresh(run_row)
        return run_row, []
