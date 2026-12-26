import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    designation: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    role: Mapped[Role] = relationship()


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    uploaded_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invalid_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    error_details: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    detected_headers: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    mapped_columns: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    uploaded_by: Mapped[Optional[User]] = relationship()
    complaints: Mapped[List["Complaint"]] = relationship(back_populates="upload_batch")


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    ncrp_ack_no: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    complaint_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    state_district: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    jurisdiction_details: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reported_category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    amount_lost_inr: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    narrative_text: Mapped[str] = mapped_column(Text, nullable=False)
    crime_additional_info: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suspect_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_references: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_extraction_status: Mapped[str] = mapped_column(String(64), default="unavailable_not_configured", nullable=False)
    raw_row_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    upload_batch_id: Mapped[str] = mapped_column(ForeignKey("upload_batches.id"), nullable=False, index=True)
    processing_status: Mapped[str] = mapped_column(String(32), default="new", nullable=False, index=True)
    admin_review_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    admin_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    admin_reviewed_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    admin_reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    upload_batch: Mapped[UploadBatch] = relationship(back_populates="complaints")
    indicator_links: Mapped[List["ComplaintIndicator"]] = relationship(back_populates="complaint", cascade="all, delete-orphan")
    verifications: Mapped[List["VerificationDecision"]] = relationship(back_populates="complaint", cascade="all, delete-orphan")


