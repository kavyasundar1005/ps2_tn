from datetime import datetime, timezone
import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Dict, List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from openpyxl import Workbook
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import logger
from app.models.models import (
    AuditLog,
    BlacklistLookup,
    BlacklistSource,
    Complaint,
    ComplaintIndicator,
    ComplaintTransaction,
    Domain,
    DomainIntelligence,
    EvidenceItem,
    ExtractedIndicator,
    GeneratedReport,
    LocalIntelligenceRecord,
    MonitoringAlert,
    MonitoringRecord,
    PaymentAssessment,
    RiskAssessment,
    RiskRuleConfig,
    Role,
    Section79Notice,
    UploadBatch,
    User,
    VerificationDecision,
    WebsiteInspection,
)
from app.schemas.schemas import (
    AdminDecisionRequest,
    AlertResolveRequest,
    AuditLogOut,
    BlacklistLookupOut,
    BlacklistSourceCreate,
    BlacklistSourceOut,
    ComplaintDetailOut,
    ComplaintIndicatorCreate,
    ComplaintIndicatorPatch,
    ComplaintSummaryOut,
    DashboardSummaryOut,
    DomainEnrichRequest,
    DomainIntelOut,
    ExtractedIndicatorOut,
    GeneratedReportOut,
    LocalIntelRecordCreate,
    LocalIntelRecordOut,
    LoginRequest,
    MonitoringAlertOut,
    MonitoringCreateRequest,
    MonitoringRecordOut,
    MonitoringUpdateRequest,
    OrchestrateResponseOut,
    PaymentAssessmentOut,
    ReportCreateRequest,
    RiskAssessmentOut,
    RiskFlagDecisionsUpdate,
    RiskRuleConfigOut,
    RiskRuleConfigUpdate,
    Section79NoticeCreate,
    Section79NoticeOut,
    Section79NoticeUpdate,
    TokenResponse,
    TransactionCreate,
    TransactionOut,
    UploadBatchOut,
    UserCreateRequest,
    UserListItemOut,
    UserProfileOut,
    VerificationCreate,
    VerificationOut,
    WebsiteInspectRequest,
    WebsiteInspectionOut,
)
from app.services.blacklist_intel import run_blacklist_lookup
from app.services.correlation import (
    compute_correlation_counts,
    find_complaint_correlations,
)
from app.services.domain_intel import enrich_domain_intelligence
from app.services.ingestion import process_upload_batch
from app.services.inspector import inspect_website_for_complaint
from app.services.monitoring import run_monitoring_check
from app.services.notices import (
    approve_section_79_notice,
    generate_section_79_draft,
    update_section_79_draft,
)
from app.services.orchestrator import run_investigation_orchestrator
from app.services.reports import build_linked_case_pdf_bytes, generate_consolidated_report
from app.services.risk_config import DEFAULT_FRAUD_CATEGORIES, get_active_risk_config

router = APIRouter(prefix="/api/v1", tags=["cyber-patrol"])


def _safe_resolve_under(file_path_str: str, base_dir_str: str) -> Path:
    base_dir = Path(base_dir_str).resolve()
    target = Path(file_path_str).resolve()
    if base_dir not in target.parents and target != base_dir:
        raise HTTPException(status_code=403, detail="Access denied: invalid file storage path.")
    return target


def _resolve_local_intel(db: Session, indicator: ExtractedIndicator):
    rec = db.scalar(
        select(LocalIntelligenceRecord)
        .where(
            LocalIntelligenceRecord.indicator_type == indicator.indicator_type,
            LocalIntelligenceRecord.normalized_value == indicator.normalized_value,
        )
        .order_by(LocalIntelligenceRecord.observed_at.desc())
    )
    if rec:
        return rec.status, rec.source, rec.reference, rec.reason, rec.observed_at

    cmp_count = db.scalar(
        select(func.count(func.distinct(ComplaintIndicator.complaint_id))).where(
            ComplaintIndicator.indicator_id == indicator.id
        )
    ) or 0
    if cmp_count > 1:
        return (
            "previously_reported",
            "NCRP Intake Cross-Check",
            f"Seen in {cmp_count} complaints",
            "Repeated across multiple uploaded NCRP complaints (investigative lead, not blacklisted).",
            indicator.created_at,
        )

    return (
        "new",
        "NCRP Intake",
        None,
        "First observed in current NCRP intake; external intel not checked.",
        indicator.created_at,
    )


_EXTRACTION_BUCKETS = (
    "websites_urls",
    "domain_names",
    "social_media_links",
    "instagram_handles",
    "facebook_profiles",
    "telegram_refs",
    "whatsapp_refs",
    "email_addresses",
    "phone_numbers",
    "payment_identifiers",
    "other_identifiers",
)


def _categorize_indicator_bucket(ind: ExtractedIndicator) -> str:
    t = (ind.indicator_type or "").lower()
    st = (ind.sub_type or "").lower()
    if t == "url":
        return "websites_urls"
    if t == "domain":
        return "domain_names"
    if t == "social_media":
        if "instagram" in st or st == "handle":
            return "instagram_handles"
        if "facebook" in st:
            return "facebook_profiles"
        return "social_media_links"
    if t == "telegram":
        return "telegram_refs"
    if t == "whatsapp":
        return "whatsapp_refs"
    if t == "email":
        return "email_addresses"
    if t == "phone":
        return "phone_numbers"
    if t in ("upi", "payment_link", "crypto_wallet", "bank_account", "ifsc"):
        return "payment_identifiers"
    return "other_identifiers"


def _serialize_upload_batch(db: Session, batch: UploadBatch) -> UploadBatchOut:
    counts = {k: 0 for k in _EXTRACTION_BUCKETS}
    links = db.scalars(
        select(ComplaintIndicator)
        .join(Complaint, Complaint.id == ComplaintIndicator.complaint_id)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(Complaint.upload_batch_id == batch.id)
    ).all()
    seen_per_bucket: dict[str, set[str]] = {k: set() for k in _EXTRACTION_BUCKETS}
    for link in links:
        bkt = _categorize_indicator_bucket(link.indicator)
        if link.indicator.normalized_value not in seen_per_bucket[bkt]:
            seen_per_bucket[bkt].add(link.indicator.normalized_value)
            counts[bkt] += 1
    out = UploadBatchOut.model_validate(batch)
    out.extraction_counts = counts
    return out


def _build_complaint_summary(
    cmp: Complaint,
    corr_count: int,
    latest_risk: Optional[RiskAssessment] = None,
    notice_count: int = 0,
    latest_notice_status: Optional[str] = None,
) -> ComplaintSummaryOut:
    ind_count = len(cmp.indicator_links)
    latest_ver = (
        sorted(cmp.verifications, key=lambda v: v.decided_at, reverse=True)[0]
        if cmp.verifications
        else None
    )
    primary_ind: Optional[str] = None
    for pref in ("domain", "url", "upi", "payment_link", "phone", "telegram", "social_media"):
        match = next(
            (lnk.indicator.normalized_value for lnk in cmp.indicator_links if lnk.indicator and lnk.indicator.indicator_type == pref),
            None,
        )
        if match:
            primary_ind = match
            break
    if not primary_ind and cmp.indicator_links and cmp.indicator_links[0].indicator:
        primary_ind = cmp.indicator_links[0].indicator.normalized_value

    return ComplaintSummaryOut(
        id=cmp.id,
        ncrp_ack_no=cmp.ncrp_ack_no,
        complaint_date=cmp.complaint_date,
        state_district=cmp.state_district,
        jurisdiction_details=cmp.jurisdiction_details,
        reported_category=cmp.reported_category,
        amount_lost_inr=float(cmp.amount_lost_inr) if cmp.amount_lost_inr is not None else None,
        narrative_text=cmp.narrative_text,
        processing_status=cmp.processing_status,
        admin_review_status=cmp.admin_review_status,
        admin_comment=cmp.admin_comment,
        admin_reviewed_by=cmp.admin_reviewed_by,
        admin_reviewed_at=cmp.admin_reviewed_at,
        primary_indicator=primary_ind,
        looks_like_domain=None,
        seen_before=corr_count > 0,
        risk_level=latest_risk.risk_level if latest_risk else None,
        overall_score=latest_risk.overall_score if latest_risk else None,
        fraud_type=latest_risk.fraud_type if latest_risk else None,
        indicator_count=ind_count,
        correlation_count=corr_count,
        notice_count=notice_count,
        latest_notice_status=latest_notice_status,
        latest_verification=VerificationOut.model_validate(latest_ver) if latest_ver else None,
        created_at=cmp.created_at,
        updated_at=cmp.updated_at,
    )


