from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class UserProfileOut(BaseModel):
    id: str
    email: str
    full_name: str
    designation: Optional[str]
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileOut


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    database_connected: bool


class UploadBatchOut(BaseModel):
    id: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    total_rows: int
    imported_count: int
    invalid_count: int
    duplicate_count: int
    processing_status: str
    error_details: List[Dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class LocalIntelRecordCreate(BaseModel):
    indicator_type: str = Field(min_length=2, max_length=48)
    normalized_value: str = Field(min_length=2, max_length=512)
    status: str = Field(
        pattern="^(new|previously_reported|blacklisted|under_monitoring|previously_actioned|whitelisted_benign|unknown|not_checked)$"
    )
    source: str = Field(min_length=2, max_length=255)
    reference: Optional[str] = Field(default=None, max_length=255)
    reason: Optional[str] = Field(default=None, max_length=1000)


class LocalIntelRecordOut(BaseModel):
    id: str
    indicator_type: str
    normalized_value: str
    status: str
    source: str
    reference: Optional[str]
    reason: Optional[str]
    observed_at: datetime

    model_config = {"from_attributes": True}


class ExtractedIndicatorOut(BaseModel):
    id: str
    indicator_type: str
    sub_type: str
    raw_value: str
    normalized_value: str
    source_field: str
    source_text_excerpt: str
    extraction_method: str
    validation_status: str
    confidence: float
    local_intel_status: str
    local_intel_source: Optional[str] = None
    local_intel_reference: Optional[str] = None
    local_intel_reason: Optional[str] = None
    local_intel_observed_at: Optional[datetime] = None


class CorrelatedComplaintOut(BaseModel):
    link_kind: str  # "complaint" | "intelligence_record"
    target_complaint_id: Optional[str] = None
    target_ack_no: str
    target_district: Optional[str]
    shared_indicator: str
    indicator_type: str
    match_quality: str  # "exact" | "approximate"
    match_reason: str
    source_field: str
    target_field: str
    intel_status: Optional[str] = None
    intel_source: Optional[str] = None
    intel_reference: Optional[str] = None
    lead_note: str


class VerificationOut(BaseModel):
    id: str
    officer_name: str
    action_type: str
    decision: str
    original_ai_category: Optional[str]
    final_category: str
    decision_reason: Optional[str]
    recommended_action: Optional[str]
    confirmed_red_flags: List[str]
    rejected_red_flags: List[str]
    evidence_references: List[str]
    remarks: str
    decided_at: datetime

    model_config = {"from_attributes": True}


class VerificationCreate(BaseModel):
    officer_name: str = Field(default="Insp. R. Karthikeyan", min_length=2, max_length=255)
    action_type: str = Field(
        default="accept_ai",
        pattern="^(accept_ai|modify_classification|reject_classification|further_examination|benign_false_positive)$",
    )
    decision: str = Field(pattern="^(confirmed_fraud|suspicious_monitor|false_positive|needs_more_info)$")
    final_category: str = Field(min_length=2, max_length=64)
    decision_reason: Optional[str] = Field(default=None, max_length=2000)
    recommended_action: Optional[str] = Field(default=None, max_length=2000)
    confirmed_red_flags: List[str] = []
    rejected_red_flags: List[str] = []
    evidence_references: List[str] = []
    remarks: str = Field(min_length=1, max_length=4000)


class ComplaintSummaryOut(BaseModel):
    id: str
    ncrp_ack_no: str
    complaint_date: Optional[str]
    state_district: Optional[str]
    jurisdiction_details: Optional[str]
    reported_category: Optional[str]
    amount_lost_inr: Optional[float]
    narrative_text: str
    processing_status: str
    indicator_count: int
    correlation_count: int
    latest_verification: Optional[VerificationOut]
    created_at: datetime
    updated_at: datetime


class WebsiteInspectRequest(BaseModel):
    url: str = Field(min_length=4, max_length=1024)


class WebsiteInspectionOut(BaseModel):
    id: str
    original_url: str
    final_url: Optional[str]
    http_status: Optional[int]
    page_title: Optional[str]
    inspection_status: str
    failure_reason: Optional[str]
    redirect_chain: List[str]
    visible_text: Optional[str]
    detected_forms: List[Dict[str, Any]]
    login_fields: List[str]
    payment_sections: List[str]
    contact_info: List[str]
    suspicious_claims: List[str]
    screenshot_evidence_id: Optional[str]
    screenshot_sha256: Optional[str]
    inspected_at: datetime

    model_config = {"from_attributes": True}


class DomainEnrichRequest(BaseModel):
    domain_name: str = Field(min_length=3, max_length=255)
    force_refresh: bool = False


class DomainIntelOut(BaseModel):
    id: str
    domain_name: str
    registrar: Optional[str]
    creation_date: Optional[str]
    expiry_date: Optional[str]
    domain_age_days: Optional[int]
    domain_status: Optional[List[str]]
    abuse_contact: Optional[str]
    registrar_contact: Optional[str]
    dns_records: Optional[Dict[str, List[str]]]
    resolved_ips: Optional[List[str]]
    hosting_ip: Optional[str]
    hosting_provider: Optional[str]
    asn: Optional[str]
    cdn_proxy_indicators: Optional[List[str]]
    ssl_issuer: Optional[str]
    ssl_valid_from: Optional[str]
    ssl_valid_to: Optional[str]
    ssl_error: Optional[str]
    https_available: Optional[bool]
    ssl_fingerprint_sha256: Optional[str]
    source: Optional[str]
    retrieval_status: Optional[str]
    fetched_at: Optional[datetime]


class BlacklistLookupOut(BaseModel):
    id: str
    indicator_value: str
    source_scope: str
    source_name: str
    reported_category: Optional[str]
    source_confidence: Optional[str]
    source_reference: Optional[str]
    outcome: str
    raw_status: Optional[str]
    lookup_timestamp: datetime

    model_config = {"from_attributes": True}


class TransactionCreate(BaseModel):
    payment_method: str = Field(min_length=2, max_length=64)
    payment_gateway: Optional[str] = Field(default=None, max_length=255)
    identifier_value: Optional[str] = Field(default=None, max_length=512)
    amount_inr: Optional[float] = Field(default=None, ge=0)
    transaction_ref: Optional[str] = Field(default=None, max_length=128)
    transaction_date: Optional[str] = Field(default=None, max_length=64)
    is_anonymous_transfer: bool = False
    is_suspicious_payment: bool = False


class TransactionOut(BaseModel):
    id: str
    complaint_id: str
    payment_method: Optional[str]
    payment_gateway: Optional[str]
    identifier_value: Optional[str]
    amount_inr: Optional[float]
    transaction_ref: Optional[str]
    transaction_date: Optional[str]
    is_anonymous_transfer: Optional[bool]
    is_suspicious_payment: Optional[bool]
    created_at: datetime

    model_config = {"from_attributes": True}


class RiskRuleConfigOut(BaseModel):
    id: str
    version: str
    is_active: bool
    payment_weights: Dict[str, float]
    overall_weights: Dict[str, float]
    thresholds: Dict[str, float]
    fraud_categories: List[Dict[str, str]]
    created_at: datetime

    model_config = {"from_attributes": True}


class RiskRuleConfigUpdate(BaseModel):
    version: str = Field(min_length=2, max_length=64)
    payment_weights: Dict[str, float]
    overall_weights: Dict[str, float]
    thresholds: Dict[str, float]
    fraud_categories: Optional[List[Dict[str, str]]] = None


class PaymentAssessmentOut(BaseModel):
    id: str
    complaint_id: str
    config_version: str
    detected_modes: List[str]
    extracted_identifiers: List[Dict[str, Any]]
    verified_transactions: List[Dict[str, Any]]
    red_flags: List[Dict[str, Any]]
    payment_risk_score: Optional[float]
    risk_level: str
    data_availability_note: Optional[str]
    assessed_at: datetime

    model_config = {"from_attributes": True}


class RiskAssessmentOut(BaseModel):
    id: str
    complaint_id: str
    config_version: Optional[str]
    fraud_type: Optional[str]
    alternative_categories: Optional[List[str]]
    classification_explanation: Optional[str]
    payment_red_flags: Optional[List[Dict[str, Any]]]
    website_red_flags: Optional[List[str]]
    overall_score: Optional[float]
    risk_level: Optional[str]
    factor_contributions: Optional[List[Dict[str, Any]]]
    positive_indicators: Optional[List[str]]
    negative_indicators: Optional[List[str]]
    missing_information: Optional[List[str]]
    supporting_evidence: Optional[List[str]]
    rule_certainty: Optional[str]
    external_source_confidence: Optional[str]
    llm_reported_confidence: Optional[float]
    evidence_completeness: Optional[float]
    llm_available: bool
    llm_model: Optional[str]
    llm_format: Optional[str]
    llm_summary: Optional[str]
    provenance_breakdown: Optional[Dict[str, Any]]
    assessed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class OrchestrateResponseOut(BaseModel):
    payment_assessment: PaymentAssessmentOut
    risk_assessment: RiskAssessmentOut


class Section79NoticeCreate(BaseModel):
    recipient_type: str = Field(min_length=2, max_length=64)
    recipient_name: str = Field(default="", max_length=255)
    target_indicators: List[str] = []
    compliance_deadline: Optional[str] = Field(default=None, max_length=128)
    custom_text: Optional[str] = None


class Section79NoticeOut(BaseModel):
    id: str
    complaint_id: str
    verification_decision_id: str
    version_number: int
    recipient_type: str
    recipient_name: str
    target_indicators: List[str]
    legal_basis: str
    compliance_deadline: Optional[str]
    draft_text: str
    status: str
    drafted_by_name: str
    approved_by_name: Optional[str]
    approved_at: Optional[datetime]
    sha256_hash: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ReportCreateRequest(BaseModel):
    complaint_ids: List[str] = Field(min_length=1)
    report_format: str = Field(pattern="^(pdf|docx|csv|xlsx)$")
    report_type: str = Field(default="single_complaint", max_length=64)
    title: Optional[str] = Field(default=None, max_length=255)


class GeneratedReportOut(BaseModel):
    id: str
    complaint_id: Optional[str]
    title: Optional[str]
    report_type: str
    report_format: str
    complaint_count: int
    created_by_name: Optional[str]
    sha256_hash: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class MonitoringCreateRequest(BaseModel):
    complaint_id: str
    domain_name: Optional[str] = None
    target_url: Optional[str] = None
    frequency_hours: int = Field(default=24, ge=1, le=168)


class MonitoringUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    frequency_hours: Optional[int] = Field(default=None, ge=1, le=168)


class MonitoringRecordOut(BaseModel):
    id: str
    complaint_id: str
    domain_name: Optional[str]
    target_url: Optional[str]
    frequency_hours: int
    is_active: bool
    last_status: Optional[str]
    last_error: Optional[str]
    last_checked_at: Optional[datetime]
    created_by_name: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class MonitoringAlertOut(BaseModel):
    id: str
    monitoring_record_id: str
    alert_type: str
    previous_value: Optional[str]
    current_value: Optional[str]
    details: Optional[Dict[str, Any]]
    is_read: bool
    is_acknowledged: bool
    status: str
    acknowledged_by_name: Optional[str]
    acknowledged_at: Optional[datetime]
    resolved_by_name: Optional[str]
    resolved_at: Optional[datetime]
    resolution_note: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class AlertResolveRequest(BaseModel):
    resolution_note: str = Field(default="Reviewed by officer.", max_length=1000)


class ComplaintDetailOut(ComplaintSummaryOut):
    crime_additional_info: Optional[str]
    suspect_details: Optional[str]
    evidence_references: Optional[str]
    ai_extraction_status: str
    raw_row_json: Dict[str, Any]
    upload_batch_id: str
    indicators: List[ExtractedIndicatorOut]
    correlations: List[CorrelatedComplaintOut]
    verifications: List[VerificationOut]
    website_inspections: List[WebsiteInspectionOut] = []
    domain_intel: List[DomainIntelOut] = []
    blacklist_lookups: List[BlacklistLookupOut] = []
    latest_payment_assessment: Optional[PaymentAssessmentOut] = None
    latest_risk_assessment: Optional[RiskAssessmentOut] = None
    risk_assessment_history: List[RiskAssessmentOut] = []
    notices: List[Section79NoticeOut] = []
    monitoring_records: List[MonitoringRecordOut] = []


class DashboardSummaryOut(BaseModel):
    total_complaints: int
    investigations_in_progress: int
    awaiting_officer_review: int
    verified_count: int
    total_upload_batches: int
    total_indicators_extracted: int
