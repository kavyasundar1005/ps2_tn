import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  FileText,
  Play,
  Plus,
  Globe,
  Server,
  CreditCard,
  ShieldAlert,
  Download,
  RefreshCw,
  AlertTriangle,
  Eye,
  Send,
  Save,
} from 'lucide-react';
import {
  apiClient,
  type BackendComplaintDetail,
  type BackendRiskRuleConfig,
} from '../api/client';
import { useAppState } from '../context/AppStateContext';
import { NoticePreviewCard } from '../components/NoticePreviewCard';

type StepKey = 'complaint' | 'website' | 'who' | 'money' | 'risk' | 'decide';

const STEPS: { key: StepKey; num: number; label: string; description: string }[] = [
  {
    key: 'complaint',
    num: 1,
    label: 'Complaint Intake',
    description: 'Review NCRP complaint narrative, metadata, and extracted digital indicators',
  },
  {
    key: 'website',
    num: 2,
    label: 'Digital Footprint',
    description: 'Capture live website evidence, redirects, SSL/TLS, and domain infrastructure',
  },
  {
    key: 'who',
    num: 3,
    label: 'Entity Correlation',
    description: 'Trace WHOIS ownership, DNS records, hosting, and cross-case entity links',
  },
  {
    key: 'money',
    num: 4,
    label: 'Financial Tracing',
    description: 'Analyze payment channels, UPI/bank accounts, and merchant gateways',
  },
  {
    key: 'risk',
    num: 5,
    label: 'Evidence Assessment',
    description: 'Evaluate risk indicators, AI-assisted findings, and evidence confidence',
  },
  {
    key: 'decide',
    num: 6,
    label: 'Findings & Report',
    description: 'Compile verified evidence, draft notice, and submit for approval',
  },
];

const PAYMENT_MODE_PILLS = [
  'UPI',
  'QR code',
  'Bank transfer',
  'IMPS',
  'NEFT',
  'RTGS',
  'Debit/credit card',
  'Net banking',
  'Payment gateway',
  'Digital wallet',
  'Payment link',
  'Cryptocurrency',
  'Gift card',
  'International payment',
];

const UNAVAILABLE_REASONS = [
  { code: 'website_unavailable', label: 'Page unavailable' },
  { code: 'login_required', label: 'Login required' },
  { code: 'private_profile', label: 'Private profile' },
  { code: 'suspended_website', label: 'Account suspended' },
  { code: 'access_denied', label: 'Access denied' },
  { code: 'captcha_blocked', label: 'CAPTCHA/bot check' },
  { code: 'geo_blocked', label: 'Blocked in this region' },
  { code: 'timeout', label: 'Timed out' },
  { code: 'expired_domain', label: 'Domain expired' },
  { code: 'dns_failure', label: 'DNS failure' },
];

function scoreRingColor(score?: number | null): string {
  if (score == null) return '#64748b';
  if (score >= 85) return '#dc2626';
  if (score >= 60) return '#ea580c';
  if (score >= 30) return '#d97706';
  return '#059669';
}