# --- Authentication ---
@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(
        select(User)
        .options(joinedload(User.role))
        .where(User.email == payload.email.strip().lower())
    )
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(user)
    return TokenResponse(
        access_token=token,
        user=UserProfileOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            designation=user.designation,
            role=user.role.name,
        ),
    )


@router.get("/auth/me", response_model=UserProfileOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserProfileOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        designation=current_user.designation,
        role=current_user.role.name,
    )


# --- Dashboard ---
@router.get("/dashboard", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    total = db.scalar(select(func.count(Complaint.id))) or 0
    in_progress = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.processing_status.in_(["new", "processing"]))
    ) or 0
    awaiting = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.processing_status == "ready_for_review")
    ) or 0
    verified = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.processing_status.in_(["verified", "closed"]))
    ) or 0
    batches = db.scalar(select(func.count(UploadBatch.id))) or 0
    indicators = db.scalar(select(func.count(ExtractedIndicator.id))) or 0

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    new_today = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.created_at >= today_start)
    ) or 0
    sent_back = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.admin_review_status == "sent_back")
    ) or 0
    waiting_admin = db.scalar(
        select(func.count(Complaint.id)).where(Complaint.admin_review_status == "waiting_for_admin")
    ) or 0
    website_changes = db.scalar(
        select(func.count(MonitoringAlert.id)).where(MonitoringAlert.status == "open")
    ) or 0

    all_complaints = db.scalars(select(Complaint)).all()
    all_risks = db.scalars(select(RiskAssessment).order_by(RiskAssessment.assessed_at.desc())).all()
    latest_risk_by_cmp: dict[str, RiskAssessment] = {}
    for r in all_risks:
        if r.complaint_id not in latest_risk_by_cmp:
            latest_risk_by_cmp[r.complaint_id] = r

    risk_buckets = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    cat_counts: dict[str, int] = {}
    for c in all_complaints:
        if c.processing_status not in ("verified", "closed"):
            ra = latest_risk_by_cmp.get(c.id)
            lvl = (ra.risk_level or "").lower() if ra else ""
            if lvl == "critical":
                risk_buckets["Critical"] += 1
            elif lvl == "high":
                risk_buckets["High"] += 1
            elif lvl == "medium":
                risk_buckets["Medium"] += 1
            elif lvl == "low":
                risk_buckets["Low"] += 1
        cat = c.reported_category or (latest_risk_by_cmp[c.id].fraud_type if c.id in latest_risk_by_cmp else None) or "Uncategorised"
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    today_by_type = [
        {"category": k, "count": v}
        for k, v in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)[:8]
    ]

    all_inds = db.scalars(select(ExtractedIndicator)).all()
    items_breakdown = {"phone_numbers": 0, "websites": 0, "payment_ids": 0, "social_handles": 0}
    for ind in all_inds:
        if ind.indicator_type == "phone":
            items_breakdown["phone_numbers"] += 1
        elif ind.indicator_type in ("url", "domain"):
            items_breakdown["websites"] += 1
        elif ind.indicator_type in ("upi", "payment_link", "crypto_wallet", "bank_account", "ifsc"):
            items_breakdown["payment_ids"] += 1
        elif ind.indicator_type in ("social_media", "telegram", "whatsapp"):
            items_breakdown["social_handles"] += 1

    # Repeated indicators across >=2 complaints
    rep_rows = db.execute(
        select(
            ExtractedIndicator.indicator_type,
            ExtractedIndicator.normalized_value,
            func.count(func.distinct(ComplaintIndicator.complaint_id)).label("cnt"),
        )
        .join(ComplaintIndicator, ComplaintIndicator.indicator_id == ExtractedIndicator.id)
        .group_by(ExtractedIndicator.id)
        .having(func.count(func.distinct(ComplaintIndicator.complaint_id)) >= 2)
        .order_by(func.count(func.distinct(ComplaintIndicator.complaint_id)).desc())
        .limit(8)
    ).all()
    repeated_list = [
        {"item": row[0], "value": row[1], "seen_in": row[2]}
        for row in rep_rows
    ]

    latest_alerts_rows = db.scalars(
        select(MonitoringAlert).order_by(MonitoringAlert.created_at.desc()).limit(5)
    ).all()

    return DashboardSummaryOut(
        total_complaints=total,
        investigations_in_progress=in_progress,
        awaiting_officer_review=awaiting,
        verified_count=verified,
        total_upload_batches=batches,
        total_indicators_extracted=indicators,
        new_complaints_today=new_today,
        websites_and_ids_found=indicators,
        seen_before_count=len(repeated_list),
        cases_to_check=awaiting + in_progress,
        sent_back_by_admin=sent_back,
        waiting_for_admin=waiting_admin,
        website_changes=website_changes,
        open_cases_by_risk=risk_buckets,
        today_by_type=today_by_type,
        items_found_breakdown=items_breakdown,
        repeated_across_complaints=repeated_list,
        latest_alerts=[MonitoringAlertOut.model_validate(a) for a in latest_alerts_rows],
    )