class ExtractedIndicator(Base):
    __tablename__ = "extracted_indicators"
    __table_args__ = (
        UniqueConstraint("indicator_type", "normalized_value", name="uq_indicator_type_norm"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    indicator_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    sub_type: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    validation_status: Mapped[str] = mapped_column(String(32), default="valid", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.95, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    complaint_links: Mapped[List["ComplaintIndicator"]] = relationship(back_populates="indicator", cascade="all, delete-orphan")


class ComplaintIndicator(Base):
    __tablename__ = "complaint_indicators"
    __table_args__ = (
        UniqueConstraint("complaint_id", "indicator_id", "source_field", name="uq_complaint_indicator_field"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    indicator_id: Mapped[str] = mapped_column(ForeignKey("extracted_indicators.id", ondelete="CASCADE"), nullable=False, index=True)
    source_field: Mapped[str] = mapped_column(String(64), nullable=False)
    source_text_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    raw_matched_value: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(32), default="regex_pattern", nullable=False)
    officer_status: Mapped[str] = mapped_column(String(32), default="unreviewed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    complaint: Mapped[Complaint] = relationship(back_populates="indicator_links")
    indicator: Mapped[ExtractedIndicator] = relationship(back_populates="complaint_links")


class VerificationDecision(Base):
    __tablename__ = "verification_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    officer_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    officer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), default="accept_ai", nullable=False)
    decision: Mapped[str] = mapped_column(String(64), nullable=False)
    original_ai_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    final_category: Mapped[str] = mapped_column(String(64), nullable=False)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommended_action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confirmed_red_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    rejected_red_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evidence_references: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    remarks: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    complaint: Mapped[Complaint] = relationship(back_populates="verifications")


class LocalIntelligenceRecord(Base):
    __tablename__ = "local_intelligence_records"
    __table_args__ = (
        UniqueConstraint("indicator_type", "normalized_value", "source", name="uq_local_intel_ind_src"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    indicator_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    normalized_value: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="not_checked", nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[Optional[str]] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=True, index=True)
    upload_batch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("upload_batches.id", ondelete="SET NULL"), nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    access_restricted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ComplaintSuspect(Base):
    __tablename__ = "complaint_suspects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    name_or_alias: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    social_handle: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ComplaintTransaction(Base):
    __tablename__ = "complaint_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_method: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    payment_gateway: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    identifier_value: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    amount_inr: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    transaction_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    transaction_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_anonymous_transfer: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    is_suspicious_payment: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    domain_name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    registrable_domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Website(Base):
    __tablename__ = "websites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    domain_id: Mapped[Optional[str]] = mapped_column(ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    url: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    website_type: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    inspection_outcome: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_inspected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class WebsiteInspection(Base):
    __tablename__ = "website_inspections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    website_id: Mapped[Optional[str]] = mapped_column(ForeignKey("websites.id", ondelete="SET NULL"), nullable=True)
    original_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    page_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    inspection_status: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    redirect_chain: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    visible_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detected_forms: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    login_fields: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    payment_sections: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    contact_info: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    suspicious_claims: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    screenshot_evidence_id: Mapped[Optional[str]] = mapped_column(ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True)
    screenshot_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BlacklistLookup(Base):
    __tablename__ = "blacklist_lookups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    domain_id: Mapped[Optional[str]] = mapped_column(ForeignKey("domains.id", ondelete="SET NULL"), nullable=True, index=True)
    complaint_id: Mapped[Optional[str]] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=True, index=True)
    indicator_value: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    source_scope: Mapped[str] = mapped_column(String(32), nullable=False)  # "local_officer" | "authorised_external"
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    reported_category: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    source_confidence: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_reference: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)  # confirmed_blacklisted | reported | suspected | not_found | unknown
    raw_status: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lookup_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DomainIntelligence(Base):
    __tablename__ = "domain_intelligence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id", ondelete="CASCADE"), nullable=False, index=True)
    registrar: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creation_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    expiry_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    domain_age_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    domain_status: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    abuse_contact: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    registrar_contact: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    dns_records: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    resolved_ips: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    hosting_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    hosting_provider: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    asn: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    cdn_proxy_indicators: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    ssl_issuer: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ssl_valid_from: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ssl_valid_to: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ssl_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    https_available: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    ssl_fingerprint_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    blacklist_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    blacklist_source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    retrieval_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    whois_raw: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class RiskRuleConfig(Base):
    __tablename__ = "risk_rule_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payment_weights: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    overall_weights: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    thresholds: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    fraud_categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    warning_sign_points: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    payment_indicators: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PaymentAssessment(Base):
    __tablename__ = "payment_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    config_version: Mapped[str] = mapped_column(String(64), nullable=False)
    detected_modes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extracted_identifiers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    verified_transactions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    red_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    payment_risk_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    data_availability_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    config_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    fraud_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    alternative_categories: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    classification_explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payment_red_flags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    website_red_flags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    red_flag_percentage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overall_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    risk_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    factor_contributions: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    positive_indicators: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    negative_indicators: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    missing_information: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    supporting_evidence: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    rule_certainty: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    external_source_confidence: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    llm_reported_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_completeness: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ai_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    llm_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    llm_model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    llm_format: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    llm_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provenance_breakdown: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    officer_flag_decisions: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    action_recommended: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Section79Notice(Base):
    __tablename__ = "section_79_notices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    verification_decision_id: Mapped[str] = mapped_column(ForeignKey("verification_decisions.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    recipient_type: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_indicators: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    legal_basis: Mapped[str] = mapped_column(String(255), default="Information Technology Act, 2000 — Section 79(3)(b)", nullable=False)
    compliance_deadline: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    draft_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)  # draft | officer_approved
    drafted_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    drafted_by_name: Mapped[str] = mapped_column(String(255), nullable=False)
    approved_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_by_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    docx_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    pdf_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MonitoringRecord(Base):
    __tablename__ = "monitoring_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    domain_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    target_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    frequency_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_snapshot: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    last_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MonitoringRun(Base):
    __tablename__ = "monitoring_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    monitoring_record_id: Mapped[str] = mapped_column(ForeignKey("monitoring_records.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    changes_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    snapshot: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MonitoringAlert(Base):
    __tablename__ = "monitoring_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    monitoring_record_id: Mapped[str] = mapped_column(ForeignKey("monitoring_records.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    current_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)  # open | acknowledged | resolved
    acknowledged_by_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GeneratedReport(Base):
    __tablename__ = "generated_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    complaint_id: Mapped[Optional[str]] = mapped_column(ForeignKey("complaints.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    report_format: Mapped[str] = mapped_column(String(16), nullable=False)
    complaint_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    storage_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_name: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BlacklistSource(Base):
    __tablename__ = "blacklist_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="domain", nullable=False)
    api_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_key: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