export const ComplaintInvestigationPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { currentUser, submitVerification, saveLocalIntelligence } = useAppState();

  const [detail, setDetail] = useState<BackendComplaintDetail | null>(null);
  const [riskConfig, setRiskConfig] = useState<BackendRiskRuleConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState<StepKey>('complaint');
  const [busyAction, setBusyAction] = useState<string | null>(null);

  // Step 1: Indicator add/edit
  const [showRawJson, setShowRawJson] = useState(false);
  const [showAddInd, setShowAddInd] = useState(false);
  const [newIndType, setNewIndType] = useState('domain');
  const [newIndVal, setNewIndVal] = useState('');
  const [editingLinkId, setEditingLinkId] = useState<string | null>(null);
  const [editingVal, setEditingVal] = useState('');

  // Step 2: Website proof
  const [inspectUrl, setInspectUrl] = useState('');
  const [screenshotUrl, setScreenshotUrl] = useState<string | null>(null);

  // Step 3: Domain + Local Intel
  const [domainInput, setDomainInput] = useState('');
  const [intelVal, setIntelVal] = useState('');
  const [intelType, setIntelType] = useState('domain');
  const [intelStatus, setIntelStatus] = useState('previously_reported');
  const [intelSource, setIntelSource] = useState('TN Cyber Crime Local Intel');
  const [intelReason, setIntelReason] = useState('');

  // Step 4: Manual transaction
  const [showAddTx, setShowAddTx] = useState(false);
  const [txMethod, setTxMethod] = useState('UPI');
  const [txGateway, setTxGateway] = useState('');
  const [txIdentifier, setTxIdentifier] = useState('');
  const [txAmount, setTxAmount] = useState('');
  const [txRef, setTxRef] = useState('');
  const [txAnon, setTxAnon] = useState(false);
  const [txSuspicious, setTxSuspicious] = useState(false);

  // Step 5: Risk flag agree checkboxes
  const [flagDecisions, setFlagDecisions] = useState<Record<string, boolean>>({});

  // Step 6: Decide + Notice + Watch
  const [actionType, setActionType] = useState('accept_ai');
  const [decision, setDecision] = useState('confirmed_fraud');
  const [finalCategory, setFinalCategory] = useState('suspicious_undetermined');
  const [decisionReason] = useState('');
  const [recommendedAction, setRecommendedAction] = useState('');
  const [remarks, setRemarks] = useState('');
  const [noticeRecipientType, setNoticeRecipientType] = useState('domain_registrar');
  const [noticeRecipientName, setNoticeRecipientName] = useState('');
  const [noticeDeadline, setNoticeDeadline] = useState('48 hours');
  const [noticeCustomText, setNoticeCustomText] = useState('');
  const [previewNoticeId, setPreviewNoticeId] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const [d, cfg] = await Promise.all([
        apiClient.getComplaintDetail(id),
        apiClient.getRiskConfig().catch(() => null),
      ]);
      setDetail(d);
      if (cfg) setRiskConfig(cfg);

      const firstUrl = d.indicators.find((i) => i.indicator_type === 'url')?.raw_value || '';
      const firstDom = d.indicators.find((i) => i.indicator_type === 'domain')?.normalized_value || '';
      setInspectUrl((prev) => prev || firstUrl || (firstDom ? `https://${firstDom}` : ''));
      setDomainInput((prev) => prev || firstDom);
      setIntelVal((prev) => prev || firstDom);

      if (d.latest_risk_assessment) {
        setFinalCategory(d.latest_risk_assessment.fraud_type || 'suspicious_undetermined');
        setFlagDecisions(d.latest_risk_assessment.officer_flag_decisions || {});
      }
      if (d.latest_verification) {
        setDecision(d.latest_verification.decision);
        setFinalCategory(d.latest_verification.final_category);
        setRemarks(d.latest_verification.remarks);
        setRecommendedAction(d.latest_verification.recommended_action || '');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load case.');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadDetail();
    }, 0);
    return () => clearTimeout(t);
  }, [loadDetail]);

  useEffect(() => {
    const latestInsp = detail?.website_inspections?.[0];
    if (!latestInsp?.screenshot_evidence_id) {
      return;
    }
    let revoked = false;
    let objUrl: string | null = null;
    apiClient
      .fetchEvidenceBlobUrl(latestInsp.screenshot_evidence_id)
      .then((u) => {
        if (revoked) {
          URL.revokeObjectURL(u);
        } else {
          objUrl = u;
          setScreenshotUrl(u);
        }
      })
      .catch(() => setScreenshotUrl(null));
    return () => {
      revoked = true;
      if (objUrl) URL.revokeObjectURL(objUrl);
    };
  }, [detail?.website_inspections]);

  if (loading && !detail) {
    return (
      <div className="p-8 text-sm text-[#5c6370]">Loading case investigation...</div>
    );
  }

  if (error || !detail) {
    return (
      <div className="p-8 max-w-2xl mx-auto">
        <div className="bg-red-50 border border-red-200 rounded p-4 text-sm text-red-800">
          {error || 'Case not found.'}
        </div>
        <button
          type="button"
          onClick={() => navigate('/')}
          className="mt-4 text-xs font-medium text-[#111827] hover:underline"
        >
          ← Back to My work
        </button>
      </div>
    );
  }

  const latestInsp = detail.website_inspections[0] || null;
  const latestDom = detail.domain_intel[0] || null;
  const latestPay = detail.latest_payment_assessment;
  const latestRisk = detail.latest_risk_assessment;
  const latestNotice = detail.notices[0] || null;
  const hasMonitoring = detail.monitoring_records.some((m) => m.is_active);
  const riskScore = latestRisk?.overall_score ?? null;

  const runAction = async (key: string, fn: () => Promise<void>, successMsg?: string) => {
    setBusyAction(key);
    setError(null);
    setBanner(null);
    try {
      await fn();
      await loadDetail();
      if (successMsg) setBanner(successMsg);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed.');
    } finally {
      setBusyAction(null);
    }
  };

  // Workflow stage tracker for Step 6
  const wfStage = (() => {
    if (hasMonitoring) return 5;
    if (latestNotice?.status === 'officer_approved') return 4;
    if (detail.admin_review_status === 'approved' || detail.admin_review_status === 'sent_back') return 3;
    if (detail.admin_review_status === 'waiting_for_admin') return 2;
    return 1;
  })();

  const backTarget = currentUser?.role === 'admin' ? '/admin/approvals' : '/';
  const backLabel = currentUser?.role === 'admin' ? 'Approvals' : 'My work';

  return (
    <div className="min-h-screen bg-[#f5efe6] pb-12">
      {/* Dark Navy Case Header */}
      <div className="bg-[#0d1424] text-white border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-4">
              <button
                type="button"
                onClick={() => navigate(backTarget)}
                className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>{backLabel}</span>
              </button>
              <button
                type="button"
                onClick={() => navigate(`/complaints/${detail.id}/record`)}
                className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-white border border-slate-700 px-2.5 py-1 rounded"
              >
                <FileText className="w-3.5 h-3.5 text-[#ea580c]" />
                <span>Full case record</span>
              </button>
            </div>

            <button
              type="button"
              disabled={busyAction === 'orchestrate'}
              onClick={() =>
                runAction(
                  'orchestrate',
                  async () => {
                    await apiClient.orchestrateInvestigation(detail.id);
                  },
                  'Investigation analysis updated.'
                )
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#ea580c] hover:bg-orange-600 text-white rounded transition-colors disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              <span>
                {busyAction === 'orchestrate' ? 'Running analysis...' : 'Run investigation analysis'}
              </span>
            </button>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <div className="text-xl font-semibold font-mono text-white">
                {detail.primary_indicator || detail.ncrp_ack_no}
              </div>
              <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-300">
                <span>
                  Complaint ID: <strong className="text-white font-mono">{detail.ncrp_ack_no}</strong>
                </span>
                <span>
                  Money lost:{' '}
                  <strong className="text-white">
                    {detail.amount_lost_inr != null
                      ? `₹${detail.amount_lost_inr.toLocaleString('en-IN')}`
                      : '—'}
                  </strong>
                </span>
                <span>
                  Website type:{' '}
                  <strong className="text-white">
                    {latestRisk?.fraud_type || detail.reported_category || 'Pending'}
                  </strong>
                </span>
                <span>
                  Domain age:{' '}
                  <strong className="text-white">
                    {latestDom?.domain_age_days != null ? `${latestDom.domain_age_days} days` : 'Unknown'}
                  </strong>
                </span>
                <span>
                  Payment risk:{' '}
                  <strong className="text-white">
                    {latestPay?.payment_risk_score != null
                      ? `${Math.round(latestPay.payment_risk_score)}/100 (${latestPay.risk_level})`
                      : latestPay?.risk_level || 'Not checked'}
                  </strong>
                </span>
              </div>
            </div>

            {/* Circular Risk Score Ring */}
            <div className="flex items-center gap-3 bg-[#162036] border border-slate-700/80 rounded-md px-4 py-2.5 self-start lg:self-auto">
              <div
                className="w-12 h-12 rounded-full flex items-center justify-center border-4 font-semibold text-sm"
                style={{ borderColor: scoreRingColor(riskScore) }}
              >
                {riskScore != null ? Math.round(riskScore) : '—'}
              </div>
              <div>
                <div className="text-[11px] text-slate-400 uppercase tracking-wider">Overall risk</div>
                <div className="text-sm font-semibold text-white">
                  {latestRisk?.risk_level || 'Not scored'}
                </div>
              </div>
            </div>
          </div>

          {/* 6-Step Navigation Bar */}
          <div className="mt-5 flex flex-wrap gap-1.5 border-t border-slate-800 pt-3">
            {STEPS.map((s) => {
              const active = activeStep === s.key;
              return (
                <button
                  key={s.key}
                  type="button"
                  title={s.description}
                  onClick={() => setActiveStep(s.key)}
                  className={`px-3 py-2 rounded text-xs sm:text-sm font-semibold transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-[#ea580c] text-white'
                      : 'bg-[#162036] text-slate-300 hover:text-white hover:bg-slate-800'
                  }`}
                >
                  {s.num}. {s.label}
                </button>
              );
            })}
          </div>
          <p className="mt-2.5 text-xs text-slate-300">
            {STEPS.find((s) => s.key === activeStep)?.description}
          </p>
        </div>
      </div>

      {/* Main Step Content */}
      <div className="max-w-7xl mx-auto px-6 pt-6 space-y-5">
        {detail.admin_review_status === 'sent_back' && (
          <div className="bg-red-50 border border-red-200 rounded-md p-4 flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-red-700 shrink-0 mt-0.5" />
            <div className="text-xs text-red-900">
              <div className="font-semibold">Sent back by Admin ({detail.admin_reviewed_by || 'Admin'})</div>
              <p className="mt-0.5">{detail.admin_comment}</p>
            </div>
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 rounded px-4 py-2.5 text-xs text-red-800">
            {error}
          </div>
        )}
        {banner && (
          <div className="bg-emerald-50 border border-emerald-200 rounded px-4 py-2.5 text-xs text-emerald-900">
            {banner}
          </div>
        )}

        {/* STEP 1 — COMPLAINT */}
        {activeStep === 'complaint' && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              {/* Complaint Card */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
                <h2 className="text-sm font-semibold text-[#111827] mb-3">Complaint</h2>
                <dl className="grid grid-cols-2 gap-y-2.5 gap-x-4 text-xs">
                  <dt className="text-[#5c6370]">Complaint ID</dt>
                  <dd className="font-mono font-medium text-[#111827]">{detail.ncrp_ack_no}</dd>
                  <dt className="text-[#5c6370]">Date</dt>
                  <dd className="text-[#111827]">{detail.complaint_date || '—'}</dd>
                  <dt className="text-[#5c6370]">District</dt>
                  <dd className="text-[#111827]">{detail.state_district || '—'}</dd>
                  <dt className="text-[#5c6370]">Reported category</dt>
                  <dd className="text-[#111827]">{detail.reported_category || '—'}</dd>
                  <dt className="text-[#5c6370]">Amount lost</dt>
                  <dd className="font-semibold text-[#111827]">
                    {detail.amount_lost_inr != null
                      ? `₹${detail.amount_lost_inr.toLocaleString('en-IN')}`
                      : '—'}
                  </dd>
                </dl>
              </div>

              {/* Crime Additional Information Card */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-[#111827]">Crime Additional Information</h2>
                  <button
                    type="button"
                    onClick={() => setShowRawJson(!showRawJson)}
                    className="text-[11px] text-[#ea580c] hover:underline"
                  >
                    {showRawJson ? 'Hide original row' : 'View Original Complaint Data'}
                  </button>
                </div>
                <div className="text-xs text-[#111827] bg-white border border-[#e5dec9] rounded p-3 leading-relaxed">
                  {detail.narrative_text}
                </div>
                {detail.crime_additional_info && (
                  <div className="text-xs text-[#5c6370]">
                    <span className="font-medium text-[#111827]">Additional info: </span>
                    {detail.crime_additional_info}
                  </div>
                )}
                {detail.suspect_details && (
                  <div className="text-xs text-[#5c6370]">
                    <span className="font-medium text-[#111827]">Suspect details: </span>
                    {detail.suspect_details}
                  </div>
                )}
                {showRawJson && (
                  <div className="bg-white border border-[#e5dec9] rounded-md p-4 space-y-3">
                    <div className="border-b border-[#e5dec9] pb-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[#111827]">
                        Original NCRP Complaint Record
                      </h3>
                      <p className="text-[11px] text-[#5c6370]">
                        Formatted extract from the submitted complaint file
                      </p>
                    </div>
                    {detail.raw_row_json && typeof detail.raw_row_json === 'object' ? (
                      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2.5 text-xs">
                        {Object.entries(detail.raw_row_json).map(([key, val]) => (
                          <div key={key} className="border-b border-[#f5efe6] pb-1.5">
                            <dt className="text-[11px] font-medium text-[#5c6370] capitalize">
                              {key.replace(/_/g, ' ')}
                            </dt>
                            <dd className="text-[#111827] mt-0.5 break-words">
                              {val === null || val === undefined || val === ''
                                ? 'Not provided'
                                : typeof val === 'object'
                                ? Object.entries(val as Record<string, unknown>)
                                    .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${String(v ?? '')}`)
                                    .join(' | ')
                                : String(val)}
                            </dd>
                          </div>
                        ))}
                      </dl>
                    ) : (
                      <p className="text-xs text-[#5c6370]">No original complaint fields available.</p>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Items found in this complaint */}
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#111827]">
                  Items found in this complaint ({detail.indicators.length})
                </h2>
                <button
                  type="button"
                  onClick={() => setShowAddInd(!showAddInd)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add missing item</span>
                </button>
              </div>

              {showAddInd && (
                <div className="bg-white border border-[#e5dec9] rounded p-3 flex flex-wrap items-end gap-2">
                  <div>
                    <label className="block text-[11px] text-[#5c6370] mb-1">Type</label>
                    <select
                      value={newIndType}
                      onChange={(e) => setNewIndType(e.target.value)}
                      className="px-2.5 py-1.5 text-xs border border-[#e5dec9] rounded bg-white"
                    >
                      <option value="domain">Domain</option>
                      <option value="url">URL</option>
                      <option value="upi">UPI ID</option>
                      <option value="phone">Phone</option>
                      <option value="email">Email</option>
                      <option value="telegram">Telegram</option>
                      <option value="whatsapp">WhatsApp</option>
                      <option value="social_media">Social media</option>
                      <option value="payment_link">Payment link</option>
                    </select>
                  </div>
                  <div className="flex-1 min-w-[200px]">
                    <label className="block text-[11px] text-[#5c6370] mb-1">Value</label>
                    <input
                      type="text"
                      value={newIndVal}
                      onChange={(e) => setNewIndVal(e.target.value)}
                      placeholder="e.g. fraud-site.in or scam@ybl"
                      className="w-full px-2.5 py-1.5 text-xs border border-[#e5dec9] rounded"
                    />
                  </div>
                  <button
                    type="button"
                    disabled={!newIndVal.trim() || busyAction === 'add-ind'}
                    onClick={() =>
                      runAction('add-ind', async () => {
                        await apiClient.addComplaintIndicator(detail.id, {
                          indicator_type: newIndType,
                          value: newIndVal.trim(),
                        });
                        setNewIndVal('');
                        setShowAddInd(false);
                      })
                    }
                    className="px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
                  >
                    Save item
                  </button>
                </div>
              )}

              <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                      <th className="py-2 px-3 font-medium">Type</th>
                      <th className="py-2 px-3 font-medium">Extracted value</th>
                      <th className="py-2 px-3 font-medium">Found by</th>
                      <th className="py-2 px-3 font-medium">Seen before?</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#e5dec9]">
                    {detail.indicators.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="py-6 text-center text-[#5c6370]">
                          No digital indicators extracted from this complaint.
                        </td>
                      </tr>
                    ) : (
                      detail.indicators.map((ind) => (
                        <tr key={ind.link_id || `${ind.id}-${ind.source_field}`}>
                          <td className="py-2 px-3 capitalize text-[#5c6370]">{ind.sub_type}</td>
                          <td className="py-2 px-3 font-mono text-[#111827]">
                            {editingLinkId === ind.link_id ? (
                              <div className="flex items-center gap-1.5">
                                <input
                                  type="text"
                                  value={editingVal}
                                  onChange={(e) => setEditingVal(e.target.value)}
                                  className="px-2 py-1 text-xs border border-[#e5dec9] rounded"
                                />
                                <button
                                  type="button"
                                  onClick={() =>
                                    runAction('edit-ind', async () => {
                                      if (ind.link_id) {
                                        await apiClient.updateComplaintIndicator(detail.id, ind.link_id, {
                                          corrected_value: editingVal,
                                        });
                                      }
                                      setEditingLinkId(null);
                                    })
                                  }
                                  className="px-2 py-1 text-[11px] bg-[#111827] text-white rounded"
                                >
                                  Save
                                </button>
                              </div>
                            ) : (
                              ind.normalized_value
                            )}
                          </td>
                          <td className="py-2 px-3 text-[#5c6370]">{ind.source_field}</td>
                          <td className="py-2 px-3">
                            <span className="px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9] text-[11px]">
                              {ind.local_intel_status.replace(/_/g, ' ')}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Compared with our database */}
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#111827]">
                Compared with our database ({detail.correlations.length})
              </h2>
              {detail.correlations.length === 0 ? (
                <p className="text-xs text-[#5c6370]">
                  No matching records found in previous complaints or local intelligence.
                </p>
              ) : (
                <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                        <th className="py-2 px-3 font-medium">Match type</th>
                        <th className="py-2 px-3 font-medium">Extracted item</th>
                        <th className="py-2 px-3 font-medium">Matched record</th>
                        <th className="py-2 px-3 font-medium">Explanation</th>
                        <th className="py-2 px-3 font-medium text-right">Case report</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#e5dec9]">
                      {detail.correlations.map((c, idx) => (
                        <tr key={idx}>
                          <td className="py-2 px-3">
                            <span
                              className={`text-[11px] font-medium px-2 py-0.5 rounded border ${
                                c.match_quality === 'exact'
                                  ? 'bg-red-50 text-red-800 border-red-200'
                                  : 'bg-amber-50 text-amber-800 border-amber-200'
                              }`}
                            >
                              {c.match_label}
                            </span>
                          </td>
                          <td className="py-2 px-3 font-mono text-[#111827]">{c.source_indicator}</td>
                          <td className="py-2 px-3">
                            <div className="font-mono text-[#111827]">{c.target_ack_no}</div>
                            {c.target_district && (
                              <div className="text-[11px] text-[#5c6370]">{c.target_district}</div>
                            )}
                          </td>
                          <td className="py-2 px-3 text-[#5c6370]">{c.match_reason}</td>
                          <td className="py-2 px-3 text-right">
                            {c.target_complaint_id ? (
                              <button
                                type="button"
                                onClick={() =>
                                  apiClient.openLinkedCaseReportPdf(c.target_complaint_id!, {
                                    indicator: c.shared_indicator,
                                    matchType: c.match_label,
                                    evidenceNote: c.match_reason,
                                  })
                                }
                                className="text-xs font-medium text-[#ea580c] hover:underline"
                              >
                                Open PDF
                              </button>
                            ) : (
                              <span className="text-[#5c6370]">Intel record</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* STEP 2 — WEBSITE PROOF */}
        {activeStep === 'website' && (
          <div className="space-y-5">
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-[#111827]">
                    Isolated website inspection (Docker / Playwright)
                  </h2>
                  <p className="text-xs text-[#5c6370]">
                    Suspicious URLs are only inspected inside an isolated container with egress validation, never on your browser.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={inspectUrl}
                    onChange={(e) => setInspectUrl(e.target.value)}
                    placeholder="https://suspicious-site.example"
                    className="px-3 py-1.5 text-xs bg-white border border-[#e5dec9] rounded w-64 font-mono"
                  />
                  <button
                    type="button"
                    disabled={!inspectUrl.trim() || busyAction === 'inspect'}
                    onClick={() =>
                      runAction(
                        'inspect',
                        async () => {
                          await apiClient.inspectWebsite(detail.id, inspectUrl.trim());
                        },
                        'Website inspection recorded.'
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
                  >
                    <Globe className="w-3.5 h-3.5" />
                    <span>{busyAction === 'inspect' ? 'Inspecting...' : 'Capture again'}</span>
                  </button>
                </div>
              </div>

              {latestInsp ? (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                  {/* Screenshot */}
                  <div className="bg-white border border-[#e5dec9] rounded p-3 flex flex-col justify-between">
                    {screenshotUrl ? (
                      <img
                        src={screenshotUrl}
                        alt="Captured website screenshot"
                        className="w-full rounded border border-[#e5dec9] object-contain max-h-80"
                      />
                    ) : (
                      <div className="h-56 flex flex-col items-center justify-center text-xs text-[#5c6370] bg-[#f5efe6]/50 rounded">
                        <Globe className="w-6 h-6 mb-2 text-[#5c6370]" />
                        <span>No screenshot captured ({latestInsp.inspection_status.replace(/_/g, ' ')})</span>
                        {latestInsp.failure_reason && (
                          <span className="mt-1 px-4 text-center text-[11px] text-amber-800">
                            {latestInsp.failure_reason}
                          </span>
                        )}
                      </div>
                    )}
                    {latestInsp.screenshot_evidence_id && (
                      <div className="mt-3 flex justify-end">
                        <button
                          type="button"
                          onClick={async () => {
                            const url = await apiClient.fetchEvidenceBlobUrl(
                              latestInsp.screenshot_evidence_id!
                            );
                            const a = document.createElement('a');
                            a.href = url;
                            a.download = `proof_${detail.ncrp_ack_no}.png`;
                            a.click();
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-[#e5dec9] rounded hover:bg-[#f5efe6]"
                        >
                          <Download className="w-3.5 h-3.5" />
                          <span>Download proof</span>
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Proof Details */}
                  <div className="bg-white border border-[#e5dec9] rounded p-4">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
                      Proof details
                    </h3>
                    <dl className="grid grid-cols-3 gap-y-2 text-xs">
                      <dt className="text-[#5c6370]">Status</dt>
                      <dd className="col-span-2 font-medium text-[#111827]">
                        {latestInsp.inspection_status.replace(/_/g, ' ')}
                      </dd>
                      <dt className="text-[#5c6370]">Original URL</dt>
                      <dd className="col-span-2 font-mono break-all">{latestInsp.original_url}</dd>
                      <dt className="text-[#5c6370]">Final URL</dt>
                      <dd className="col-span-2 font-mono break-all">{latestInsp.final_url || '—'}</dd>
                      <dt className="text-[#5c6370]">HTTP status</dt>
                      <dd className="col-span-2">{latestInsp.http_status ?? '—'}</dd>
                      <dt className="text-[#5c6370]">Page title</dt>
                      <dd className="col-span-2">{latestInsp.page_title || '—'}</dd>
                      <dt className="text-[#5c6370]">Captured at</dt>
                      <dd className="col-span-2">
                        {new Date(latestInsp.inspected_at).toLocaleString()}
                      </dd>
                      <dt className="text-[#5c6370]">Screenshot SHA-256</dt>
                      <dd className="col-span-2 font-mono text-[11px] break-all">
                        {latestInsp.screenshot_sha256 || '—'}
                      </dd>
                    </dl>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-[#5c6370]">
                  No website inspection has been run yet for this case.
                </p>
              )}

              {/* Unavailable Reasons Checklist */}
              <div>
                <div className="text-[11px] font-medium text-[#5c6370] mb-2">
                  Possible unavailable inspection statuses
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {UNAVAILABLE_REASONS.map((r) => {
                    const matched = latestInsp?.inspection_status === r.code;
                    return (
                      <span
                        key={r.code}
                        className={`text-[11px] px-2.5 py-1 rounded border ${
                          matched
                            ? 'bg-amber-100 border-amber-300 text-amber-900 font-medium'
                            : 'bg-white border-[#e5dec9] text-[#5c6370]'
                        }`}
                      >
                        {r.label}
                      </span>
                    );
                  })}
                </div>
              </div>
            </div>

            {latestInsp && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-2.5">
                  <h3 className="text-sm font-semibold text-[#111827]">What is on the page</h3>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="bg-white border border-[#e5dec9] rounded p-2.5">
                      <div className="text-[#5c6370]">Forms / Registration</div>
                      <div className="font-semibold mt-0.5">{latestInsp.detected_forms.length} detected</div>
                    </div>
                    <div className="bg-white border border-[#e5dec9] rounded p-2.5">
                      <div className="text-[#5c6370]">Login fields</div>
                      <div className="font-semibold mt-0.5">{latestInsp.login_fields.length} detected</div>
                    </div>
                    <div className="bg-white border border-[#e5dec9] rounded p-2.5">
                      <div className="text-[#5c6370]">Payment sections</div>
                      <div className="font-semibold mt-0.5">{latestInsp.payment_sections.length} detected</div>
                    </div>
                    <div className="bg-white border border-[#e5dec9] rounded p-2.5">
                      <div className="text-[#5c6370]">Suspicious claims</div>
                      <div className="font-semibold mt-0.5">{latestInsp.suspicious_claims.length} detected</div>
                    </div>
                  </div>
                </div>

                <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
                  <h3 className="text-sm font-semibold text-[#111827] mb-2">Text on the page</h3>
                  <div className="bg-white border border-[#e5dec9] rounded p-3 text-xs text-[#111827] max-h-48 overflow-y-auto whitespace-pre-wrap">
                    {latestInsp.visible_text || 'No visible page text captured.'}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* STEP 3 — WHO RUNS IT */}
        {activeStep === 'who' && (
          <div className="space-y-5">
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[#111827]">
                  Domain, hosting, SSL, and threat intelligence
                </h2>
                <p className="text-xs text-[#5c6370]">
                  Query public RDAP/DNS/SSL records and configured blacklist sources.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={domainInput}
                  onChange={(e) => setDomainInput(e.target.value)}
                  placeholder="example.in"
                  className="px-3 py-1.5 text-xs bg-white border border-[#e5dec9] rounded font-mono w-56"
                />
                <button
                  type="button"
                  disabled={!domainInput.trim() || busyAction === 'enrich'}
                  onClick={() =>
                    runAction(
                      'enrich',
                      async () => {
                        await apiClient.enrichDomain(detail.id, domainInput.trim(), true);
                      },
                      'Domain intelligence refreshed.'
                    )
                  }
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>{busyAction === 'enrich' ? 'Checking...' : 'Check domain'}</span>
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              {/* Registration */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
                  Registration
                </h3>
                <dl className="space-y-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Domain</dt>
                    <dd className="font-mono text-[#111827]">{latestDom?.domain_name || '—'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Registrar</dt>
                    <dd className="text-[#111827] text-right">{latestDom?.registrar || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Created</dt>
                    <dd className="text-[#111827]">{latestDom?.creation_date || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Expires</dt>
                    <dd className="text-[#111827]">{latestDom?.expiry_date || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Age</dt>
                    <dd className="text-[#111827]">
                      {latestDom?.domain_age_days != null ? `${latestDom.domain_age_days} days` : 'Unknown'}
                    </dd>
                  </div>
                </dl>
              </div>

              {/* Server and hosting */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3 flex items-center gap-1.5">
                  <Server className="w-3.5 h-3.5" />
                  <span>Server and hosting</span>
                </h3>
                <dl className="space-y-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Hosting IP</dt>
                    <dd className="font-mono text-[#111827]">{latestDom?.hosting_ip || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Provider</dt>
                    <dd className="text-[#111827] text-right">{latestDom?.hosting_provider || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">ASN</dt>
                    <dd className="font-mono text-[#111827]">{latestDom?.asn || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">CDN / Proxy</dt>
                    <dd className="text-[#111827]">
                      {latestDom?.cdn_proxy_indicators?.join(', ') || 'None detected'}
                    </dd>
                  </div>
                </dl>
              </div>

              {/* Security certificate (SSL) */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
                  Security certificate (SSL)
                </h3>
                <dl className="space-y-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">HTTPS</dt>
                    <dd className="text-[#111827]">
                      {latestDom?.https_available === true
                        ? 'Available'
                        : latestDom?.https_available === false
                        ? 'Unavailable'
                        : 'Not checked'}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Issuer</dt>
                    <dd className="text-[#111827] text-right">{latestDom?.ssl_issuer || 'Unknown'}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5c6370]">Valid to</dt>
                    <dd className="text-[#111827]">{latestDom?.ssl_valid_to || 'Unknown'}</dd>
                  </div>
                  {latestDom?.ssl_error && (
                    <div className="text-[11px] text-red-700 pt-1">{latestDom.ssl_error}</div>
                  )}
                </dl>
              </div>
            </div>

            {/* Local Intel + Blacklist Check */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#111827]">
                  Past records &amp; local intelligence
                </h3>
                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <select
                    value={intelType}
                    onChange={(e) => setIntelType(e.target.value)}
                    className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                  >
                    <option value="domain">Domain</option>
                    <option value="url">URL</option>
                    <option value="upi">UPI ID</option>
                    <option value="phone">Phone</option>
                  </select>
                  <select
                    value={intelStatus}
                    onChange={(e) => setIntelStatus(e.target.value)}
                    className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                  >
                    <option value="new">New</option>
                    <option value="previously_reported">Previously Reported</option>
                    <option value="blacklisted">Blacklisted</option>
                    <option value="under_monitoring">Under Monitoring</option>
                    <option value="previously_actioned">Previously Actioned</option>
                    <option value="whitelisted_benign">Whitelisted / Benign</option>
                  </select>
                  <input
                    type="text"
                    value={intelVal}
                    onChange={(e) => setIntelVal(e.target.value)}
                    placeholder="Indicator value"
                    className="col-span-2 px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded font-mono"
                  />
                  <input
                    type="text"
                    value={intelSource}
                    onChange={(e) => setIntelSource(e.target.value)}
                    placeholder="Source"
                    className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                  />
                  <input
                    type="text"
                    value={intelReason}
                    onChange={(e) => setIntelReason(e.target.value)}
                    placeholder="Reason / reference"
                    className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                  />
                </div>
                <button
                  type="button"
                  disabled={!intelVal.trim() || busyAction === 'intel'}
                  onClick={() =>
                    runAction(
                      'intel',
                      async () => {
                        await saveLocalIntelligence({
                          indicator_type: intelType,
                          normalized_value: intelVal.trim(),
                          status: intelStatus,
                          source: intelSource.trim() || 'Officer Manual Entry',
                          reason: intelReason.trim() || undefined,
                        });
                      },
                      'Local intelligence record saved.'
                    )
                  }
                  className="px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
                >
                  Save local intelligence status
                </button>
              </div>

              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#111827]">
                  Blacklist check ({detail.blacklist_lookups.length})
                </h3>
                {detail.blacklist_lookups.length === 0 ? (
                  <p className="text-xs text-[#5c6370]">
                    No blacklist lookups recorded yet. Run &ldquo;Check domain&rdquo; above.
                  </p>
                ) : (
                  <div className="space-y-2 max-h-56 overflow-y-auto">
                    {detail.blacklist_lookups.map((b) => (
                      <div
                        key={b.id}
                        className="bg-white border border-[#e5dec9] rounded p-2.5 text-xs flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="font-medium text-[#111827]">{b.source_name}</div>
                          <div className="text-[11px] text-[#5c6370]">
                            {b.indicator_value} · {b.reported_category || b.raw_status || '—'}
                          </div>
                        </div>
                        <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9]">
                          {b.outcome.replace(/_/g, ' ')}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* STEP 4 — MONEY */}
        {activeStep === 'money' && (
          <div className="space-y-5">
            {/* 14 Payment Method Pills */}
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
              <h2 className="text-sm font-semibold text-[#111827] mb-3 flex items-center gap-2">
                <CreditCard className="w-4 h-4 text-[#ea580c]" />
                <span>Payment methods detected</span>
              </h2>
              <div className="flex flex-wrap gap-2">
                {PAYMENT_MODE_PILLS.map((mode) => {
                  const detected = latestPay?.detected_modes.some(
                    (m) => m.toLowerCase().includes(mode.toLowerCase().split('/')[0])
                  );
                  return (
                    <span
                      key={mode}
                      className={`text-xs px-2.5 py-1 rounded border ${
                        detected
                          ? 'bg-orange-100 border-orange-300 text-[#ea580c] font-medium'
                          : 'bg-white border-[#e5dec9] text-[#5c6370]'
                      }`}
                    >
                      {mode}
                    </span>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              {/* Payment Summary & Manual Entry */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-[#111827]">Payment summary</h3>
                  <button
                    type="button"
                    onClick={() => setShowAddTx(!showAddTx)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium bg-[#111827] text-white rounded"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add payment record</span>
                  </button>
                </div>

                <div className="bg-white border border-[#e5dec9] rounded p-3 text-xs space-y-1.5">
                  <div className="flex justify-between">
                    <span className="text-[#5c6370]">Payment risk score</span>
                    <span className="font-semibold text-[#111827]">
                      {latestPay?.payment_risk_score != null
                        ? `${Math.round(latestPay.payment_risk_score)} / 100 (${latestPay.risk_level})`
                        : latestPay?.risk_level || 'Not assessed'}
                    </span>
                  </div>
                  {latestPay?.data_availability_note && (
                    <p className="text-[11px] text-[#5c6370] pt-1">
                      {latestPay.data_availability_note}
                    </p>
                  )}
                </div>

                {showAddTx && (
                  <div className="bg-white border border-[#e5dec9] rounded p-3 space-y-2.5 text-xs">
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        value={txMethod}
                        onChange={(e) => setTxMethod(e.target.value)}
                        className="px-2 py-1.5 border border-[#e5dec9] rounded"
                      >
                        {PAYMENT_MODE_PILLS.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        value={txGateway}
                        onChange={(e) => setTxGateway(e.target.value)}
                        placeholder="Gateway (e.g. Razorpay)"
                        className="px-2 py-1.5 border border-[#e5dec9] rounded"
                      />
                      <input
                        type="text"
                        value={txIdentifier}
                        onChange={(e) => setTxIdentifier(e.target.value)}
                        placeholder="UPI ID / Account / Wallet"
                        className="px-2 py-1.5 border border-[#e5dec9] rounded font-mono"
                      />
                      <input
                        type="number"
                        value={txAmount}
                        onChange={(e) => setTxAmount(e.target.value)}
                        placeholder="Amount (INR)"
                        className="px-2 py-1.5 border border-[#e5dec9] rounded"
                      />
                      <input
                        type="text"
                        value={txRef}
                        onChange={(e) => setTxRef(e.target.value)}
                        placeholder="UTR / Transaction Ref"
                        className="col-span-2 px-2 py-1.5 border border-[#e5dec9] rounded font-mono"
                      />
                    </div>
                    <div className="flex items-center gap-4">
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={txAnon}
                          onChange={(e) => setTxAnon(e.target.checked)}
                        />
                        <span>Anonymous transfer</span>
                      </label>
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={txSuspicious}
                          onChange={(e) => setTxSuspicious(e.target.checked)}
                        />
                        <span>Suspicious payment</span>
                      </label>
                    </div>
                    <button
                      type="button"
                      disabled={busyAction === 'add-tx'}
                      onClick={() =>
                        runAction(
                          'add-tx',
                          async () => {
                            await apiClient.addTransaction(detail.id, {
                              payment_method: txMethod,
                              payment_gateway: txGateway || undefined,
                              identifier_value: txIdentifier || undefined,
                              amount_inr: txAmount ? Number(txAmount) : undefined,
                              transaction_ref: txRef || undefined,
                              is_anonymous_transfer: txAnon,
                              is_suspicious_payment: txSuspicious,
                            });
                            setShowAddTx(false);
                            setTxIdentifier('');
                            setTxAmount('');
                            setTxRef('');
                          },
                          'Transaction record saved.'
                        )
                      }
                      className="px-3 py-1.5 bg-[#111827] text-white rounded font-medium"
                    >
                      Save transaction
                    </button>
                  </div>
                )}
              </div>

              {/* Payment Proof */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <h3 className="text-sm font-semibold text-[#111827]">Payment proof</h3>
                {latestPay && (latestPay.extracted_identifiers.length > 0 || latestPay.verified_transactions.length > 0) ? (
                  <div className="space-y-2 text-xs">
                    {latestPay.extracted_identifiers.map((item, i) => (
                      <div
                        key={i}
                        className="bg-white border border-[#e5dec9] rounded p-2.5 flex items-center justify-between"
                      >
                        <div>
                          <div className="font-mono text-[#111827]">{item.normalized_value}</div>
                          <div className="text-[11px] text-[#5c6370]">
                            {item.sub_type} · {item.source_field}
                          </div>
                        </div>
                        <span className="text-[11px] px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9]">
                          {item.record_kind}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#5c6370]">
                    No payment identifiers or transactions recorded yet. Run investigation analysis or add a payment record.
                  </p>
                )}
              </div>
            </div>

            {/* Payment Warning Signs Checked */}
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
              <h3 className="text-sm font-semibold text-[#111827] mb-3">
                Payment warning signs checked ({latestPay?.red_flags.length ?? 0})
              </h3>
              {latestPay?.red_flags && latestPay.red_flags.length > 0 ? (
                <div className="space-y-2">
                  {latestPay.red_flags.map((rf) => (
                    <div
                      key={rf.rule_code}
                      className="bg-white border border-[#e5dec9] rounded p-3 text-xs flex items-start justify-between gap-3"
                    >
                      <div>
                        <div className="font-semibold text-[#111827]">{rf.title}</div>
                        <p className="text-[#5c6370] mt-0.5">{rf.explanation}</p>
                      </div>
                      <span className="shrink-0 font-semibold text-red-700 bg-red-50 border border-red-200 px-2 py-0.5 rounded">
                        +{rf.weight} pts
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#5c6370]">
                  No payment warning signs triggered.
                </p>
              )}
            </div>
          </div>
        )}

        {/* STEP 5 — RISK */}
        {activeStep === 'risk' && (
          <div className="space-y-5">
            {!latestRisk ? (
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-6 text-xs text-[#5c6370]">
                No risk assessment has been run yet. Click &ldquo;Run investigation analysis&rdquo; in the header above.
              </div>
            ) : (
              <>
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                    <div className="text-[11px] text-[#5c6370]">Preliminary score</div>
                    <div className="text-2xl font-semibold text-[#111827] mt-1">
                      {latestRisk.overall_score != null ? `${Math.round(latestRisk.overall_score)} / 100` : '—'}
                    </div>
                    <div className="text-xs font-medium text-[#ea580c] mt-0.5">
                      {latestRisk.risk_level || 'Insufficient Data'}
                    </div>
                  </div>
                  <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                    <div className="text-[11px] text-[#5c6370]">Suggested fraud category</div>
                    <div className="text-base font-semibold text-[#111827] mt-1">
                      {latestRisk.fraud_type || 'Undetermined'}
                    </div>
                    <div className="text-[11px] text-[#5c6370] mt-1">
                      {latestRisk.classification_explanation || '—'}
                    </div>
                  </div>
                  <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
                    <div className="text-[11px] text-[#5c6370]">AI interpretation</div>
                    <div className="text-xs text-[#111827] mt-1">
                      {latestRisk.llm_available
                        ? latestRisk.llm_summary
                        : 'Local AI model not configured — deterministic rule scoring only.'}
                    </div>
                  </div>
                </div>

                {/* Warning signs found + Agree? checkboxes */}
                <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-[#111827]">
                      Warning signs found
                    </h3>
                    <button
                      type="button"
                      disabled={busyAction === 'save-flags'}
                      onClick={() =>
                        runAction(
                          'save-flags',
                          async () => {
                            await apiClient.updateRiskFlagDecisions(detail.id, flagDecisions);
                          },
                          'Warning sign review saved.'
                        )
                      }
                      className="px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded"
                    >
                      Save flag review
                    </button>
                  </div>

                  <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead>
                        <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                          <th className="py-2 px-3 font-medium">Factor / Warning sign</th>
                          <th className="py-2 px-3 font-medium">Explanation</th>
                          <th className="py-2 px-3 font-medium">Points</th>
                          <th className="py-2 px-3 font-medium text-right">Agree?</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#e5dec9]">
                        {(latestRisk.factor_contributions || []).map((fc) => {
                          const checked = flagDecisions[fc.factor] ?? true;
                          return (
                            <tr key={fc.factor}>
                              <td className="py-2 px-3 font-medium text-[#111827]">{fc.factor}</td>
                              <td className="py-2 px-3 text-[#5c6370]">{fc.rationale}</td>
                              <td className="py-2 px-3 font-mono">{fc.points}</td>
                              <td className="py-2 px-3 text-right">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={(e) =>
                                    setFlagDecisions((prev) => ({
                                      ...prev,
                                      [fc.factor]: e.target.checked,
                                    }))
                                  }
                                />
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Also checked + Thresholds */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                  <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-2 text-xs">
                    <h3 className="text-sm font-semibold text-[#111827]">Also checked</h3>
                    <div>
                      <span className="font-medium text-emerald-800">Positive / reassuring: </span>
                      <span className="text-[#5c6370]">
                        {latestRisk.positive_indicators?.join('; ') || 'None recorded'}
                      </span>
                    </div>
                    <div>
                      <span className="font-medium text-amber-800">Missing information: </span>
                      <span className="text-[#5c6370]">
                        {latestRisk.missing_information?.join('; ') || 'None'}
                      </span>
                    </div>
                  </div>

                  <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5">
                    <h3 className="text-sm font-semibold text-[#111827] mb-2">Risk thresholds</h3>
                    <div className="grid grid-cols-4 gap-2 text-center text-xs">
                      <div className="p-2 rounded bg-emerald-50 border border-emerald-200 text-emerald-900">
                        <div className="font-semibold">Low</div>
                        <div className="text-[11px]">0–29</div>
                      </div>
                      <div className="p-2 rounded bg-amber-50 border border-amber-200 text-amber-900">
                        <div className="font-semibold">Medium</div>
                        <div className="text-[11px]">30–59</div>
                      </div>
                      <div className="p-2 rounded bg-orange-50 border border-orange-200 text-orange-900">
                        <div className="font-semibold">High</div>
                        <div className="text-[11px]">60–84</div>
                      </div>
                      <div className="p-2 rounded bg-red-50 border border-red-200 text-red-900">
                        <div className="font-semibold">Critical</div>
                        <div className="text-[11px]">85–100</div>
                      </div>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* STEP 6 — DECIDE */}
        {activeStep === 'decide' && (
          <div className="space-y-5">
            {/* 5-Stage Workflow Bar */}
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                {[
                  { n: 1, label: '1. You check' },
                  { n: 2, label: '2. Admin reviews' },
                  { n: 3, label: '3. Approved or sent back' },
                  { n: 4, label: '4. Notice released' },
                  { n: 5, label: '5. Website watched' },
                ].map((st) => (
                  <div
                    key={st.n}
                    className={`px-3 py-2 rounded border text-center font-medium ${
                      wfStage >= st.n
                        ? 'bg-[#0d1424] text-white border-[#0d1424]'
                        : 'bg-white text-[#5c6370] border-[#e5dec9]'
                    }`}
                  >
                    {st.label}
                  </div>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              {/* Your decision */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <h2 className="text-sm font-semibold text-[#111827] flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-[#ea580c]" />
                  <span>Your decision</span>
                </h2>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <label className="block text-[#5c6370] mb-1">Action</label>
                    <select
                      value={actionType}
                      onChange={(e) => setActionType(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                    >
                      <option value="accept_ai">Accept AI suggestion</option>
                      <option value="modify_classification">Modify classification</option>
                      <option value="reject_classification">Reject AI suggestion</option>
                      <option value="further_examination">Further examination</option>
                      <option value="benign_false_positive">Benign / False positive</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[#5c6370] mb-1">Outcome</label>
                    <select
                      value={decision}
                      onChange={(e) => setDecision(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                    >
                      <option value="confirmed_fraud">Confirmed fraud</option>
                      <option value="suspicious_monitor">Suspicious — monitor</option>
                      <option value="needs_more_info">Needs more info</option>
                      <option value="false_positive">False positive</option>
                    </select>
                  </div>
                  <div className="col-span-2">
                    <label className="block text-[#5c6370] mb-1">Final classification</label>
                    <select
                      value={finalCategory}
                      onChange={(e) => setFinalCategory(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                    >
                      {(riskConfig?.fraud_categories || [
                        { code: 'phishing', label: 'Phishing' },
                        { code: 'fake_government', label: 'Fake government website' },
                        { code: 'fake_banking', label: 'Fake banking / financial service' },
                        { code: 'fake_investment', label: 'Fake investment / trading' },
                        { code: 'fraudulent_payment', label: 'Fraudulent payment activity' },
                        { code: 'suspicious_undetermined', label: 'Suspicious — undetermined' },
                        { code: 'benign', label: 'Benign / legitimate' },
                      ]).map((cat) => (
                        <option key={cat.code} value={cat.code}>
                          {cat.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="col-span-2">
                    <label className="block text-[#5c6370] mb-1">Reason &amp; remarks *</label>
                    <textarea
                      rows={3}
                      value={remarks}
                      onChange={(e) => setRemarks(e.target.value)}
                      placeholder="Document your verified findings and justification..."
                      className="w-full px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                    />
                  </div>
                  <div className="col-span-2">
                    <label className="block text-[#5c6370] mb-1">Recommended next action</label>
                    <input
                      type="text"
                      value={recommendedAction}
                      onChange={(e) => setRecommendedAction(e.target.value)}
                      placeholder="e.g. Issue Section 79(3)(b) takedown notice to registrar"
                      className="w-full px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-2">
                  <button
                    type="button"
                    disabled={!remarks.trim() || busyAction === 'submit-admin'}
                    onClick={() =>
                      runAction(
                        'submit-admin',
                        async () => {
                          await submitVerification(detail.id, {
                            officer_name: currentUser?.full_name || 'Officer',
                            action_type: actionType,
                            decision,
                            final_category: finalCategory,
                            decision_reason: decisionReason || remarks,
                            recommended_action: recommendedAction || undefined,
                            remarks: remarks.trim(),
                            submit_to_admin: true,
                          });
                        },
                        'Case verified and sent to Admin for approval.'
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-[#111827] hover:bg-[#1f2937] text-white rounded disabled:opacity-50"
                  >
                    <Send className="w-3.5 h-3.5 text-[#ea580c]" />
                    <span>Send to Admin for approval</span>
                  </button>
                  <button
                    type="button"
                    disabled={!remarks.trim() || busyAction === 'save-later'}
                    onClick={() =>
                      runAction(
                        'save-later',
                        async () => {
                          await submitVerification(detail.id, {
                            officer_name: currentUser?.full_name || 'Officer',
                            action_type: actionType,
                            decision: 'needs_more_info',
                            final_category: finalCategory,
                            decision_reason: decisionReason || remarks,
                            recommended_action: recommendedAction || undefined,
                            remarks: remarks.trim(),
                            submit_to_admin: false,
                          });
                        },
                        'Draft verification saved.'
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-white border border-[#e5dec9] hover:bg-[#f5efe6] text-[#111827] rounded disabled:opacity-50"
                  >
                    <Save className="w-3.5 h-3.5" />
                    <span>Save and finish later</span>
                  </button>
                </div>
              </div>

              {/* Evidence Summary & Enforcement Action */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-4">
                <div>
                  <h2 className="text-sm font-semibold text-[#111827]">
                    Evidence Summary & Enforcement Action
                  </h2>
                  <p className="text-xs text-[#5c6370] mt-0.5">
                    Prepare takedown notices, update watch-list monitoring, and compile supporting evidence for approval.
                  </p>
                </div>

                <div className="bg-white border border-[#e5dec9] rounded p-3 space-y-2.5 text-xs">
                  <div className="font-medium text-[#111827]">Draft Section 79(3)(b) Notice</div>
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={noticeRecipientType}
                      onChange={(e) => setNoticeRecipientType(e.target.value)}
                      className="px-2 py-1.5 border border-[#e5dec9] rounded"
                    >
                      <option value="domain_registrar">Domain Registrar</option>
                      <option value="hosting_provider">Hosting Provider</option>
                      <option value="intermediary_platform">Intermediary Platform</option>
                      <option value="payment_gateway">Payment Gateway</option>
                    </select>
                    <input
                      type="text"
                      value={noticeRecipientName}
                      onChange={(e) => setNoticeRecipientName(e.target.value)}
                      placeholder="Recipient / Grievance Officer"
                      className="px-2 py-1.5 border border-[#e5dec9] rounded"
                    />
                  </div>
                  <input
                    type="text"
                    value={noticeDeadline}
                    onChange={(e) => setNoticeDeadline(e.target.value)}
                    placeholder="Compliance deadline (e.g. 48 hours)"
                    className="w-full px-2 py-1.5 border border-[#e5dec9] rounded"
                  />
                  <textarea
                    rows={2}
                    value={noticeCustomText}
                    onChange={(e) => setNoticeCustomText(e.target.value)}
                    placeholder="Optional custom notice text (leave blank to auto-draft from verified findings)"
                    className="w-full px-2 py-1.5 border border-[#e5dec9] rounded"
                  />
                  <button
                    type="button"
                    disabled={busyAction === 'draft-notice'}
                    onClick={() =>
                      runAction(
                        'draft-notice',
                        async () => {
                          await apiClient.createNoticeDraft(detail.id, {
                            recipient_type: noticeRecipientType,
                            recipient_name: noticeRecipientName,
                            target_indicators: detail.indicators.map((i) => i.normalized_value).slice(0, 5),
                            compliance_deadline: noticeDeadline,
                            custom_text: noticeCustomText.trim() || undefined,
                          });
                        },
                        'Section 79(3)(b) notice draft generated.'
                      )
                    }
                    className="px-3 py-1.5 bg-[#111827] text-white rounded font-medium"
                  >
                    Generate notice draft
                  </button>

                  {detail.notices.length > 0 && (
                    <div className="pt-2 border-t border-[#e5dec9] space-y-2">
                      {detail.notices.map((n) => (
                        <div key={n.id} className="space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            <div>
                              <span className="font-mono font-medium">
                                Ref: {detail.ncrp_ack_no} (v{n.version_number})
                              </span>
                              <span className="ml-2 px-1.5 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9] text-[11px]">
                                {n.status === 'officer_approved'
                                  ? 'Approved'
                                  : n.status === 'under_review'
                                  ? 'Under Review'
                                  : 'Draft'}
                              </span>
                              <div className="text-[11px] text-[#5c6370]">
                                Generated: {new Date(n.created_at).toLocaleString()}
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() =>
                                  setPreviewNoticeId(previewNoticeId === n.id ? null : n.id)
                                }
                                className="px-2 py-1 border border-[#e5dec9] rounded text-[#111827] hover:bg-[#f5efe6]"
                              >
                                {previewNoticeId === n.id ? 'Hide Notice' : 'View Notice'}
                              </button>
                              <button
                                type="button"
                                onClick={() => apiClient.downloadNotice(n.id, 'docx')}
                                className="text-[#ea580c] hover:underline font-medium"
                              >
                                Download DOCX
                              </button>
                              <button
                                type="button"
                                onClick={() => apiClient.downloadNotice(n.id, 'pdf')}
                                className="text-[#ea580c] hover:underline font-medium"
                              >
                                Download PDF
                              </button>
                            </div>
                          </div>
                          {previewNoticeId === n.id && (
                            <NoticePreviewCard notice={n} />
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Add to Watch List */}
                <div className="bg-white border border-[#e5dec9] rounded p-3 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-medium text-[#111827]">Watch list monitoring</div>
                    <div className="text-[#5c6370]">
                      {hasMonitoring
                        ? 'Active on Watch List'
                        : 'Monitor domain/URL for DNS, SSL, or content changes'}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busyAction === 'watch'}
                    onClick={() =>
                      runAction(
                        'watch',
                        async () => {
                          await apiClient.createMonitoring({
                            complaint_id: detail.id,
                            domain_name: domainInput || undefined,
                            target_url: inspectUrl || undefined,
                            frequency_hours: 24,
                          });
                        },
                        'Added to Watch List.'
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#f5efe6] border border-[#e5dec9] hover:bg-[#e5dec9]/60 rounded font-medium text-[#111827]"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>{hasMonitoring ? 'Active' : 'Watch website'}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