# --- Uploads ---
@router.post("/uploads", response_model=UploadBatchOut, status_code=201)
async def upload_ncrp_file(
    file: UploadFile = File(...),
    column_mapping: Optional[str] = Form(default=None),
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    parsed_mapping: Optional[Dict[str, str]] = None
    if column_mapping:
        try:
            parsed_mapping = json.loads(column_mapping)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON in column_mapping.") from exc

    content = await file.read()
    try:
        batch = process_upload_batch(
            db=db,
            filename=file.filename,
            content=content,
            uploaded_by_name=current_user.full_name,
            custom_mapping=parsed_mapping,
        )
        return _serialize_upload_batch(db, batch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error during upload processing")
        raise HTTPException(status_code=500, detail="Failed to process uploaded file.") from exc


@router.get("/uploads", response_model=List[UploadBatchOut])
def list_uploads(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    batches = db.scalars(select(UploadBatch).order_by(UploadBatch.created_at.desc())).all()
    return [_serialize_upload_batch(db, b) for b in batches]


@router.get("/uploads/{batch_id}", response_model=UploadBatchOut)
def get_upload_detail(
    batch_id: str,
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    batch = db.get(UploadBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Upload batch not found.")
    return _serialize_upload_batch(db, batch)


@router.get("/uploads/{batch_id}/verify-integrity")
def verify_upload_integrity(
    batch_id: str,
    _user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    batch = db.get(UploadBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Upload batch not found.")
    path = Path(batch.stored_file_path)
    if not path.exists():
        return {"batch_id": batch.id, "file_present": False, "integrity_valid": False}

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    current_hash = h.hexdigest()
    return {
        "batch_id": batch.id,
        "file_present": True,
        "recorded_sha256": batch.file_hash_sha256,
        "current_sha256": current_hash,
        "integrity_valid": current_hash == batch.file_hash_sha256,
    }


# --- Complaints ---
@router.get("/complaints", response_model=List[ComplaintSummaryOut])
def list_complaints(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    complaints = db.scalars(
        select(Complaint)
        .options(
            joinedload(Complaint.indicator_links).joinedload(ComplaintIndicator.indicator),
            joinedload(Complaint.verifications),
        )
        .order_by(Complaint.created_at.desc())
    ).unique().all()
    corr_counts = compute_correlation_counts(db, [c.id for c in complaints])
    risk_rows = db.scalars(select(RiskAssessment).order_by(RiskAssessment.assessed_at.desc())).all()
    latest_risk_map: dict[str, RiskAssessment] = {}
    for r in risk_rows:
        if r.complaint_id not in latest_risk_map:
            latest_risk_map[r.complaint_id] = r
    notice_rows = db.scalars(select(Section79Notice).order_by(Section79Notice.version_number.desc())).all()
    notice_counts: dict[str, int] = {}
    latest_notice_status_map: dict[str, str] = {}
    for n in notice_rows:
        notice_counts[n.complaint_id] = notice_counts.get(n.complaint_id, 0) + 1
        if n.complaint_id not in latest_notice_status_map:
            latest_notice_status_map[n.complaint_id] = n.status
    return [
        _build_complaint_summary(
            cmp,
            corr_counts.get(cmp.id, 0),
            latest_risk_map.get(cmp.id),
            notice_counts.get(cmp.id, 0),
            latest_notice_status_map.get(cmp.id),
        )
        for cmp in complaints
    ]


@router.get("/complaints/{complaint_id}", response_model=ComplaintDetailOut)
def get_complaint_detail(
    complaint_id: str,
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.scalar(
        select(Complaint)
        .options(
            joinedload(Complaint.indicator_links).joinedload(ComplaintIndicator.indicator),
            joinedload(Complaint.verifications),
        )
        .where(Complaint.id == complaint_id)
    )
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    indicators: List[ExtractedIndicatorOut] = []
    for link in cmp.indicator_links:
        status_val, src, ref, reason, obs_at = _resolve_local_intel(db, link.indicator)
        indicators.append(
            ExtractedIndicatorOut(
                id=link.indicator.id,
                link_id=link.id,
                indicator_type=link.indicator.indicator_type,
                sub_type=link.indicator.sub_type,
                raw_value=link.raw_matched_value,
                normalized_value=link.indicator.normalized_value,
                source_field=link.source_field,
                source_text_excerpt=link.source_text_excerpt,
                extraction_method=link.extraction_method,
                officer_status=link.officer_status,
                validation_status=link.indicator.validation_status,
                confidence=link.indicator.confidence,
                local_intel_status=status_val,
                local_intel_source=src,
                local_intel_reference=ref,
                local_intel_reason=reason,
                local_intel_observed_at=obs_at,
            )
        )

    correlations = find_complaint_correlations(db, cmp)
    verifications = [
        VerificationOut.model_validate(v)
        for v in sorted(cmp.verifications, key=lambda x: x.decided_at, reverse=True)
    ]

    inspections = db.scalars(
        select(WebsiteInspection)
        .where(WebsiteInspection.complaint_id == cmp.id)
        .order_by(WebsiteInspection.inspected_at.desc())
    ).all()

    dom_names = {
        link.indicator.normalized_value
        for link in cmp.indicator_links
        if link.indicator.indicator_type == "domain"
    }
    dom_intel_out: List[DomainIntelOut] = []
    if dom_names:
        doms = db.scalars(select(Domain).where(Domain.domain_name.in_(dom_names))).all()
        dom_map = {d.id: d.domain_name for d in doms}
        if dom_map:
            di_rows = db.scalars(
                select(DomainIntelligence)
                .where(DomainIntelligence.domain_id.in_(dom_map.keys()))
                .order_by(DomainIntelligence.fetched_at.desc())
            ).all()
            seen_doms: set[str] = set()
            for di in di_rows:
                dname = dom_map.get(di.domain_id, "")
                if dname in seen_doms:
                    continue
                seen_doms.add(dname)
                dom_intel_out.append(
                    DomainIntelOut(
                        id=di.id,
                        domain_name=dname,
                        registrar=di.registrar,
                        creation_date=di.creation_date,
                        expiry_date=di.expiry_date,
                        domain_age_days=di.domain_age_days,
                        domain_status=di.domain_status,
                        abuse_contact=di.abuse_contact,
                        registrar_contact=di.registrar_contact,
                        dns_records=di.dns_records,
                        resolved_ips=di.resolved_ips,
                        hosting_ip=di.hosting_ip,
                        hosting_provider=di.hosting_provider,
                        asn=di.asn,
                        cdn_proxy_indicators=di.cdn_proxy_indicators,
                        ssl_issuer=di.ssl_issuer,
                        ssl_valid_from=di.ssl_valid_from,
                        ssl_valid_to=di.ssl_valid_to,
                        ssl_error=di.ssl_error,
                        https_available=di.https_available,
                        ssl_fingerprint_sha256=di.ssl_fingerprint_sha256,
                        source=di.source,
                        retrieval_status=di.retrieval_status,
                        fetched_at=di.fetched_at,
                    )
                )

    bl_rows = db.scalars(
        select(BlacklistLookup)
        .where(
            (BlacklistLookup.complaint_id == cmp.id)
            | (BlacklistLookup.indicator_value.in_(dom_names) if dom_names else False)
        )
        .order_by(BlacklistLookup.lookup_timestamp.desc())
    ).all()

    pay_rows = db.scalars(
        select(PaymentAssessment)
        .where(PaymentAssessment.complaint_id == cmp.id)
        .order_by(PaymentAssessment.assessed_at.desc())
    ).all()
    risk_rows = db.scalars(
        select(RiskAssessment)
        .where(RiskAssessment.complaint_id == cmp.id)
        .order_by(RiskAssessment.assessed_at.desc())
    ).all()
    notice_rows = db.scalars(
        select(Section79Notice)
        .where(Section79Notice.complaint_id == cmp.id)
        .order_by(Section79Notice.version_number.desc())
    ).all()
    mon_rows = db.scalars(
        select(MonitoringRecord)
        .where(MonitoringRecord.complaint_id == cmp.id)
        .order_by(MonitoringRecord.created_at.desc())
    ).all()

    notice_ids = [n.id for n in notice_rows]
    audit_rows = db.scalars(
        select(AuditLog)
        .where(
            or_(
                AuditLog.entity_id == cmp.id,
                AuditLog.entity_id.in_(notice_ids) if notice_ids else False,
            )
        )
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()

    summary = _build_complaint_summary(
        cmp,
        len(correlations),
        risk_rows[0] if risk_rows else None,
        len(notice_rows),
        notice_rows[0].status if notice_rows else None,
    )
    return ComplaintDetailOut(
        **summary.model_dump(),
        crime_additional_info=cmp.crime_additional_info,
        suspect_details=cmp.suspect_details,
        evidence_references=cmp.evidence_references,
        ai_extraction_status=cmp.ai_extraction_status,
        raw_row_json=cmp.raw_row_json,
        upload_batch_id=cmp.upload_batch_id,
        indicators=indicators,
        correlations=correlations,
        verifications=verifications,
        website_inspections=[WebsiteInspectionOut.model_validate(w) for w in inspections],
        domain_intel=dom_intel_out,
        blacklist_lookups=[BlacklistLookupOut.model_validate(b) for b in bl_rows],
        latest_payment_assessment=PaymentAssessmentOut.model_validate(pay_rows[0]) if pay_rows else None,
        latest_risk_assessment=RiskAssessmentOut.model_validate(risk_rows[0]) if risk_rows else None,
        risk_assessment_history=[RiskAssessmentOut.model_validate(r) for r in risk_rows],
        notices=[Section79NoticeOut.model_validate(n) for n in notice_rows],
        monitoring_records=[MonitoringRecordOut.model_validate(m) for m in mon_rows],
        case_history=[AuditLogOut.model_validate(a) for a in audit_rows],
    )


@router.post("/complaints/{complaint_id}/verify", response_model=VerificationOut, status_code=201)
def verify_complaint(
    complaint_id: str,
    payload: VerificationCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    latest_risk = db.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.complaint_id == cmp.id)
        .order_by(RiskAssessment.assessed_at.desc())
    )

    ver = VerificationDecision(
        complaint_id=cmp.id,
        officer_id=current_user.id,
        officer_name=current_user.full_name,
        action_type=payload.action_type,
        decision=payload.decision,
        original_ai_category=latest_risk.fraud_type if latest_risk else None,
        final_category=payload.final_category,
        decision_reason=payload.decision_reason,
        recommended_action=payload.recommended_action,
        confirmed_red_flags=payload.confirmed_red_flags,
        rejected_red_flags=payload.rejected_red_flags,
        evidence_references=payload.evidence_references,
        remarks=payload.remarks,
    )
    db.add(ver)

    if payload.decision == "needs_more_info":
        cmp.processing_status = "processing"
    elif payload.decision == "false_positive":
        cmp.processing_status = "closed"
        cmp.admin_review_status = None
    elif payload.submit_to_admin:
        cmp.processing_status = "ready_for_review"
        cmp.admin_review_status = "waiting_for_admin"
    else:
        cmp.processing_status = "verified"

    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="complaint_verified",
            entity_type="complaint",
            entity_id=cmp.id,
            details={
                "action_type": payload.action_type,
                "decision": payload.decision,
                "final_category": payload.final_category,
                "confirmed_red_flags": payload.confirmed_red_flags,
                "rejected_red_flags": payload.rejected_red_flags,
            },
        )
    )
    db.commit()
    db.refresh(ver)
    return VerificationOut.model_validate(ver)


# --- Local Intelligence Records ---
@router.get("/intelligence", response_model=List[LocalIntelRecordOut])
def list_local_intelligence(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(LocalIntelligenceRecord).order_by(LocalIntelligenceRecord.observed_at.desc())
    ).all()
    return [LocalIntelRecordOut.model_validate(r) for r in rows]


@router.post("/intelligence", response_model=LocalIntelRecordOut, status_code=201)
def upsert_local_intelligence(
    payload: LocalIntelRecordCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    norm_val = payload.normalized_value.strip().lower()
    existing = db.scalar(
        select(LocalIntelligenceRecord).where(
            LocalIntelligenceRecord.indicator_type == payload.indicator_type,
            LocalIntelligenceRecord.normalized_value == norm_val,
            LocalIntelligenceRecord.source == payload.source,
        )
    )
    if existing:
        existing.status = payload.status
        existing.reference = payload.reference
        existing.reason = payload.reason
        db.add(
            AuditLog(
                actor_name=current_user.full_name,
                action="local_intelligence_updated",
                entity_type="local_intelligence_record",
                entity_id=existing.id,
                details={"status": payload.status, "normalized_value": norm_val},
            )
        )
        db.commit()
        db.refresh(existing)
        return LocalIntelRecordOut.model_validate(existing)

    rec = LocalIntelligenceRecord(
        indicator_type=payload.indicator_type,
        normalized_value=norm_val,
        status=payload.status,
        source=payload.source,
        reference=payload.reference,
        reason=payload.reason,
    )
    db.add(rec)
    db.flush()
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="local_intelligence_created",
            entity_type="local_intelligence_record",
            entity_id=rec.id,
            details={"status": payload.status, "normalized_value": norm_val},
        )
    )
    db.commit()
    db.refresh(rec)
    return LocalIntelRecordOut.model_validate(rec)


# --- Phase 3: Website Inspection, Domain/Blacklist Intel & Evidence Access ---
@router.post("/complaints/{complaint_id}/inspect-website", response_model=WebsiteInspectionOut, status_code=201)
def trigger_website_inspection(
    complaint_id: str,
    payload: WebsiteInspectRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    rec = inspect_website_for_complaint(
        db=db,
        complaint=cmp,
        url=payload.url,
        actor_name=current_user.full_name,
    )
    return WebsiteInspectionOut.model_validate(rec)


@router.post("/complaints/{complaint_id}/enrich-domain")
def trigger_domain_enrichment(
    complaint_id: str,
    payload: DomainEnrichRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    di = enrich_domain_intelligence(
        db=db,
        domain_name=payload.domain_name,
        actor_name=current_user.full_name,
        force_refresh=payload.force_refresh,
    )
    bl_list = run_blacklist_lookup(
        db=db,
        indicator_value=payload.domain_name,
        actor_name=current_user.full_name,
        complaint=cmp,
    )
    return {
        "domain_name": payload.domain_name.strip().lower(),
        "retrieval_status": di.retrieval_status,
        "blacklist_lookups_count": len(bl_list),
    }


@router.get("/evidence/{evidence_id}/download")
def download_evidence_file(
    evidence_id: str,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    ev = db.get(EvidenceItem, evidence_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    path = _safe_resolve_under(ev.storage_path, settings.EVIDENCE_STORAGE_DIR)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Evidence file missing on disk.")
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="evidence_accessed",
            entity_type="evidence_item",
            entity_id=ev.id,
            details={"filename": ev.original_filename, "sha256": ev.sha256_hash},
        )
    )
    db.commit()
    return FileResponse(
        path=str(path),
        media_type=ev.mime_type or "application/octet-stream",
        filename=ev.original_filename or path.name,
    )


# --- Phase 4: AI Investigation Orchestration, Payment Intelligence & Risk Config ---
@router.post("/complaints/{complaint_id}/orchestrate", response_model=OrchestrateResponseOut, status_code=201)
def orchestrate_investigation(
    complaint_id: str,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    pay_rec, risk_rec = run_investigation_orchestrator(
        db=db,
        complaint=cmp,
        actor_name=current_user.full_name,
    )
    return OrchestrateResponseOut(
        payment_assessment=PaymentAssessmentOut.model_validate(pay_rec),
        risk_assessment=RiskAssessmentOut.model_validate(risk_rec),
    )


@router.get("/risk-config", response_model=RiskRuleConfigOut)
def get_risk_configuration(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    cfg = get_active_risk_config(db)
    return RiskRuleConfigOut.model_validate(cfg)


@router.put("/risk-config", response_model=RiskRuleConfigOut)
def update_risk_configuration(
    payload: RiskRuleConfigUpdate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(RiskRuleConfig).where(RiskRuleConfig.version == payload.version))
    if existing:
        raise HTTPException(status_code=400, detail=f"Config version '{payload.version}' already exists.")

    for old in db.scalars(select(RiskRuleConfig).where(RiskRuleConfig.is_active == True)).all():  # noqa: E712
        old.is_active = False

    new_cfg = RiskRuleConfig(
        version=payload.version,
        is_active=True,
        payment_weights=payload.payment_weights,
        overall_weights=payload.overall_weights,
        thresholds=payload.thresholds,
        fraud_categories=payload.fraud_categories or DEFAULT_FRAUD_CATEGORIES,
        warning_sign_points=payload.warning_sign_points,
        payment_indicators=payload.payment_indicators,
    )
    db.add(new_cfg)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="risk_config_updated",
            entity_type="risk_rule_config",
            entity_id=payload.version,
            details={"version": payload.version},
        )
    )
    db.commit()
    db.refresh(new_cfg)
    return RiskRuleConfigOut.model_validate(new_cfg)


# --- Phase 5: Section 79(3)(b) Notices ---
@router.post("/complaints/{complaint_id}/notices/draft", response_model=Section79NoticeOut, status_code=201)
def create_section79_draft(
    complaint_id: str,
    payload: Section79NoticeCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    try:
        notice = generate_section_79_draft(
            db=db,
            complaint=cmp,
            recipient_type=payload.recipient_type,
            recipient_name=payload.recipient_name,
            target_indicators=payload.target_indicators,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            compliance_deadline=payload.compliance_deadline,
            custom_text=payload.custom_text,
            statutory_grounds=payload.statutory_grounds,
        )
        return Section79NoticeOut.model_validate(notice)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/notices/{notice_id}", response_model=Section79NoticeOut)
def edit_notice_draft(
    notice_id: str,
    payload: Section79NoticeUpdate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    notice = db.get(Section79Notice, notice_id)
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found.")
    try:
        updated = update_section_79_draft(
            db=db,
            notice=notice,
            draft_text=payload.draft_text,
            actor_name=current_user.full_name,
            status=payload.status,
        )
        return Section79NoticeOut.model_validate(updated)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/notices/{notice_id}/approve", response_model=Section79NoticeOut)
def approve_notice(
    notice_id: str,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    notice = db.get(Section79Notice, notice_id)
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found.")
    updated = approve_section_79_notice(db, notice, current_user.id, current_user.full_name)
    return Section79NoticeOut.model_validate(updated)


@router.get("/notices/{notice_id}/download")
def download_notice_file(
    notice_id: str,
    fmt: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    notice = db.get(Section79Notice, notice_id)
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found.")
    file_path_str = notice.pdf_path if fmt == "pdf" else notice.docx_path
    if not file_path_str:
        raise HTTPException(status_code=404, detail="Notice file missing on disk.")
    file_path = _safe_resolve_under(file_path_str, settings.NOTICES_STORAGE_DIR)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Notice file missing on disk.")
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="section79_notice_downloaded",
            entity_type="section_79_notice",
            entity_id=notice.id,
            details={"format": fmt, "status": notice.status},
        )
    )
    db.commit()
    media = "application/pdf" if fmt == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(path=str(file_path), media_type=media, filename=file_path.name)


@router.post("/complaints/{complaint_id}/transactions", response_model=TransactionOut, status_code=201)
def add_complaint_transaction(
    complaint_id: str,
    payload: TransactionCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    tx = ComplaintTransaction(
        complaint_id=cmp.id,
        payment_method=payload.payment_method,
        payment_gateway=payload.payment_gateway,
        identifier_value=payload.identifier_value,
        amount_inr=payload.amount_inr,
        transaction_ref=payload.transaction_ref,
        transaction_date=payload.transaction_date,
        is_anonymous_transfer=payload.is_anonymous_transfer,
        is_suspicious_payment=payload.is_suspicious_payment,
    )
    db.add(tx)
    db.flush()
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="complaint_transaction_recorded",
            entity_type="complaint_transaction",
            entity_id=tx.id,
            details={"complaint_id": cmp.id, "payment_method": payload.payment_method},
        )
    )
    db.commit()
    db.refresh(tx)
    return TransactionOut.model_validate(tx)


# --- Phase 5: Consolidated Reports ---
@router.post("/reports", response_model=GeneratedReportOut, status_code=201)
def create_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    complaints = db.scalars(
        select(Complaint).where(Complaint.id.in_(payload.complaint_ids))
    ).all()
    if not complaints:
        raise HTTPException(status_code=404, detail="No matching complaints found.")
    try:
        rep = generate_consolidated_report(
            db=db,
            complaints=complaints,
            report_format=payload.report_format,
            actor_name=current_user.full_name,
            report_type=payload.report_type,
            title=payload.title,
        )
        return GeneratedReportOut.model_validate(rep)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports", response_model=List[GeneratedReportOut])
def list_reports(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(GeneratedReport).order_by(GeneratedReport.created_at.desc())).all()
    return [GeneratedReportOut.model_validate(r) for r in rows]


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: str,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    rep = db.get(GeneratedReport, report_id)
    if not rep or not rep.storage_path:
        raise HTTPException(status_code=404, detail="Report file not found.")
    rep_path = _safe_resolve_under(rep.storage_path, settings.REPORTS_STORAGE_DIR)
    if not rep_path.exists():
        raise HTTPException(status_code=404, detail="Report file not found.")
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="report_downloaded",
            entity_type="generated_report",
            entity_id=rep.id,
            details={"format": rep.report_format},
        )
    )
    db.commit()
    return FileResponse(path=str(rep_path), filename=rep_path.name)


@router.get("/complaints/{complaint_id}/linked-case-report")
def get_linked_case_report_pdf(
    complaint_id: str,
    indicator: Optional[str] = Query(default=None),
    match_type: Optional[str] = Query(default=None),
    evidence_note: Optional[str] = Query(default=None),
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Linked complaint record not found.")
    pdf_bytes = build_linked_case_pdf_bytes(
        db=db,
        complaint=cmp,
        actor_name=current_user.full_name,
        indicator=indicator,
        match_type=match_type,
        evidence_note=evidence_note,
    )
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="linked_case_report_viewed",
            entity_type="complaint",
            entity_id=cmp.id,
            details={"indicator": indicator, "match_type": match_type},
        )
    )
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="linked_case_{cmp.ncrp_ack_no}.pdf"'},
    )


# --- Phase 5: Periodic Monitoring & Alerts ---
@router.post("/monitoring", response_model=MonitoringRecordOut, status_code=201)
def create_monitoring_record(
    payload: MonitoringCreateRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, payload.complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    existing = db.scalar(
        select(MonitoringRecord).where(
            MonitoringRecord.complaint_id == payload.complaint_id,
            MonitoringRecord.domain_name == payload.domain_name,
            MonitoringRecord.target_url == payload.target_url,
        )
    )
    if existing:
        existing.is_active = True
        existing.frequency_hours = payload.frequency_hours
        db.commit()
        db.refresh(existing)
        return MonitoringRecordOut.model_validate(existing)

    rec = MonitoringRecord(
        complaint_id=payload.complaint_id,
        domain_name=payload.domain_name,
        target_url=payload.target_url,
        frequency_hours=payload.frequency_hours,
        is_active=True,
        created_by_name=current_user.full_name,
    )
    db.add(rec)
    db.flush()
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="monitoring_enabled",
            entity_type="monitoring_record",
            entity_id=rec.id,
            details={"domain": payload.domain_name, "url": payload.target_url, "freq_h": payload.frequency_hours},
        )
    )
    db.commit()
    db.refresh(rec)
    return MonitoringRecordOut.model_validate(rec)


@router.get("/monitoring", response_model=List[MonitoringRecordOut])
def list_monitoring_records(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(MonitoringRecord).order_by(MonitoringRecord.created_at.desc())).all()
    return [MonitoringRecordOut.model_validate(r) for r in rows]


@router.patch("/monitoring/{record_id}", response_model=MonitoringRecordOut)
def update_monitoring_record(
    record_id: str,
    payload: MonitoringUpdateRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    rec = db.get(MonitoringRecord, record_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Monitoring record not found.")
    if payload.is_active is not None:
        rec.is_active = payload.is_active
    if payload.frequency_hours is not None:
        rec.frequency_hours = payload.frequency_hours
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="monitoring_updated",
            entity_type="monitoring_record",
            entity_id=rec.id,
            details={"is_active": rec.is_active, "frequency_hours": rec.frequency_hours},
        )
    )
    db.commit()
    db.refresh(rec)
    return MonitoringRecordOut.model_validate(rec)


@router.post("/monitoring/{record_id}/check")
def trigger_monitoring_check(
    record_id: str,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    rec = db.get(MonitoringRecord, record_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Monitoring record not found.")
    run_row, alerts = run_monitoring_check(db, rec, actor_name=current_user.full_name)
    return {
        "run_id": run_row.id,
        "status": run_row.status,
        "changes_detected": run_row.changes_detected,
        "alerts_created": len(alerts),
    }


@router.get("/monitoring/alerts", response_model=List[MonitoringAlertOut])
def list_monitoring_alerts(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(MonitoringAlert).order_by(MonitoringAlert.created_at.desc())).all()
    return [MonitoringAlertOut.model_validate(a) for a in rows]


@router.post("/monitoring/alerts/{alert_id}/acknowledge", response_model=MonitoringAlertOut)
def acknowledge_monitoring_alert(
    alert_id: str,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    al = db.get(MonitoringAlert, alert_id)
    if not al:
        raise HTTPException(status_code=404, detail="Alert not found.")
    al.is_read = True
    al.is_acknowledged = True
    if al.status == "open":
        al.status = "acknowledged"
    al.acknowledged_by_name = current_user.full_name
    al.acknowledged_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="monitoring_alert_acknowledged",
            entity_type="monitoring_alert",
            entity_id=al.id,
            details={"alert_type": al.alert_type},
        )
    )
    db.commit()
    db.refresh(al)
    return MonitoringAlertOut.model_validate(al)


# --- Indicator Verification & Manual Addition ---
@router.patch("/complaints/{complaint_id}/indicators/{link_id}")
def update_complaint_indicator(
    complaint_id: str,
    link_id: str,
    payload: ComplaintIndicatorPatch,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    link = db.scalar(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.id == link_id, ComplaintIndicator.complaint_id == complaint_id)
    )
    if not link:
        raise HTTPException(status_code=404, detail="Complaint indicator link not found.")
    if payload.officer_status is not None:
        link.officer_status = payload.officer_status
    if payload.corrected_value is not None and payload.corrected_value.strip():
        new_val = payload.corrected_value.strip()
        norm_val = new_val.lower()
        existing_ind = db.scalar(
            select(ExtractedIndicator).where(
                ExtractedIndicator.indicator_type == link.indicator.indicator_type,
                ExtractedIndicator.normalized_value == norm_val,
            )
        )
        if not existing_ind:
            existing_ind = ExtractedIndicator(
                indicator_type=link.indicator.indicator_type,
                sub_type=link.indicator.sub_type,
                raw_value=new_val,
                normalized_value=norm_val,
                validation_status="valid",
                confidence=1.0,
            )
            db.add(existing_ind)
            db.flush()
        link.indicator_id = existing_ind.id
        link.raw_matched_value = new_val
        link.officer_status = "confirmed"
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="indicator_updated",
            entity_type="complaint",
            entity_id=complaint_id,
            details={"link_id": link_id, "officer_status": link.officer_status},
        )
    )
    db.commit()
    return {"id": link.id, "officer_status": link.officer_status}


@router.post("/complaints/{complaint_id}/indicators", status_code=201)
def add_complaint_indicator(
    complaint_id: str,
    payload: ComplaintIndicatorCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    raw_val = payload.value.strip()
    norm_val = raw_val.lower()
    ind = db.scalar(
        select(ExtractedIndicator).where(
            ExtractedIndicator.indicator_type == payload.indicator_type,
            ExtractedIndicator.normalized_value == norm_val,
        )
    )
    if not ind:
        ind = ExtractedIndicator(
            indicator_type=payload.indicator_type,
            sub_type=payload.indicator_type,
            raw_value=raw_val,
            normalized_value=norm_val,
            validation_status="valid",
            confidence=1.0,
        )
        db.add(ind)
        db.flush()

    existing_link = db.scalar(
        select(ComplaintIndicator).where(
            ComplaintIndicator.complaint_id == cmp.id,
            ComplaintIndicator.indicator_id == ind.id,
            ComplaintIndicator.source_field == payload.source_field,
        )
    )
    if existing_link:
        existing_link.officer_status = "added_manually"
        db.commit()
        return {"link_id": existing_link.id, "indicator_id": ind.id}

    link = ComplaintIndicator(
        complaint_id=cmp.id,
        indicator_id=ind.id,
        source_field=payload.source_field,
        source_text_excerpt=f"Manually added by {current_user.full_name}",
        raw_matched_value=raw_val,
        extraction_method="officer_manual",
        officer_status="added_manually",
    )
    db.add(link)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="indicator_added_manually",
            entity_type="complaint",
            entity_id=cmp.id,
            details={"indicator_type": payload.indicator_type, "value": raw_val},
        )
    )
    db.commit()
    db.refresh(link)
    return {"link_id": link.id, "indicator_id": ind.id}


# --- Risk Flag Officer Agreement ---
@router.patch("/complaints/{complaint_id}/risk-flags")
def update_risk_flag_decisions(
    complaint_id: str,
    payload: RiskFlagDecisionsUpdate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    ra = db.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.complaint_id == complaint_id)
        .order_by(RiskAssessment.assessed_at.desc())
    )
    if not ra:
        raise HTTPException(status_code=404, detail="No risk assessment found for this complaint.")
    ra.officer_flag_decisions = payload.decisions
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="risk_flags_reviewed",
            entity_type="complaint",
            entity_id=complaint_id,
            details={"decisions": payload.decisions},
        )
    )
    db.commit()
    return {"risk_assessment_id": ra.id, "officer_flag_decisions": ra.officer_flag_decisions}


