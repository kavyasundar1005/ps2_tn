export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

export type InvestigationStatus =
  | 'new'
  | 'processing'
  | 'ready_for_review'
  | 'verified'
  | 'closed';

export type LocalIntelStatus =
  | 'new'
  | 'previously_reported'
  | 'blacklisted'
  | 'under_monitoring'
  | 'previously_actioned'
  | 'whitelisted_benign';

export type BlacklistOutcome =
  | 'confirmed_blacklisted'
  | 'reported'
  | 'suspected'
  | 'not_found'
  | 'unknown';

export type InspectionOutcome =
  | 'success'
  | 'unreachable'
  | 'dns_nxdomain'
  | 'timeout'
  | 'blocked_ssrf'
  | 'http_4xx'
  | 'http_5xx'
  | 'tls_error'
  | 'bot_challenge_detected'
  | 'redirect_limit_exceeded'
  | 'download_blocked'
  | 'partial_capture';

export type FraudCategoryCode =
  | 'fake_government'
  | 'banking'
  | 'investment'
  | 'loan'
  | 'job'
  | 'e_commerce'
  | 'customer_care'
  | 'impersonation'
  | 'phishing'
  | 'malware'
  | 'gambling'
  | 'crypto_scam'
  | 'fraudulent_payment'
  | 'suspicious_undetermined'
  | 'benign';

export interface FraudCategoryOption {
  code: FraudCategoryCode;
  label: string;
  description: string;
}

export type PaymentMethod =
  | 'upi'
  | 'imps'
  | 'neft'
  | 'rtgs'
  | 'bank_transfer'
  | 'credit_debit_card'
  | 'net_banking'
  | 'payment_gateway'
  | 'wallet'
  | 'cryptocurrency'
  | 'gift_card'
  | 'payment_link'
  | 'qr_code';

export interface ExtractedIndicator {
  id: string;
  type:
    | 'url'
    | 'domain'
    | 'ip'
    | 'payment'
    | 'social_media'
    | 'phone'
    | 'email';
  subType: string;
  rawValue: string;
  normalizedValue: string;
  source: 'narrative' | 'spreadsheet_column';
  confidence: number;
  localIntelStatus: LocalIntelStatus;
}

export interface SocialMediaIndicator {
  id: string;
  platform: 'whatsapp' | 'telegram' | 'instagram' | 'facebook' | 'x_twitter' | 'youtube' | 'other';
  handleOrId: string;
  profileUrl: string;
  channelType: 'profile' | 'group' | 'channel' | 'bot';
  localIntelStatus: LocalIntelStatus;
  notes: string;
}

export interface WebsiteInspection {
  id: string;
  url: string;
  finalUrl: string;
  httpStatus: number | null;
  pageTitle: string;
  outcome: InspectionOutcome;
  failureReason?: string;
  redirectChain: string[];
  screenshotTimestamp: string;
  evidenceRefId: string;
  evidenceSha256: string;
  visiblePageText: string;
  detectedForms: { action: string; method: string; fieldCount: number }[];
  hasLoginFields: boolean;
  loginFieldsSummary: string[];
  detectedPaymentDetails: string[];
  detectedContactInfo: string[];
  suspiciousClaims: string[];
  mockScreenshotTheme: 'phishing_gov' | 'fake_trading' | 'blocked' | 'timeout';
}

export interface DomainIntelRecord {
  id: string;
  domainName: string;
  localIntelStatus: LocalIntelStatus;
  registrar: string;
  creationDate: string;
  expiryDate: string;
  domainAgeDays: number;
  nameservers: string[];
  resolvedIps: string[];
  asn: string;
  hostingProvider: string;
  sslIssuer: string;
  sslFingerprintSha256: string;
  sslValidTo: string;
  intelSourceStatus: 'local_only' | 'external_enriched' | 'external_unavailable';
  blacklistFindings: {
    sourceScope: 'local_watchlist' | 'authorised_external_feed';
    sourceName: string;
    outcome: BlacklistOutcome;
    confidenceReliability: string;
    threatCategory: string;
    checkedAt: string;
  }[];
}

