const API_BASE =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1';

const TOKEN_STORAGE_KEY = 'cyber_patrol_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getStoredToken();
  const headers: Record<string, string> = { ...(extra ?? {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  designation: string | null;
  role: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface BackendUploadBatch {
  id: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  total_rows: number;
  imported_count: number;
  invalid_count: number;
  duplicate_count: number;
  processing_status: string;
  error_details: {
    row: number;
    ack_no: string | null;
    type: 'invalid' | 'duplicate';
    message: string;
  }[];
  detected_headers?: string[] | null;
  mapped_columns?: Record<string, string> | null;
  extraction_counts?: Record<string, number>;
  created_at: string;
}

export interface BackendVerification {
  id: string;
  officer_name: string;
  action_type: string;
  decision: 'confirmed_fraud' | 'suspicious_monitor' | 'false_positive' | 'needs_more_info';
  original_ai_category: string | null;
  final_category: string;
  decision_reason: string | null;
  recommended_action: string | null;
  confirmed_red_flags: string[];
  rejected_red_flags: string[];
  evidence_references: string[];
  remarks: string;
  decided_at: string;
}

export interface BackendSection79Notice {
  id: string;
  complaint_id: string;
  verification_decision_id: string;
  version_number: number;
  recipient_type: string;
  recipient_name: string;
  target_indicators: string[];
  legal_basis: string;
  compliance_deadline: string | null;
  draft_text: string;
  status: 'draft' | 'under_review' | 'officer_approved';
  drafted_by_name: string;
  approved_by_name: string | null;
  approved_at: string | null;
  sha256_hash: string | null;
  created_at: string;
}

export interface BackendGeneratedReport {
  id: string;
  complaint_id: string | null;
  title: string | null;
  report_type: string;
  report_format: string;
  complaint_count: number;
  created_by_name: string | null;
  sha256_hash: string | null;
  created_at: string;
}

export interface BackendMonitoringRecord {
  id: string;
  complaint_id: string;
  domain_name: string | null;
  target_url: string | null;
  frequency_hours: number;
  is_active: boolean;
  last_status: string | null;
  last_error: string | null;
  last_checked_at: string | null;
  created_by_name: string | null;
  created_at: string;
}

export interface BackendMonitoringAlert {
  id: string;
  monitoring_record_id: string;
  alert_type: string;
  previous_value: string | null;
  current_value: string | null;
  details: Record<string, unknown> | null;
  is_read: boolean;
  is_acknowledged: boolean;
  status: 'open' | 'acknowledged' | 'resolved';
  acknowledged_by_name: string | null;
  resolved_by_name: string | null;
  resolution_note: string | null;
  created_at: string;
}

export interface BackendComplaintSummary {
  id: string;
  ncrp_ack_no: string;
  complaint_date: string | null;
  state_district: string | null;
  jurisdiction_details: string | null;
  reported_category: string | null;
  amount_lost_inr: number | null;
  narrative_text: string;
  processing_status: string;
  admin_review_status?: string | null;
  admin_comment?: string | null;
  admin_reviewed_by?: string | null;
  admin_reviewed_at?: string | null;
  primary_indicator?: string | null;
  looks_like_domain?: string | null;
  seen_before?: boolean;
  risk_level?: string | null;
  overall_score?: number | null;
  fraud_type?: string | null;
  indicator_count: number;
  correlation_count: number;
  notice_count?: number;
  latest_notice_status?: string | null;
  latest_verification: BackendVerification | null;
  created_at: string;
  updated_at: string;
}

export interface BackendIndicator {
  id: string;
  link_id?: string;
  indicator_type: string;
  sub_type: string;
  raw_value: string;
  normalized_value: string;
  source_field: string;
  source_text_excerpt: string;
  extraction_method: string;
  officer_status?: string;
  validation_status: string;
  confidence: number;
  local_intel_status: string;
  local_intel_source: string | null;
  local_intel_reference: string | null;
  local_intel_reason: string | null;
}

export interface BackendWebsiteInspection {
  id: string;
  original_url: string;
  final_url: string | null;
  http_status: number | null;
  page_title: string | null;
  inspection_status: string;
  failure_reason: string | null;
  redirect_chain: string[];
  visible_text: string | null;
  detected_forms: Record<string, unknown>[];
  login_fields: string[];
  payment_sections: string[];
  contact_info: string[];
  suspicious_claims: string[];
  screenshot_evidence_id: string | null;
  screenshot_sha256: string | null;
  inspected_at: string;
}

export interface BackendDomainIntel {
  id: string;
  domain_name: string;
  registrar: string | null;
  creation_date: string | null;
  expiry_date: string | null;
  domain_age_days: number | null;
  domain_status: string[] | null;
  abuse_contact: string | null;
  registrar_contact: string | null;
  dns_records: Record<string, string[]> | null;
  resolved_ips: string[] | null;
  hosting_ip: string | null;
  hosting_provider: string | null;
  asn: string | null;
  cdn_proxy_indicators: string[] | null;
  ssl_issuer: string | null;
  ssl_valid_from: string | null;
  ssl_valid_to: string | null;
  ssl_error: string | null;
  https_available: boolean | null;
  ssl_fingerprint_sha256: string | null;
  source: string | null;
  retrieval_status: string | null;
  fetched_at: string | null;
}

export interface BackendBlacklistLookup {
  id: string;
  indicator_value: string;
  source_scope: 'local_officer' | 'authorised_external';
  source_name: string;
  reported_category: string | null;
  source_confidence: string | null;
  source_reference: string | null;
  outcome: string;
  raw_status: string | null;
  lookup_timestamp: string;
}

export interface BackendCorrelation {
  link_kind: 'complaint' | 'intelligence_record' | 'shared_infrastructure';
  target_complaint_id: string | null;
  target_ack_no: string;
  target_district: string | null;
  source_indicator: string;
  shared_indicator: string;
  indicator_type: string;
  match_quality: 'exact' | 'approximate';
  match_reason: string;
  match_label: string;
  similarity_note: string | null;
  source_field: string;
  target_field: string;
  intel_status: string | null;
  intel_source: string | null;
  intel_reference: string | null;
  lead_note: string;
}

export interface BackendPaymentAssessment {
  id: string;
  complaint_id: string;
  config_version: string;
  detected_modes: string[];
  extracted_identifiers: {
    indicator_type: string;
    sub_type: string;
    raw_value: string;
    normalized_value: string;
    source_field: string;
    record_kind: string;
  }[];
  verified_transactions: Record<string, unknown>[];
  red_flags: {
    rule_code: string;
    title: string;
    weight: number;
    explanation: string;
    supporting_evidence: string[];
  }[];
  payment_risk_score: number | null;
  risk_level: string;
  data_availability_note: string | null;
  assessed_at: string;
}

export interface BackendRiskAssessment {
  id: string;
  complaint_id: string;
  config_version: string | null;
  fraud_type: string | null;
  alternative_categories: string[] | null;
  classification_explanation: string | null;
  overall_score: number | null;
  risk_level: string | null;
  factor_contributions: {
    factor: string;
    weight: number;
    points: number;
    rationale: string;
  }[] | null;
  positive_indicators: string[] | null;
  negative_indicators: string[] | null;
  missing_information: string[] | null;
  supporting_evidence: string[] | null;
  rule_certainty: string | null;
  external_source_confidence: string | null;
  llm_reported_confidence: number | null;
  evidence_completeness: number | null;
  llm_available: boolean;
  llm_model: string | null;
  llm_format: string | null;
  llm_summary: string | null;
  officer_flag_decisions?: Record<string, boolean> | null;
  assessed_at: string | null;
}

export interface BackendAuditLog {
  id: string;
  actor_name: string;
  action: string;
  entity_type: string;
  entity_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface BackendBlacklistSource {
  id: string;
  name: string;
  source_type: string;
  api_url: string | null;
  is_enabled: boolean;
  requires_key: boolean;
  created_at: string;
}

export interface BackendDashboardSummary {
  total_complaints: number;
  investigations_in_progress: number;
  awaiting_officer_review: number;
  verified_count: number;
  total_upload_batches: number;
  total_indicators_extracted: number;
  new_complaints_today: number;
  websites_and_ids_found: number;
  seen_before_count: number;
  cases_to_check: number;
  sent_back_by_admin: number;
  waiting_for_admin: number;
  website_changes: number;
  open_cases_by_risk: Record<string, number>;
  today_by_type: { category: string; count: number }[];
  items_found_breakdown: Record<string, number>;
  repeated_across_complaints: { item: string; value: string; seen_in: number }[];
  latest_alerts: BackendMonitoringAlert[];
}

export interface BackendRiskRuleConfig {
  id: string;
  version: string;
  is_active: boolean;
  payment_weights: Record<string, number>;
  overall_weights: Record<string, number>;
  thresholds: Record<string, number>;
  fraud_categories: { code: string; label: string }[];
  warning_sign_points?: Record<string, number> | null;
  payment_indicators?: string[] | null;
  created_at: string;
}

export interface BackendUserListItem {
  id: string;
  email: string;
  full_name: string;
  designation: string | null;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface BackendComplaintDetail extends BackendComplaintSummary {
  crime_additional_info: string | null;
  suspect_details: string | null;
  evidence_references: string | null;
  ai_extraction_status: string;
  raw_row_json: Record<string, string | null>;
  upload_batch_id: string;
  indicators: BackendIndicator[];
  correlations: BackendCorrelation[];
  verifications: BackendVerification[];
  website_inspections: BackendWebsiteInspection[];
  domain_intel: BackendDomainIntel[];
  blacklist_lookups: BackendBlacklistLookup[];
  latest_payment_assessment: BackendPaymentAssessment | null;
  latest_risk_assessment: BackendRiskAssessment | null;
  risk_assessment_history: BackendRiskAssessment[];
  notices: BackendSection79Notice[];
  monitoring_records: BackendMonitoringRecord[];
  case_history?: BackendAuditLog[];
}

export interface LocalIntelRecord {
  id: string;
  indicator_type: string;
  normalized_value: string;
  status: string;
  source: string;
  reference: string | null;
  reason: string | null;
  observed_at: string;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (res.status === 401) {
    setStoredToken(null);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  async login(email: string, password: string): Promise<LoginResponse> {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const data = await handleJson<LoginResponse>(res);
    setStoredToken(data.access_token);
    return data;
  },

  async getMe(): Promise<UserProfile> {
    const res = await fetch(`${API_BASE}/auth/me`, {
      headers: authHeaders(),
    });
    return handleJson<UserProfile>(res);
  },

  async getDashboard(): Promise<BackendDashboardSummary> {
    const res = await fetch(`${API_BASE}/dashboard`, { headers: authHeaders() });
    return handleJson<BackendDashboardSummary>(res);
  },

  async getRiskConfig(): Promise<BackendRiskRuleConfig> {
    const res = await fetch(`${API_BASE}/risk-config`, { headers: authHeaders() });
    return handleJson<BackendRiskRuleConfig>(res);
  },

  async updateRiskConfig(payload: {
    version: string;
    payment_weights: Record<string, number>;
    overall_weights: Record<string, number>;
    thresholds: Record<string, number>;
    fraud_categories?: { code: string; label: string }[];
    warning_sign_points?: Record<string, number>;
    payment_indicators?: string[];
  }): Promise<BackendRiskRuleConfig> {
    const res = await fetch(`${API_BASE}/risk-config`, {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendRiskRuleConfig>(res);
  },

  async listMonitoring(): Promise<BackendMonitoringRecord[]> {
    const res = await fetch(`${API_BASE}/monitoring`, { headers: authHeaders() });
    return handleJson<BackendMonitoringRecord[]>(res);
  },

  async listUploads(): Promise<BackendUploadBatch[]> {
    const res = await fetch(`${API_BASE}/uploads`, { headers: authHeaders() });
    return handleJson<BackendUploadBatch[]>(res);
  },

  async uploadFile(
    file: File,
    columnMapping?: Record<string, string>
  ): Promise<BackendUploadBatch> {
    const form = new FormData();
    form.append('file', file);
    if (columnMapping) {
      form.append('column_mapping', JSON.stringify(columnMapping));
    }
    const res = await fetch(`${API_BASE}/uploads`, {
      method: 'POST',
      headers: authHeaders(),
      body: form,
    });
    return handleJson<BackendUploadBatch>(res);
  },

  async listComplaints(): Promise<BackendComplaintSummary[]> {
    const res = await fetch(`${API_BASE}/complaints`, { headers: authHeaders() });
    return handleJson<BackendComplaintSummary[]>(res);
  },

  async getComplaintDetail(id: string): Promise<BackendComplaintDetail> {
    const res = await fetch(`${API_BASE}/complaints/${id}`, { headers: authHeaders() });
    return handleJson<BackendComplaintDetail>(res);
  },

  async verifyComplaint(
    id: string,
    payload: {
      officer_name: string;
      action_type?: string;
      decision: string;
      final_category: string;
      decision_reason?: string;
      recommended_action?: string;
      confirmed_red_flags?: string[];
      rejected_red_flags?: string[];
      remarks: string;
      submit_to_admin?: boolean;
    }
  ): Promise<BackendVerification> {
    const res = await fetch(`${API_BASE}/complaints/${id}/verify`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendVerification>(res);
  },

  async listIntelligence(): Promise<LocalIntelRecord[]> {
    const res = await fetch(`${API_BASE}/intelligence`, { headers: authHeaders() });
    return handleJson<LocalIntelRecord[]>(res);
  },

  async upsertIntelligence(payload: {
    indicator_type: string;
    normalized_value: string;
    status: string;
    source: string;
    reference?: string;
    reason?: string;
  }): Promise<LocalIntelRecord> {
    const res = await fetch(`${API_BASE}/intelligence`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<LocalIntelRecord>(res);
  },

  async inspectWebsite(
    complaintId: string,
    url: string
  ): Promise<BackendWebsiteInspection> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/inspect-website`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ url }),
    });
    return handleJson<BackendWebsiteInspection>(res);
  },

  async enrichDomain(
    complaintId: string,
    domainName: string,
    forceRefresh = false
  ): Promise<{ domain_name: string; retrieval_status: string }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/enrich-domain`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ domain_name: domainName, force_refresh: forceRefresh }),
    });
    return handleJson<{ domain_name: string; retrieval_status: string }>(res);
  },

  async fetchEvidenceBlobUrl(evidenceId: string): Promise<string> {
    const res = await fetch(`${API_BASE}/evidence/${evidenceId}/download`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error('Unable to load evidence file.');
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  async orchestrateInvestigation(
    complaintId: string
  ): Promise<{ payment_assessment: BackendPaymentAssessment; risk_assessment: BackendRiskAssessment }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/orchestrate`, {
      method: 'POST',
      headers: authHeaders(),
    });
    return handleJson<{
      payment_assessment: BackendPaymentAssessment;
      risk_assessment: BackendRiskAssessment;
    }>(res);
  },

  async createNoticeDraft(
    complaintId: string,
    payload: {
      recipient_type: string;
      recipient_name: string;
      target_indicators: string[];
      compliance_deadline?: string;
      custom_text?: string;
    }
  ): Promise<BackendSection79Notice> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/notices/draft`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendSection79Notice>(res);
  },

  async approveNotice(noticeId: string): Promise<BackendSection79Notice> {
    const res = await fetch(`${API_BASE}/notices/${noticeId}/approve`, {
      method: 'POST',
      headers: authHeaders(),
    });
    return handleJson<BackendSection79Notice>(res);
  },

  async updateNoticeDraft(
    noticeId: string,
    payload: { draft_text: string; status?: 'draft' | 'under_review' }
  ): Promise<BackendSection79Notice> {
    const res = await fetch(`${API_BASE}/notices/${noticeId}`, {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendSection79Notice>(res);
  },

  async downloadNotice(noticeId: string, fmt: 'pdf' | 'docx'): Promise<void> {
    const res = await fetch(`${API_BASE}/notices/${noticeId}/download?fmt=${fmt}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error('Failed to download notice.');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `section79_notice_${noticeId.slice(0, 8)}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  },

  async listReports(): Promise<BackendGeneratedReport[]> {
    const res = await fetch(`${API_BASE}/reports`, { headers: authHeaders() });
    return handleJson<BackendGeneratedReport[]>(res);
  },

  async createReport(payload: {
    complaint_ids: string[];
    report_format: 'pdf' | 'docx' | 'csv' | 'xlsx';
    report_type?: string;
    title?: string;
  }): Promise<BackendGeneratedReport> {
    const res = await fetch(`${API_BASE}/reports`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendGeneratedReport>(res);
  },

  async downloadReport(reportId: string, fmt: string): Promise<void> {
    const res = await fetch(`${API_BASE}/reports/${reportId}/download`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error('Failed to download report.');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `investigation_report_${reportId.slice(0, 8)}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  },

  async createMonitoring(payload: {
    complaint_id: string;
    domain_name?: string;
    target_url?: string;
    frequency_hours: number;
  }): Promise<BackendMonitoringRecord> {
    const res = await fetch(`${API_BASE}/monitoring`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendMonitoringRecord>(res);
  },

  async updateMonitoring(
    recordId: string,
    payload: { is_active?: boolean; frequency_hours?: number }
  ): Promise<BackendMonitoringRecord> {
    const res = await fetch(`${API_BASE}/monitoring/${recordId}`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson<BackendMonitoringRecord>(res);
  },

  async runMonitoringCheck(recordId: string): Promise<{ status: string; alerts_created: number }> {
    const res = await fetch(`${API_BASE}/monitoring/${recordId}/check`, {
      method: 'POST',
      headers: authHeaders(),
    });
    return handleJson<{ status: string; alerts_created: number }>(res);
  },

  async listMonitoringAlerts(): Promise<BackendMonitoringAlert[]> {
    const res = await fetch(`${API_BASE}/monitoring/alerts`, { headers: authHeaders() });
    return handleJson<BackendMonitoringAlert[]>(res);
  },

  async acknowledgeAlert(alertId: string): Promise<BackendMonitoringAlert> {
    const res = await fetch(`${API_BASE}/monitoring/alerts/${alertId}/acknowledge`, {
      method: 'POST',
      headers: authHeaders(),
    });
    return handleJson<BackendMonitoringAlert>(res);
  },

  async resolveAlert(alertId: string, resolutionNote: string): Promise<BackendMonitoringAlert> {
    const res = await fetch(`${API_BASE}/monitoring/alerts/${alertId}/resolve`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ resolution_note: resolutionNote }),
    });
    return handleJson<BackendMonitoringAlert>(res);
  },

  async addTransaction(
    complaintId: string,
    payload: {
      payment_method: string;
      payment_gateway?: string;
      identifier_value?: string;
      amount_inr?: number;
      transaction_ref?: string;
      transaction_date?: string;
      is_anonymous_transfer?: boolean;
      is_suspicious_payment?: boolean;
    }
  ): Promise<void> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/transactions`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    await handleJson(res);
  },

  async openLinkedCaseReportPdf(
    complaintId: string,
    opts?: { indicator?: string; matchType?: string; evidenceNote?: string }
  ): Promise<void> {
    const params = new URLSearchParams();
    if (opts?.indicator) params.set('indicator', opts.indicator);
    if (opts?.matchType) params.set('match_type', opts.matchType);
    if (opts?.evidenceNote) params.set('evidence_note', opts.evidenceNote);
    const qs = params.toString();
    const res = await fetch(
      `${API_BASE}/complaints/${complaintId}/linked-case-report${qs ? `?${qs}` : ''}`,
      { headers: authHeaders() }
    );
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(body.detail || `Unable to open linked case report (${res.status}).`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener,noreferrer');
  },

  async updateComplaintIndicator(
    complaintId: string,
    linkId: string,
    payload: { officer_status?: string; corrected_value?: string }
  ): Promise<{ id: string; officer_status: string }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/indicators/${linkId}`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson(res);
  },

  async addComplaintIndicator(
    complaintId: string,
    payload: { indicator_type: string; value: string; source_field?: string }
  ): Promise<{ link_id: string; indicator_id: string }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/indicators`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson(res);
  },

  async updateRiskFlagDecisions(
    complaintId: string,
    decisions: Record<string, boolean>
  ): Promise<{ risk_assessment_id: string; officer_flag_decisions: Record<string, boolean> }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/risk-flags`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ decisions }),
    });
    return handleJson(res);
  },

  async submitAdminDecision(
    complaintId: string,
    payload: {
      decision: 'approve_release' | 'send_back';
      comment?: string;
      statutory_grounds?: string;
      recipient_name?: string;
    }
  ): Promise<{
    complaint_id: string;
    admin_review_status: string;
    generated_notice_id?: string | null;
  }> {
    const res = await fetch(`${API_BASE}/complaints/${complaintId}/admin-decision`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson(res);
  },

  async listBlacklistSources(): Promise<BackendBlacklistSource[]> {
    const res = await fetch(`${API_BASE}/blacklist-sources`, { headers: authHeaders() });
    return handleJson(res);
  },

  async createBlacklistSource(payload: {
    name: string;
    source_type: string;
    api_url?: string;
    is_enabled?: boolean;
    requires_key?: boolean;
  }): Promise<BackendBlacklistSource> {
    const res = await fetch(`${API_BASE}/blacklist-sources`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson(res);
  },

  async toggleBlacklistSource(sourceId: string, isEnabled: boolean): Promise<BackendBlacklistSource> {
    const res = await fetch(`${API_BASE}/blacklist-sources/${sourceId}?is_enabled=${isEnabled}`, {
      method: 'PATCH',
      headers: authHeaders(),
    });
    return handleJson(res);
  },

  async listUsers(): Promise<BackendUserListItem[]> {
    const res = await fetch(`${API_BASE}/users`, { headers: authHeaders() });
    return handleJson(res);
  },

  async createUser(payload: {
    email: string;
    password: string;
    full_name: string;
    designation?: string;
    role: string;
  }): Promise<BackendUserListItem> {
    const res = await fetch(`${API_BASE}/users`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    return handleJson(res);
  },

  async listAuditLogs(limit = 100): Promise<BackendAuditLog[]> {
    const res = await fetch(`${API_BASE}/audit-logs?limit=${limit}`, { headers: authHeaders() });
    return handleJson(res);
  },

  async exportWatchList(fmt: 'csv' | 'xlsx'): Promise<void> {
    const res = await fetch(`${API_BASE}/monitoring/export?fmt=${fmt}`, { headers: authHeaders() });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `watch_list.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