# --- Admin Approval / Send-Back Decision (Admin Only) ---
@router.post("/complaints/{complaint_id}/admin-decision")
def admin_case_decision(
    complaint_id: str,
    payload: AdminDecisionRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    if payload.decision == "send_back":
        if not payload.comment or not payload.comment.strip():
            raise HTTPException(status_code=400, detail="A comment is required when sending a case back to the investigator.")
        cmp.admin_review_status = "sent_back"
        cmp.admin_comment = payload.comment.strip()
        cmp.admin_reviewed_by = current_user.full_name
        cmp.admin_reviewed_at = datetime.now(timezone.utc)
        cmp.processing_status = "ready_for_review"
        db.add(
            AuditLog(
                actor_name=current_user.full_name,
                action="admin_sent_back_case",
                entity_type="complaint",
                entity_id=cmp.id,
                details={"comment": cmp.admin_comment},
            )
        )
        db.commit()
        return {"complaint_id": cmp.id, "admin_review_status": cmp.admin_review_status, "admin_comment": cmp.admin_comment}

    # approve_release: approve case and auto-generate initial Section 79(3)(b) draft if none exists
    cmp.admin_review_status = "approved"
    cmp.admin_comment = payload.comment.strip() if payload.comment else None
    cmp.admin_reviewed_by = current_user.full_name
    cmp.admin_reviewed_at = datetime.now(timezone.utc)
    cmp.processing_status = "verified"

    existing_notice = db.scalar(
        select(Section79Notice)
        .where(Section79Notice.complaint_id == cmp.id)
        .order_by(Section79Notice.version_number.desc())
    )
    generated_notice_id = existing_notice.id if existing_notice else None
    if not existing_notice:
        try:
            auto_notice = generate_section_79_draft(
                db=db,
                complaint=cmp,
                recipient_type="intermediary_platform",
                recipient_name=payload.recipient_name or "",
                target_indicators=[],
                actor_id=current_user.id,
                actor_name=current_user.full_name,
                statutory_grounds=payload.statutory_grounds,
            )
            generated_notice_id = auto_notice.id
        except ValueError:
            # E.g. complaint not verified or marked false_positive; do not crash approval
            generated_notice_id = None

    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="admin_approved_case",
            entity_type="complaint",
            entity_id=cmp.id,
            details={"generated_notice_id": generated_notice_id, "comment": cmp.admin_comment},
        )
    )
    db.commit()
    return {
        "complaint_id": cmp.id,
        "admin_review_status": cmp.admin_review_status,
        "generated_notice_id": generated_notice_id,
    }