export interface PaymentIntelRecord {
  id: string;
  method: PaymentMethod;
  identifier: string;
  pspOrBankOrNetwork: string;
  ifscBranchInfo?: string;
  isValidFormat: boolean;
  checksumValid: boolean;
  beneficiaryVisibility: 'visible' | 'masked' | 'anonymous' | 'unavailable_requires_auth';
  isAnonymousTransfer: boolean;
  gatewayDomainMismatch: boolean;
  expectedMerchantDomain?: string;
  observedGatewayDomain?: string;
  suspiciousPaymentIndicators: string[];
  localIntelStatus: LocalIntelStatus;
  source: string;
  confidenceReliability: string;
  checkedAt: string;
}

export interface CorrelatedComplaint {
  id: string;
  targetComplaintId: string;
  targetAckNo: string;
  correlationLayer: 'indicator_match' | 'infrastructure_match';
  matchType: string;
  matchedValue: string;
  strength: number;
  targetDistrict: string;
  targetRiskLevel: RiskLevel;
  evidenceDetails: string;
}

export interface RedFlag {
  id: string;
  category: 'website' | 'domain' | 'payment' | 'social_media' | 'infrastructure' | 'correlation';
  ruleCode: string;
  severity: RiskLevel;
  title: string;
  description: string;
  officerStatus: 'pending' | 'accepted' | 'rejected';
  officerNote?: string;
}

export interface RiskFactorContribution {
  factor: string;
  weight: number;
  rawSignal: string;
  pointsAwarded: number;
  rationale: string;
}

export interface OfficerVerification {
  decision: 'confirmed_fraud' | 'suspicious_monitor' | 'false_positive' | 'needs_more_info';
  finalCategory: FraudCategoryCode;
  remarks: string;
  officerName: string;
  decidedAt: string;
}

export interface Section79NoticeDraft {
  id: string;
  recipientType: 'intermediary_isp' | 'domain_registrar' | 'hosting_provider' | 'social_platform' | 'payment_aggregator';
  recipientName: string;
  targetIndicators: string[];
  legalBasis: string;
  status: 'draft' | 'officer_approved' | 'exported';
  draftText: string;
  approvedBy?: string;
  approvedAt?: string;
}

export interface ComplaintRecord {
  id: string;
  ncrpAckNo: string;
  incidentDate: string;
  uploadedAt: string;
  stateDistrict: string;
  reportedCategory: string;
  amountLostInr: number;
  narrativeText: string;
  investigationStatus: InvestigationStatus;
  aiSuggestedCategory: FraudCategoryCode;
  aiAdvisorySummary: string;
  aiConfidenceNote: string;
  deterministicScore: number;
  riskLevel: RiskLevel;
  scoreContributions: RiskFactorContribution[];
  indicators: ExtractedIndicator[];
  socialMediaIndicators: SocialMediaIndicator[];
  websiteInspections: WebsiteInspection[];
  domainIntel: DomainIntelRecord[];
  paymentIntel: PaymentIntelRecord[];
  correlations: CorrelatedComplaint[];
  redFlags: RedFlag[];
  verification?: OfficerVerification;
  noticeDraft?: Section79NoticeDraft;
}

export interface UploadBatch {
  id: string;
  filename: string;
  fileType: 'csv' | 'xlsx';
  uploadedBy: string;
  uploadedAt: string;
  rowCount: number;
  validCount: number;
  status: 'parsed' | 'processing' | 'failed';
}

export interface GeneratedReport {
  id: string;
  title: string;
  reportType: 'single_complaint' | 'cluster_summary' | 'monitoring_digest';
  format: 'PDF' | 'JSON' | 'CSV';
  complaintAckNo?: string;
  createdAt: string;
  createdBy: string;
  sha256: string;
}