# --- Blacklist Sources (Admin Settings) ---
@router.get("/blacklist-sources", response_model=List[BlacklistSourceOut])
def list_blacklist_sources(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(BlacklistSource).order_by(BlacklistSource.created_at.desc())).all()
    return [BlacklistSourceOut.model_validate(r) for r in rows]


@router.post("/blacklist-sources", response_model=BlacklistSourceOut, status_code=201)
def create_blacklist_source(
    payload: BlacklistSourceCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(BlacklistSource).where(BlacklistSource.name == payload.name.strip()))
    if existing:
        raise HTTPException(status_code=400, detail="Blacklist source with this name already exists.")
    src = BlacklistSource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        api_url=payload.api_url.strip() if payload.api_url else None,
        is_enabled=payload.is_enabled,
        requires_key=payload.requires_key,
    )
    db.add(src)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="blacklist_source_added",
            entity_type="blacklist_source",
            entity_id=src.name,
            details={"source_type": src.source_type},
        )
    )
    db.commit()
    db.refresh(src)
    return BlacklistSourceOut.model_validate(src)


@router.patch("/blacklist-sources/{source_id}", response_model=BlacklistSourceOut)
def toggle_blacklist_source(
    source_id: str,
    is_enabled: bool = Query(...),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    src = db.get(BlacklistSource, source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Blacklist source not found.")
    src.is_enabled = is_enabled
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="blacklist_source_toggled",
            entity_type="blacklist_source",
            entity_id=src.id,
            details={"name": src.name, "is_enabled": is_enabled},
        )
    )
    db.commit()
    db.refresh(src)
    return BlacklistSourceOut.model_validate(src)


# --- User Management & Audit Logs (Admin Only) ---
@router.get("/users", response_model=List[UserListItemOut])
def list_users(
    _user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).options(joinedload(User.role)).order_by(User.created_at.desc())).all()
    return [
        UserListItemOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            designation=u.designation,
            role=u.role.name,
            is_active=u.is_active,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.post("/users", response_model=UserListItemOut, status_code=201)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)):
        raise HTTPException(status_code=400, detail="User with this email already exists.")
    role_obj = db.scalar(select(Role).where(Role.name == payload.role))
    if not role_obj:
        role_obj = Role(name=payload.role, description=f"{payload.role.title()} role")
        db.add(role_obj)
        db.flush()
    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        designation=payload.designation.strip() if payload.designation else None,
        role_id=role_obj.id,
        is_active=True,
    )
    db.add(user)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="user_created",
            entity_type="user",
            entity_id=email_norm,
            details={"role": payload.role, "full_name": user.full_name},
        )
    )
    db.commit()
    db.refresh(user)
    return UserListItemOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        designation=user.designation,
        role=role_obj.name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get("/audit-logs", response_model=List[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [AuditLogOut.model_validate(r) for r in rows]


# --- Watch List Export ---
@router.get("/monitoring/export")
def export_monitoring_records(
    fmt: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(MonitoringRecord).order_by(MonitoringRecord.created_at.desc())).all()
    headers = ["ID", "Complaint ID", "Domain", "Target URL", "Frequency (Hours)", "Active", "Last Status", "Last Checked", "Created By"]
    data_rows = [
        [
            r.id,
            r.complaint_id,
            r.domain_name or "",
            r.target_url or "",
            r.frequency_hours,
            "Yes" if r.is_active else "No",
            r.last_status or "not_checked",
            r.last_checked_at.isoformat() if r.last_checked_at else "",
            r.created_by_name or "",
        ]
        for r in rows
    ]
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(data_rows)
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=watch_list.csv"},
        )
    wb = Workbook()
    ws = wb.active
    ws.title = "Watch List"
    ws.append(headers)
    for row in data_rows:
        ws.append(row)
    out_buf = io.BytesIO()
    wb.save(out_buf)
    return Response(
        content=out_buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=watch_list.xlsx"},
    )


@router.post("/monitoring/alerts/{alert_id}/resolve", response_model=MonitoringAlertOut)
def resolve_monitoring_alert(
    alert_id: str,
    payload: AlertResolveRequest,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    al = db.get(MonitoringAlert, alert_id)
    if not al:
        raise HTTPException(status_code=404, detail="Alert not found.")
    al.is_read = True
    al.is_acknowledged = True
    al.status = "resolved"
    al.resolved_by_name = current_user.full_name
    al.resolved_at = datetime.now(timezone.utc)
    al.resolution_note = payload.resolution_note
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="monitoring_alert_resolved",
            entity_type="monitoring_alert",
            entity_id=al.id,
            details={"resolution_note": payload.resolution_note},
        )
    )
    db.commit()
    db.refresh(al)
    return MonitoringAlertOut.model_validate(al)


# --- Indicator Verification & Manual Addition ---
@router.patch("/complaints/{complaint_id}/indicators/{link_id}")
def update_complaint_indicator(
    complaint_id: str,
    link_id: str,
    payload: ComplaintIndicatorPatch,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    link = db.scalar(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.id == link_id, ComplaintIndicator.complaint_id == complaint_id)
    )
    if not link:
        raise HTTPException(status_code=404, detail="Complaint indicator link not found.")
    if payload.officer_status is not None:
        link.officer_status = payload.officer_status
    if payload.corrected_value is not None and payload.corrected_value.strip():
        new_val = payload.corrected_value.strip()
        norm_val = new_val.lower()
        existing_ind = db.scalar(
            select(ExtractedIndicator).where(
                ExtractedIndicator.indicator_type == link.indicator.indicator_type,
                ExtractedIndicator.normalized_value == norm_val,
            )
        )
        if not existing_ind:
            existing_ind = ExtractedIndicator(
                indicator_type=link.indicator.indicator_type,
                sub_type=link.indicator.sub_type,
                raw_value=new_val,
                normalized_value=norm_val,
                validation_status="valid",
                confidence=1.0,
            )
            db.add(existing_ind)
            db.flush()
        link.indicator_id = existing_ind.id
        link.raw_matched_value = new_val
        link.officer_status = "confirmed"
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="indicator_updated",
            entity_type="complaint",
            entity_id=complaint_id,
            details={"link_id": link_id, "officer_status": link.officer_status},
        )
    )
    db.commit()
    return {"id": link.id, "officer_status": link.officer_status}


@router.post("/complaints/{complaint_id}/indicators", status_code=201)
def add_complaint_indicator(
    complaint_id: str,
    payload: ComplaintIndicatorCreate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    raw_val = payload.value.strip()
    norm_val = raw_val.lower()
    ind = db.scalar(
        select(ExtractedIndicator).where(
            ExtractedIndicator.indicator_type == payload.indicator_type,
            ExtractedIndicator.normalized_value == norm_val,
        )
    )
    if not ind:
        ind = ExtractedIndicator(
            indicator_type=payload.indicator_type,
            sub_type=payload.indicator_type,
            raw_value=raw_val,
            normalized_value=norm_val,
            validation_status="valid",
            confidence=1.0,
        )
        db.add(ind)
        db.flush()

    existing_link = db.scalar(
        select(ComplaintIndicator).where(
            ComplaintIndicator.complaint_id == cmp.id,
            ComplaintIndicator.indicator_id == ind.id,
            ComplaintIndicator.source_field == payload.source_field,
        )
    )
    if existing_link:
        existing_link.officer_status = "added_manually"
        db.commit()
        return {"link_id": existing_link.id, "indicator_id": ind.id}

    link = ComplaintIndicator(
        complaint_id=cmp.id,
        indicator_id=ind.id,
        source_field=payload.source_field,
        source_text_excerpt=f"Manually added by {current_user.full_name}",
        raw_matched_value=raw_val,
        extraction_method="officer_manual",
        officer_status="added_manually",
    )
    db.add(link)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="indicator_added_manually",
            entity_type="complaint",
            entity_id=cmp.id,
            details={"indicator_type": payload.indicator_type, "value": raw_val},
        )
    )
    db.commit()
    db.refresh(link)
    return {"link_id": link.id, "indicator_id": ind.id}


# --- Risk Flag Officer Agreement ---
@router.patch("/complaints/{complaint_id}/risk-flags")
def update_risk_flag_decisions(
    complaint_id: str,
    payload: RiskFlagDecisionsUpdate,
    current_user: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    ra = db.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.complaint_id == complaint_id)
        .order_by(RiskAssessment.assessed_at.desc())
    )
    if not ra:
        raise HTTPException(status_code=404, detail="No risk assessment found for this complaint.")
    ra.officer_flag_decisions = payload.decisions
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="risk_flags_reviewed",
            entity_type="complaint",
            entity_id=complaint_id,
            details={"decisions": payload.decisions},
        )
    )
    db.commit()
    return {"risk_assessment_id": ra.id, "officer_flag_decisions": ra.officer_flag_decisions}


# --- Admin Approval / Send-Back Decision (Admin Only) ---
@router.post("/complaints/{complaint_id}/admin-decision")
def admin_case_decision(
    complaint_id: str,
    payload: AdminDecisionRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    cmp = db.get(Complaint, complaint_id)
    if not cmp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    if payload.decision == "send_back":
        if not payload.comment or not payload.comment.strip():
            raise HTTPException(status_code=400, detail="A comment is required when sending a case back to the investigator.")
        cmp.admin_review_status = "sent_back"
        cmp.admin_comment = payload.comment.strip()
        cmp.admin_reviewed_by = current_user.full_name
        cmp.admin_reviewed_at = datetime.now(timezone.utc)
        cmp.processing_status = "ready_for_review"
        db.add(
            AuditLog(
                actor_name=current_user.full_name,
                action="admin_sent_back_case",
                entity_type="complaint",
                entity_id=cmp.id,
                details={"comment": cmp.admin_comment},
            )
        )
        db.commit()
        return {"complaint_id": cmp.id, "admin_review_status": cmp.admin_review_status, "admin_comment": cmp.admin_comment}

    # approve_release: approve case and auto-generate initial Section 79(3)(b) draft if none exists
    cmp.admin_review_status = "approved"
    cmp.admin_comment = payload.comment.strip() if payload.comment else None
    cmp.admin_reviewed_by = current_user.full_name
    cmp.admin_reviewed_at = datetime.now(timezone.utc)
    cmp.processing_status = "verified"

    existing_notice = db.scalar(
        select(Section79Notice)
        .where(Section79Notice.complaint_id == cmp.id)
        .order_by(Section79Notice.version_number.desc())
    )
    generated_notice_id = existing_notice.id if existing_notice else None
    if not existing_notice:
        try:
            auto_notice = generate_section_79_draft(
                db=db,
                complaint=cmp,
                recipient_type="intermediary_platform",
                recipient_name=payload.recipient_name or "",
                target_indicators=[],
                actor_id=current_user.id,
                actor_name=current_user.full_name,
                statutory_grounds=payload.statutory_grounds,
            )
            generated_notice_id = auto_notice.id
        except ValueError:
            # E.g. complaint not verified or marked false_positive; do not crash approval
            generated_notice_id = None

    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="admin_approved_case",
            entity_type="complaint",
            entity_id=cmp.id,
            details={"generated_notice_id": generated_notice_id, "comment": cmp.admin_comment},
        )
    )
    db.commit()
    return {
        "complaint_id": cmp.id,
        "admin_review_status": cmp.admin_review_status,
        "generated_notice_id": generated_notice_id,
    }


# --- Blacklist Sources (Admin Settings) ---
@router.get("/blacklist-sources", response_model=List[BlacklistSourceOut])
def list_blacklist_sources(
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(BlacklistSource).order_by(BlacklistSource.created_at.desc())).all()
    return [BlacklistSourceOut.model_validate(r) for r in rows]


@router.post("/blacklist-sources", response_model=BlacklistSourceOut, status_code=201)
def create_blacklist_source(
    payload: BlacklistSourceCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(BlacklistSource).where(BlacklistSource.name == payload.name.strip()))
    if existing:
        raise HTTPException(status_code=400, detail="Blacklist source with this name already exists.")
    src = BlacklistSource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        api_url=payload.api_url.strip() if payload.api_url else None,
        is_enabled=payload.is_enabled,
        requires_key=payload.requires_key,
    )
    db.add(src)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="blacklist_source_added",
            entity_type="blacklist_source",
            entity_id=src.name,
            details={"source_type": src.source_type},
        )
    )
    db.commit()
    db.refresh(src)
    return BlacklistSourceOut.model_validate(src)


@router.patch("/blacklist-sources/{source_id}", response_model=BlacklistSourceOut)
def toggle_blacklist_source(
    source_id: str,
    is_enabled: bool = Query(...),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    src = db.get(BlacklistSource, source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Blacklist source not found.")
    src.is_enabled = is_enabled
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="blacklist_source_toggled",
            entity_type="blacklist_source",
            entity_id=src.id,
            details={"name": src.name, "is_enabled": is_enabled},
        )
    )
    db.commit()
    db.refresh(src)
    return BlacklistSourceOut.model_validate(src)


# --- User Management & Audit Logs (Admin Only) ---
@router.get("/users", response_model=List[UserListItemOut])
def list_users(
    _user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).options(joinedload(User.role)).order_by(User.created_at.desc())).all()
    return [
        UserListItemOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            designation=u.designation,
            role=u.role.name,
            is_active=u.is_active,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.post("/users", response_model=UserListItemOut, status_code=201)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)):
        raise HTTPException(status_code=400, detail="User with this email already exists.")
    role_obj = db.scalar(select(Role).where(Role.name == payload.role))
    if not role_obj:
        role_obj = Role(name=payload.role, description=f"{payload.role.title()} role")
        db.add(role_obj)
        db.flush()
    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        designation=payload.designation.strip() if payload.designation else None,
        role_id=role_obj.id,
        is_active=True,
    )
    db.add(user)
    db.add(
        AuditLog(
            actor_name=current_user.full_name,
            action="user_created",
            entity_type="user",
            entity_id=email_norm,
            details={"role": payload.role, "full_name": user.full_name},
        )
    )
    db.commit()
    db.refresh(user)
    return UserListItemOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        designation=user.designation,
        role=role_obj.name,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get("/audit-logs", response_model=List[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [AuditLogOut.model_validate(r) for r in rows]


# --- Watch List Export ---
@router.get("/monitoring/export")
def export_monitoring_records(
    fmt: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    _user: User = Depends(require_roles("viewer", "officer", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(MonitoringRecord).order_by(MonitoringRecord.created_at.desc())).all()
    headers = ["ID", "Complaint ID", "Domain", "Target URL", "Frequency (Hours)", "Active", "Last Status", "Last Checked", "Created By"]
    data_rows = [
        [
            r.id,
            r.complaint_id,
            r.domain_name or "",
            r.target_url or "",
            r.frequency_hours,
            "Yes" if r.is_active else "No",
            r.last_status or "not_checked",
            r.last_checked_at.isoformat() if r.last_checked_at else "",
            r.created_by_name or "",
        ]
        for r in rows
    ]
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(data_rows)
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=watch_list.csv"},
        )
    wb = Workbook()
    ws = wb.active
    ws.title = "Watch List"
    ws.append(headers)
    for row in data_rows:
        ws.append(row)
    out_buf = io.BytesIO()
    wb.save(out_buf)
    return Response(
        content=out_buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=watch_list.xlsx"},
    )
