import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  Globe,
  Link2,
} from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import { FRAUD_CATEGORIES } from '../data/mockData';
import { apiClient, type BackendComplaintDetail } from '../api/client';
import {
  InvestigationStatusBadge,
  ProvenanceBadge,
} from '../components/ui/Badges';
import type { FraudCategoryCode, InvestigationStatus } from '../types/investigation';

const SECTIONS = [
  { id: 'overview', num: 1, label: 'Overview & Narrative' },
  { id: 'indicators', num: 2, label: 'Extracted Indicators' },
  { id: 'website', num: 3, label: 'Website Inspection & Evidence' },
  { id: 'domain', num: 4, label: 'Domain, Local Intel & Blacklist' },
  { id: 'payment', num: 5, label: 'Payment Intelligence' },
  { id: 'correlation', num: 6, label: 'Infrastructure & Correlation' },
  { id: 'risk', num: 7, label: 'Explainable Risk & Red Flags' },
  { id: 'verification', num: 8, label: 'Verification & Sec 79(3)(b)' },
] as const;

type SectionId = (typeof SECTIONS)[number]['id'];

export const ComplaintInvestigationPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { currentUser, getComplaintDetail, submitVerification, saveLocalIntelligence } = useAppState();

  const [complaint, setComplaint] = useState<BackendComplaintDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeSection, setActiveSection] = useState<SectionId>('overview');

  const [decision, setDecision] = useState<
    'confirmed_fraud' | 'suspicious_monitor' | 'false_positive' | 'needs_more_info'
  >('confirmed_fraud');
  const [selectedCategory, setSelectedCategory] = useState<FraudCategoryCode>(
    'suspicious_undetermined'
  );
  const [remarks, setRemarks] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [savedBanner, setSavedBanner] = useState<string | null>(null);

  // Local Intelligence Record manager state
  const [intelType, setIntelType] = useState('domain');
  const [intelValue, setIntelValue] = useState('');
  const [intelStatus, setIntelStatus] = useState('under_monitoring');
  const [intelSource, setIntelSource] = useState('TN Cyber Crime Local Watchlist');
  const [intelRef, setIntelRef] = useState('');
  const [intelReason, setIntelReason] = useState('');
  const [intelSaving, setIntelSaving] = useState(false);
  const [intelSavedMsg, setIntelSavedMsg] = useState<string | null>(null);

  // Phase 3 inspection & enrichment state
  const [inspectUrl, setInspectUrl] = useState('');
  const [inspecting, setInspecting] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [enrichingDomain, setEnrichingDomain] = useState<string | null>(null);
  const [enrichError, setEnrichError] = useState<string | null>(null);
  const [screenshotUrls, setScreenshotUrls] = useState<Record<string, string>>({});
  const [orchestrating, setOrchestrating] = useState(false);
  const [orchestrateError, setOrchestrateError] = useState<string | null>(null);

  // Phase 5 Verification, Notices & Monitoring state
  const [actionType, setActionType] = useState('accept_ai');
  const [decisionReason, setDecisionReason] = useState('');
  const [recommendedAction, setRecommendedAction] = useState('');
  const [confirmedFlags, setConfirmedFlags] = useState<string[]>([]);
  const [rejectedFlags, setRejectedFlags] = useState<string[]>([]);
  const [recipientType, setRecipientType] = useState('domain_registrar');
  const [recipientName, setRecipientName] = useState('');
  const [complianceDeadline, setComplianceDeadline] = useState('');
  const [editedNoticeText, setEditedNoticeText] = useState('');
  const [noticeBusy, setNoticeBusy] = useState(false);
  const [noticeError, setNoticeError] = useState<string | null>(null);
  const [monFreq, setMonFreq] = useState(24);
  const [monBusy, setMonBusy] = useState(false);
  const [txMethod, setTxMethod] = useState('upi');
  const [txGateway, setTxGateway] = useState('');
  const [txIdVal, setTxIdVal] = useState('');
  const [txRef, setTxRef] = useState('');
  const [txAnon, setTxAnon] = useState(false);
  const [txSusp, setTxSusp] = useState(false);
  const [txSaving, setTxSaving] = useState(false);

  const loadDetail = async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getComplaintDetail(id);
      setComplaint(data);
      if (data.latest_verification) {
        setDecision(data.latest_verification.decision);
        setSelectedCategory(data.latest_verification.final_category as FraudCategoryCode);
        setRemarks(data.latest_verification.remarks);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load complaint.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!id) return;
    let active = true;
    getComplaintDetail(id)
      .then((data) => {
        if (!active) return;
        setComplaint(data);
        setError(null);
        if (data.latest_verification) {
          setDecision(data.latest_verification.decision);
          setSelectedCategory(
            data.latest_verification.final_category as FraudCategoryCode
          );
          setRemarks(data.latest_verification.remarks);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : 'Failed to load complaint.'
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  if (loading) {
    return (
      <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500">
        Loading complaint investigation record...
      </div>
    );
  }

  if (error || !complaint) {
    return (
      <div className="rounded-lg border border-zinc-200 bg-white p-8 text-center">
        <h1 className="text-lg font-semibold text-zinc-900">
          Complaint Not Found
        </h1>
        <p className="mt-1 text-sm text-zinc-500">
          {error || 'The requested NCRP complaint record could not be located.'}
        </p>
        <Link
          to="/review"
          className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-zinc-900 px-4 py-2 text-xs font-medium text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Review Findings
        </Link>
      </div>
    );
  }

  const handleSaveVerification = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSavedBanner(null);
    try {
      await submitVerification(complaint.id, {
        officer_name: currentUser?.full_name || 'Insp. R. Karthikeyan',
        action_type: actionType,
        decision,
        final_category: selectedCategory,
        decision_reason: decisionReason.trim() || undefined,
        recommended_action: recommendedAction.trim() || undefined,
        confirmed_red_flags: confirmedFlags,
        rejected_red_flags: rejectedFlags,
        remarks: remarks.trim() || 'Reviewed extracted indicators and leads.',
      });
      await loadDetail();
      setSavedBanner('Officer verification decision saved to audit history.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Case Header */}
      <div className="rounded-lg border border-zinc-200 bg-white p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <Link
              to="/review"
              className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-900"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Review Findings
            </Link>
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <h1 className="font-mono text-xl font-semibold text-zinc-900">
                {complaint.ncrp_ack_no}
              </h1>
              <InvestigationStatusBadge
                status={(complaint.processing_status as InvestigationStatus) || 'ready_for_review'}
              />
              {complaint.latest_verification && (
                <ProvenanceBadge kind="officer_verified" />
              )}
            </div>
            <div className="mt-1.5 text-xs text-zinc-500">
              {complaint.state_district || 'District N/A'} • Incident Date:{' '}
              {complaint.complaint_date || 'N/A'} • Reported Loss:{' '}
              <span className="font-mono font-semibold text-zinc-800">
                {complaint.amount_lost_inr !== null
                  ? `₹${complaint.amount_lost_inr.toLocaleString('en-IN')}`
                  : 'N/A'}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={orchestrating || currentUser?.role === 'viewer'}
              onClick={async () => {
                setOrchestrating(true);
                setOrchestrateError(null);
                try {
                  await apiClient.orchestrateInvestigation(complaint.id);
                  await loadDetail();
                } catch (err) {
                  setOrchestrateError(err instanceof Error ? err.message : 'Orchestration failed.');
                } finally {
                  setOrchestrating(false);
                }
              }}
              className="rounded-md border border-zinc-300 bg-white px-3.5 py-2 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:bg-zinc-100"
            >
              {orchestrating ? 'Running Assessment...' : 'Run / Refresh Assessment'}
            </button>
            <button
              type="button"
              onClick={() => setActiveSection('verification')}
              className="rounded-md bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800"
            >
              Verify &amp; Classify Case
            </button>
          </div>
        </div>
        {orchestrateError && (
          <div className="mt-3 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
            {orchestrateError}
          </div>
        )}

        {/* 8-Section Navigation Bar */}
        <div className="mt-5 flex gap-1.5 overflow-x-auto border-t border-zinc-100 pt-4">
          {SECTIONS.map((sec) => {
            const active = activeSection === sec.id;
            return (
              <button
                key={sec.id}
                type="button"
                onClick={() => setActiveSection(sec.id)}
                className={`shrink-0 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'bg-zinc-900 text-white'
                    : 'bg-zinc-100 text-zinc-700 hover:bg-zinc-200'
                }`}
              >
                {sec.num}. {sec.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Section 1: Overview & Narrative */}
      {activeSection === 'overview' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6 lg:col-span-2">
            <h2 className="text-sm font-semibold text-zinc-900">
              1. Original Complaint Information &amp; Intake Details
            </h2>
            <div>
              <div className="text-xs font-medium text-zinc-500">
                Complaint Narrative
              </div>
              <p className="mt-1 rounded-md border border-zinc-200 bg-zinc-50 p-4 text-sm leading-relaxed text-zinc-800">
                {complaint.narrative_text}
              </p>
            </div>
            {complaint.crime_additional_info && (
              <div>
                <div className="text-xs font-medium text-zinc-500">
                  Crime Additional Information
                </div>
                <p className="mt-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-xs text-zinc-800">
                  {complaint.crime_additional_info}
                </p>
              </div>
            )}
            {complaint.suspect_details && (
              <div>
                <div className="text-xs font-medium text-zinc-500">
                  Suspect Details
                </div>
                <p className="mt-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 text-xs text-zinc-800">
                  {complaint.suspect_details}
                </p>
              </div>
            )}
            {complaint.evidence_references && (
              <div>
                <div className="text-xs font-medium text-zinc-500">
                  Evidence References
                </div>
                <p className="mt-1 rounded-md border border-zinc-200 bg-zinc-50 p-3 font-mono text-xs text-zinc-800">
                  {complaint.evidence_references}
                </p>
              </div>
            )}
          </div>

          <div className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6">
            <h3 className="text-sm font-semibold text-zinc-900">
              Preserved Raw Fields &amp; Metadata
            </h3>
            <div className="space-y-2 text-xs">
              <div>
                <span className="text-zinc-500">Reported Category: </span>
                <span className="font-medium text-zinc-900">
                  {complaint.reported_category || 'N/A'}
                </span>
              </div>
              <div>
                <span className="text-zinc-500">Jurisdiction: </span>
                <span className="font-medium text-zinc-900">
                  {complaint.jurisdiction_details || 'N/A'}
                </span>
              </div>
              <div>
                <span className="text-zinc-500">Extracted Indicators: </span>
                <span className="font-mono font-semibold text-zinc-900">
                  {complaint.indicators.length}
                </span>
              </div>
              <div>
                <span className="text-zinc-500">Shared-Indicator Leads: </span>
                <span className="font-mono font-semibold text-zinc-900">
                  {complaint.correlations.length}
                </span>
              </div>
            </div>
            <div className="border-t border-zinc-100 pt-3">
              <div className="text-xs font-medium text-zinc-500">
                Original Row Columns (Preserved)
              </div>
              <pre className="mt-1.5 max-h-48 overflow-auto rounded border border-zinc-200 bg-zinc-50 p-2 font-mono text-[11px] text-zinc-700">
                {JSON.stringify(complaint.raw_row_json, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}

      {/* Section 2: Extracted Indicators */}
      {activeSection === 'indicators' && (
        <div className="rounded-lg border border-zinc-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 px-5 py-4">
            <h2 className="text-sm font-semibold text-zinc-900">
              2. Layered Extracted Indicators ({complaint.indicators.length})
            </h2>
            <span className="rounded border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 font-mono text-[11px] text-zinc-600">
              Local AI Layer: {complaint.ai_extraction_status}
            </span>
          </div>
          {complaint.indicators.length === 0 ? (
            <div className="p-6 text-sm text-zinc-500">
              No digital indicators were extracted from this complaint.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-zinc-200 bg-zinc-50 uppercase text-zinc-500">
                  <tr>
                    <th className="px-5 py-3 font-medium">Type &amp; Method</th>
                    <th className="px-5 py-3 font-medium">Original Value</th>
                    <th className="px-5 py-3 font-medium">Normalized</th>
                    <th className="px-5 py-3 font-medium">Source Field &amp; Excerpt</th>
                    <th className="px-5 py-3 font-medium">Local Intel Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100">
                  {complaint.indicators.map((ind) => (
                    <tr key={ind.id}>
                      <td className="px-5 py-3">
                        <div className="font-medium text-zinc-900">{ind.sub_type}</div>
                        <div className="font-mono text-[11px] text-zinc-500">
                          {ind.extraction_method} • {ind.validation_status} ({Math.round(ind.confidence * 100)}%)
                        </div>
                      </td>
                      <td className="px-5 py-3 font-mono text-zinc-800">
                        {ind.raw_value}
                      </td>
                      <td className="px-5 py-3 font-mono text-zinc-600">
                        {ind.normalized_value}
                      </td>
                      <td className="px-5 py-3 text-zinc-600">
                        <div className="font-mono text-[11px] text-zinc-500">
                          [{ind.source_field}]
                        </div>
                        <div className="max-w-xs truncate">{ind.source_text_excerpt}</div>
                      </td>
                      <td className="px-5 py-3">
                        <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[11px] font-medium text-zinc-800">
                          {ind.local_intel_status}
                        </span>
                        {ind.local_intel_source && (
                          <div className="mt-1 text-[11px] text-zinc-500">
                            {ind.local_intel_source}
                            {ind.local_intel_reference ? ` (${ind.local_intel_reference})` : ''}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Section 3: Website Inspection & Evidence */}
      {activeSection === 'website' && (
        <div className="space-y-4">
          <div className="rounded-lg border border-zinc-200 bg-white p-5">
            <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">
                  3. Isolated Website Inspection &amp; Evidence
                </h2>
                <p className="text-xs text-zinc-500">
                  Executes only inside an isolated Playwright container with egress proxy enforcement.
                </p>
              </div>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const target =
                    inspectUrl.trim() ||
                    complaint.indicators.find((i) => i.indicator_type === 'url' || i.indicator_type === 'payment_link')?.normalized_value ||
                    '';
                  if (!target) return;
                  setInspecting(true);
                  setInspectError(null);
                  try {
                    await apiClient.inspectWebsite(complaint.id, target);
                    await loadDetail();
                  } catch (err) {
                    setInspectError(err instanceof Error ? err.message : 'Inspection failed.');
                  } finally {
                    setInspecting(false);
                  }
                }}
                className="flex flex-wrap items-center gap-2"
              >
                <input
                  type="text"
                  value={inspectUrl}
                  onChange={(e) => setInspectUrl(e.target.value)}
                  placeholder={
                    complaint.indicators.find((i) => i.indicator_type === 'url' || i.indicator_type === 'payment_link')?.normalized_value ||
                    'https://example-url...'
                  }
                  className="w-64 rounded border border-zinc-300 px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                />
                <button
                  type="submit"
                  disabled={inspecting || currentUser?.role === 'viewer'}
                  className="rounded-md bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
                >
                  {inspecting ? 'Inspecting...' : 'Inspect Website'}
                </button>
              </form>
            </div>
            {inspectError && (
              <div className="mt-3 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {inspectError}
              </div>
            )}
          </div>

          {complaint.website_inspections.length === 0 ? (
            <div className="rounded-lg border border-zinc-200 bg-white p-6 text-sm text-zinc-500">
              No website inspections recorded yet for this complaint.
            </div>
          ) : (
            complaint.website_inspections.map((site) => (
              <div
                key={site.id}
                className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Globe className="h-4 w-4 text-zinc-500" />
                      <span className="font-mono text-sm font-semibold text-zinc-900">
                        {site.original_url}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-zinc-500">
                      Final URL: <span className="font-mono">{site.final_url || 'N/A'}</span> • HTTP:{' '}
                      <span className="font-mono">{site.http_status ?? 'N/A'}</span> •{' '}
                      {new Date(site.inspected_at).toLocaleString()}
                    </div>
                  </div>
                  <span className="rounded border border-zinc-300 bg-zinc-50 px-2.5 py-0.5 font-mono text-xs font-medium text-zinc-800">
                    {site.inspection_status}
                  </span>
                </div>

                {site.failure_reason && (
                  <div className="rounded border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-950">
                    <strong>Status Note:</strong> {site.failure_reason}
                  </div>
                )}

                {site.page_title && (
                  <div className="text-xs text-zinc-700">
                    <strong>Website Title:</strong> {site.page_title}
                  </div>
                )}

                {site.visible_text && (
                  <div>
                    <div className="text-xs font-semibold text-zinc-700">Visible Page Text</div>
                    <p className="mt-1 rounded border border-zinc-200 bg-zinc-50 p-3 font-mono text-[11px] text-zinc-700">
                      {site.visible_text}
                    </p>
                  </div>
                )}

                {site.suspicious_claims.length > 0 && (
                  <div className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                    <strong>Suspicious Claims Observed:</strong>
                    <ul className="mt-1 list-disc pl-4">
                      {site.suspicious_claims.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {site.screenshot_evidence_id && (
                  <div className="space-y-2 rounded border border-zinc-200 bg-zinc-50 p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-zinc-600">
                        Screenshot SHA-256: {site.screenshot_sha256}
                      </span>
                      <button
                        type="button"
                        onClick={async () => {
                          const url = await apiClient.fetchEvidenceBlobUrl(site.screenshot_evidence_id!);
                          setScreenshotUrls((prev) => ({ ...prev, [site.id]: url }));
                        }}
                        className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100"
                      >
                        Load Screenshot Preview
                      </button>
                    </div>
                    {screenshotUrls[site.id] && (
                      <img
                        src={screenshotUrls[site.id]}
                        alt={`Screenshot of ${site.original_url}`}
                        className="max-h-72 rounded border border-zinc-300"
                      />
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* Section 4: Local Intelligence Manager + Domain Intel Pending Phase 3 */}
      {activeSection === 'domain' && (
        <div className="space-y-6">
          <div className="rounded-lg border border-zinc-200 bg-white p-6">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">
                  4. Local Intelligence Records
                </h2>
                <p className="text-xs text-zinc-500">
                  Record verified local intelligence statuses backed by an explicit source and reference.
                </p>
              </div>
              <span className="rounded border border-zinc-200 bg-zinc-50 px-2.5 py-0.5 text-xs font-medium text-zinc-700">
                Officer / Admin Only
              </span>
            </div>

            {intelSavedMsg && (
              <div className="mt-3 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                {intelSavedMsg}
              </div>
            )}

            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!intelValue.trim()) return;
                setIntelSaving(true);
                setIntelSavedMsg(null);
                try {
                  await saveLocalIntelligence({
                    indicator_type: intelType,
                    normalized_value: intelValue.trim(),
                    status: intelStatus,
                    source: intelSource.trim() || 'Local Watchlist',
                    reference: intelRef.trim() || undefined,
                    reason: intelReason.trim() || undefined,
                  });
                  await loadDetail();
                  setIntelSavedMsg(`Saved intelligence record for "${intelValue.trim()}" (${intelStatus}).`);
                  setIntelValue('');
                  setIntelRef('');
                  setIntelReason('');
                } finally {
                  setIntelSaving(false);
                }
              }}
              className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
            >
              <div>
                <label className="block text-xs font-medium text-zinc-700">Indicator Type</label>
                <select
                  value={intelType}
                  onChange={(e) => setIntelType(e.target.value)}
                  className="mt-1 w-full rounded border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                >
                  <option value="domain">domain</option>
                  <option value="url">url</option>
                  <option value="upi_id">upi_id</option>
                  <option value="phone">phone</option>
                  <option value="email">email</option>
                  <option value="telegram">telegram</option>
                  <option value="whatsapp">whatsapp</option>
                  <option value="social_media">social_media</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">Normalized Indicator Value</label>
                <input
                  type="text"
                  required
                  value={intelValue}
                  onChange={(e) => setIntelValue(e.target.value)}
                  placeholder="e.g. parivahan-echallan-verify.in"
                  className="mt-1 w-full rounded border border-zinc-300 px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">Intelligence Status</label>
                <select
                  value={intelStatus}
                  onChange={(e) => setIntelStatus(e.target.value)}
                  className="mt-1 w-full rounded border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                >
                  <option value="new">New</option>
                  <option value="previously_reported">Previously Reported</option>
                  <option value="blacklisted">Blacklisted</option>
                  <option value="under_monitoring">Under Monitoring</option>
                  <option value="previously_actioned">Previously Actioned</option>
                  <option value="whitelisted_benign">Whitelisted / Benign</option>
                  <option value="unknown">Unknown</option>
                  <option value="not_checked">Not Checked</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">Source</label>
                <input
                  type="text"
                  required
                  value={intelSource}
                  onChange={(e) => setIntelSource(e.target.value)}
                  className="mt-1 w-full rounded border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">Reference ID</label>
                <input
                  type="text"
                  value={intelRef}
                  onChange={(e) => setIntelRef(e.target.value)}
                  placeholder="e.g. WL-2026-10"
                  className="mt-1 w-full rounded border border-zinc-300 px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">Reason</label>
                <input
                  type="text"
                  value={intelReason}
                  onChange={(e) => setIntelReason(e.target.value)}
                  placeholder="Reason / basis for status"
                  className="mt-1 w-full rounded border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-900"
                />
              </div>
              <div className="sm:col-span-2 lg:col-span-3">
                <button
                  type="submit"
                  disabled={intelSaving || currentUser?.role === 'viewer'}
                  className="rounded-md bg-zinc-900 px-4 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
                >
                  {intelSaving ? 'Saving...' : 'Save Local Intelligence Record'}
                </button>
              </div>
            </form>
          </div>

          <div className="rounded-lg border border-zinc-200 bg-white p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-zinc-900">
                  Domain, DNS, Hosting, SSL &amp; Blacklist Intelligence
                </h3>
                <p className="text-xs text-zinc-500">
                  Enrich extracted domains using public DNS/RDAP/TLS and authorised blacklist feeds.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {Array.from(
                  new Set(
                    complaint.indicators
                      .filter((i) => i.indicator_type === 'domain')
                      .map((i) => i.normalized_value)
                  )
                ).map((domName) => (
                  <button
                    key={domName}
                    type="button"
                    disabled={enrichingDomain === domName || currentUser?.role === 'viewer'}
                    onClick={async () => {
                      setEnrichingDomain(domName);
                      setEnrichError(null);
                      try {
                        await apiClient.enrichDomain(complaint.id, domName);
                        await loadDetail();
                      } catch (err) {
                        setEnrichError(err instanceof Error ? err.message : 'Domain enrichment failed.');
                      } finally {
                        setEnrichingDomain(null);
                      }
                    }}
                    className="rounded border border-zinc-300 bg-white px-3 py-1.5 font-mono text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:bg-zinc-100"
                  >
                    {enrichingDomain === domName ? `Enriching ${domName}...` : `Enrich ${domName}`}
                  </button>
                ))}
              </div>
            </div>

            {enrichError && (
              <div className="mt-3 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {enrichError}
              </div>
            )}

            {complaint.domain_intel.length === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">
                No domain intelligence retrieved yet. Click an Enrich button above to query DNS, RDAP, SSL, and blacklist feeds.
              </p>
            ) : (
              <div className="mt-4 space-y-4">
                {complaint.domain_intel.map((di) => (
                  <div key={di.id} className="rounded border border-zinc-200 bg-zinc-50 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 pb-2">
                      <span className="font-mono text-sm font-semibold text-zinc-900">{di.domain_name}</span>
                      <span className="rounded border border-zinc-300 bg-white px-2 py-0.5 font-mono text-[11px]">
                        Status: {di.retrieval_status || 'unknown'}
                      </span>
                    </div>
                    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <div>
                        <div className="text-zinc-500">Registrar &amp; Age</div>
                        <div className="font-medium text-zinc-900">{di.registrar || 'Unknown'}</div>
                        <div className="text-zinc-600">
                          Age: {di.domain_age_days !== null ? `${di.domain_age_days} days` : 'Unknown'}
                        </div>
                      </div>
                      <div>
                        <div className="text-zinc-500">Hosting &amp; ASN</div>
                        <div className="font-mono text-zinc-900">IP: {di.hosting_ip || 'Unavailable'}</div>
                        <div className="text-zinc-600">{di.hosting_provider || di.asn || 'ASN Unknown'}</div>
                      </div>
                      <div>
                        <div className="text-zinc-500">SSL / TLS</div>
                        <div className="text-zinc-900">
                          HTTPS: {di.https_available ? 'Available' : 'Unavailable'} ({di.ssl_issuer || 'Unknown'})
                        </div>
                        {di.ssl_error && <div className="text-rose-700">{di.ssl_error}</div>}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {complaint.blacklist_lookups.length > 0 && (
              <div className="mt-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
                  Blacklist &amp; Threat Intelligence Lookups
                </h4>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-zinc-200 bg-zinc-50 text-zinc-500">
                      <tr>
                        <th className="px-3 py-2 font-medium">Indicator</th>
                        <th className="px-3 py-2 font-medium">Scope &amp; Source</th>
                        <th className="px-3 py-2 font-medium">Outcome</th>
                        <th className="px-3 py-2 font-medium">Notes / Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-100">
                      {complaint.blacklist_lookups.map((bl) => (
                        <tr key={bl.id}>
                          <td className="px-3 py-2 font-mono text-zinc-900">{bl.indicator_value}</td>
                          <td className="px-3 py-2 text-zinc-700">
                            {bl.source_name} ({bl.source_scope})
                          </td>
                          <td className="px-3 py-2 font-mono font-semibold text-zinc-800">{bl.outcome}</td>
                          <td className="px-3 py-2 text-zinc-500">{bl.raw_status || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Periodic Monitoring Controls (Phase 5) */}
          <div className="rounded-lg border border-zinc-200 bg-white p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 pb-3">
              <div>
                <h3 className="text-sm font-semibold text-zinc-900">
                  Periodic Domain &amp; Website Monitoring
                </h3>
                <p className="text-xs text-zinc-500">
                  Detect DNS, IP, SSL, blacklist, or website changes on a configured schedule.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={monFreq}
                  onChange={(e) => setMonFreq(Number(e.target.value))}
                  className="rounded border border-zinc-300 bg-white px-2 py-1 text-xs text-zinc-800"
                >
                  <option value={6}>Every 6 hours</option>
                  <option value={12}>Every 12 hours</option>
                  <option value={24}>Every 24 hours</option>
                  <option value={72}>Every 72 hours</option>
                </select>
                <button
                  type="button"
                  disabled={monBusy || currentUser?.role === 'viewer'}
                  onClick={async () => {
                    const dom = complaint.indicators.find((i) => i.indicator_type === 'domain')?.normalized_value;
                    const url = complaint.indicators.find((i) => i.indicator_type === 'url' || i.indicator_type === 'payment_link')?.normalized_value;
                    setMonBusy(true);
                    try {
                      await apiClient.createMonitoring({
                        complaint_id: complaint.id,
                        domain_name: dom,
                        target_url: url,
                        frequency_hours: monFreq,
                      });
                      await loadDetail();
                    } finally {
                      setMonBusy(false);
                    }
                  }}
                  className="rounded-md bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
                >
                  {monBusy ? 'Enabling...' : 'Enable Monitoring'}
                </button>
              </div>
            </div>

            {complaint.monitoring_records.length === 0 ? (
              <p className="mt-3 text-xs text-zinc-500">
                Monitoring is not enabled for this complaint yet.
              </p>
            ) : (
              <div className="mt-3 space-y-2">
                {complaint.monitoring_records.map((mr) => (
                  <div key={mr.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-zinc-200 bg-zinc-50 p-3 text-xs">
                    <div>
                      <div className="font-mono font-medium text-zinc-900">
                        {mr.domain_name || mr.target_url || 'Target'} • Every {mr.frequency_hours}h
                      </div>
                      <div className="text-zinc-500">
                        Status: {mr.is_active ? 'Active' : 'Paused'} • Last Checked:{' '}
                        {mr.last_checked_at ? new Date(mr.last_checked_at).toLocaleString() : 'Never'}
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={currentUser?.role === 'viewer'}
                        onClick={async () => {
                          await apiClient.runMonitoringCheck(mr.id);
                          await loadDetail();
                        }}
                        className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100"
                      >
                        Run Check Now
                      </button>
                      <button
                        type="button"
                        disabled={currentUser?.role === 'viewer'}
                        onClick={async () => {
                          await apiClient.updateMonitoring(mr.id, { is_active: !mr.is_active });
                          await loadDetail();
                        }}
                        className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-100"
                      >
                        {mr.is_active ? 'Disable' : 'Enable'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Section 5: Payment Intelligence */}
      {activeSection === 'payment' && (
        <div className="space-y-4">
          {/* Manual Verified Transaction Entry */}
          <div className="rounded-lg border border-zinc-200 bg-white p-5">
            <h3 className="text-sm font-semibold text-zinc-900">
              Record Verified Transaction Details
            </h3>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setTxSaving(true);
                try {
                  await apiClient.addTransaction(complaint.id, {
                    payment_method: txMethod,
                    payment_gateway: txGateway.trim() || undefined,
                    identifier_value: txIdVal.trim() || undefined,
                    transaction_ref: txRef.trim() || undefined,
                    is_anonymous_transfer: txAnon,
                    is_suspicious_payment: txSusp,
                  });
                  setTxGateway('');
                  setTxIdVal('');
                  setTxRef('');
                  await loadDetail();
                } finally {
                  setTxSaving(false);
                }
              }}
              className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4"
            >
              <select
                value={txMethod}
                onChange={(e) => setTxMethod(e.target.value)}
                className="rounded border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
              >
                <option value="upi">UPI</option>
                <option value="imps_neft_rtgs">IMPS / NEFT / RTGS</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="payment_gateway">Payment Gateway</option>
                <option value="cryptocurrency">Cryptocurrency</option>
                <option value="gift_card">Gift Card</option>
                <option value="qr_code">QR Code</option>
              </select>
              <input
                type="text"
                value={txGateway}
                onChange={(e) => setTxGateway(e.target.value)}
                placeholder="Payment Gateway / Bank"
                className="rounded border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-900"
              />
              <input
                type="text"
                value={txIdVal}
                onChange={(e) => setTxIdVal(e.target.value)}
                placeholder="UPI / Account / Wallet ID"
                className="rounded border border-zinc-300 px-2.5 py-1.5 font-mono text-xs text-zinc-900"
              />
              <input
                type="text"
                value={txRef}
                onChange={(e) => setTxRef(e.target.value)}
                placeholder="UTR / Tx Reference"
                className="rounded border border-zinc-300 px-2.5 py-1.5 font-mono text-xs text-zinc-900"
              />
              <label className="flex items-center gap-1.5 text-xs text-zinc-700">
                <input type="checkbox" checked={txAnon} onChange={(e) => setTxAnon(e.target.checked)} />
                Anonymous Transfer
              </label>
              <label className="flex items-center gap-1.5 text-xs text-zinc-700">
                <input type="checkbox" checked={txSusp} onChange={(e) => setTxSusp(e.target.checked)} />
                Suspicious Payment
              </label>
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  disabled={txSaving || currentUser?.role === 'viewer'}
                  className="rounded-md bg-zinc-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
                >
                  {txSaving ? 'Saving...' : 'Save Transaction Record'}
                </button>
              </div>
            </form>
          </div>

          {!complaint.latest_payment_assessment ? (
            <div className="rounded-lg border border-zinc-200 bg-white p-6">
              <h2 className="text-sm font-semibold text-zinc-900">5. Payment Intelligence</h2>
              <p className="mt-2 text-xs text-zinc-600">
                No payment assessment has been run yet. Click <strong>Run / Refresh Assessment</strong> above to analyse payment modes, identifiers, and red flags.
              </p>
            </div>
          ) : (
            <div className="space-y-5 rounded-lg border border-zinc-200 bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-4">
                <div>
                  <h2 className="text-sm font-semibold text-zinc-900">
                    5. Payment Intelligence &amp; Red-Flag Assessment
                  </h2>
                  <p className="text-xs text-zinc-500">
                    {complaint.latest_payment_assessment.data_availability_note}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded border border-zinc-300 bg-zinc-50 px-2.5 py-1 font-mono text-xs font-semibold text-zinc-900">
                    {complaint.latest_payment_assessment.payment_risk_score !== null
                      ? `Payment Risk: ${complaint.latest_payment_assessment.payment_risk_score}/100`
                      : 'Insufficient Data'}
                  </span>
                  <span className="rounded border border-zinc-200 bg-zinc-100 px-2 py-1 text-xs font-medium uppercase text-zinc-800">
                    {complaint.latest_payment_assessment.risk_level}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2">
                <div className="rounded border border-zinc-200 p-3">
                  <div className="font-semibold text-zinc-800">Detected Payment Modes</div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {complaint.latest_payment_assessment.detected_modes.length === 0 ? (
                      <span className="text-zinc-500">None detected</span>
                    ) : (
                      complaint.latest_payment_assessment.detected_modes.map((m) => (
                        <span key={m} className="rounded bg-zinc-100 px-2 py-0.5 font-mono text-zinc-800">
                          {m}
                        </span>
                      ))
                    )}
                  </div>
                </div>
                <div className="rounded border border-zinc-200 p-3">
                  <div className="font-semibold text-zinc-800">
                    Extracted Payment Identifiers ({complaint.latest_payment_assessment.extracted_identifiers.length})
                  </div>
                  <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-zinc-700">
                    {complaint.latest_payment_assessment.extracted_identifiers.map((idItem) => (
                      <li key={idItem.normalized_value}>
                        [{idItem.sub_type}] {idItem.normalized_value}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {complaint.latest_payment_assessment.red_flags.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
                    Payment Red Flags
                  </div>
                  {complaint.latest_payment_assessment.red_flags.map((rf) => (
                    <div key={rf.rule_code} className="rounded border border-amber-200 bg-amber-50/70 p-3 text-xs">
                      <div className="flex items-center justify-between font-semibold text-amber-950">
                        <span>{rf.title}</span>
                        <span className="font-mono">+{rf.weight} pts ({rf.rule_code})</span>
                      </div>
                      <p className="mt-1 text-amber-900">{rf.explanation}</p>
                      <div className="mt-1 font-mono text-[11px] text-zinc-600">
                        Evidence: {rf.supporting_evidence.join('; ')}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Section 6: Complaint Correlation (Phase 2 Live) */}
      {activeSection === 'correlation' && (
        <div className="rounded-lg border border-zinc-200 bg-white">
          <div className="border-b border-zinc-200 px-5 py-4">
            <h2 className="text-sm font-semibold text-zinc-900">
              6. Shared-Indicator Complaint Correlations ({complaint.correlations.length})
            </h2>
            <p className="mt-0.5 text-xs text-zinc-500">
              Shared indicators are investigative leads only — not proof of a common offender.
            </p>
          </div>
          {complaint.correlations.length === 0 ? (
            <div className="p-6 text-sm text-zinc-500">
              No shared indicators found with other uploaded complaints yet.
            </div>
          ) : (
            <div className="divide-y divide-zinc-100">
              {complaint.correlations.map((cor, idx) => (
                <div
                  key={`${cor.link_kind}-${cor.target_complaint_id ?? cor.target_ack_no}-${idx}`}
                  className="flex flex-col justify-between gap-3 px-5 py-4 sm:flex-row sm:items-center"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Link2 className="h-4 w-4 text-zinc-500" />
                      <span className="font-mono text-xs font-semibold text-zinc-900">
                        {cor.target_ack_no}
                      </span>
                      <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] font-medium text-zinc-700">
                        {cor.link_kind === 'intelligence_record'
                          ? `Intel Lead (${cor.intel_status ?? 'recorded'})`
                          : 'Linked Complaint'}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[11px] font-semibold uppercase ${
                          cor.match_quality === 'exact'
                            ? 'border-rose-200 bg-rose-50 text-rose-800'
                            : 'border-amber-200 bg-amber-50 text-amber-800'
                        }`}
                      >
                        {cor.match_quality} ({cor.match_reason})
                      </span>
                      {cor.target_district && (
                        <span className="text-xs text-zinc-500">
                          {cor.target_district}
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-xs text-zinc-700">
                      <strong>{cor.indicator_type}:</strong>{' '}
                      <span className="font-mono">{cor.shared_indicator}</span>{' '}
                      <span className="text-zinc-500">
                        (Source: {cor.source_field} ↔ {cor.target_field})
                      </span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-zinc-500">
                      {cor.lead_note}
                    </div>
                  </div>
                  {cor.link_kind === 'complaint' && cor.target_complaint_id ? (
                    <Link
                      to={`/complaints/${cor.target_complaint_id}`}
                      className="inline-flex shrink-0 items-center gap-1 rounded border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
                    >
                      Open Linked Case <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="shrink-0 rounded border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-[11px] font-medium text-zinc-600">
                      Intelligence Record Lead
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Section 7: Explainable Risk & Red Flags */}
      {activeSection === 'risk' && (
        <div className="space-y-4">
          {!complaint.latest_risk_assessment ? (
            <div className="rounded-lg border border-zinc-200 bg-white p-6">
              <h2 className="text-sm font-semibold text-zinc-900">
                7. Explainable Preliminary Risk Assessment
              </h2>
              <p className="mt-2 text-xs text-zinc-600">
                Click <strong>Run / Refresh Assessment</strong> above to generate a preliminary explainable risk assessment and fraud category suggestion.
              </p>
            </div>
          ) : (
            <div className="space-y-5 rounded-lg border border-zinc-200 bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 pb-4">
                <div>
                  <h2 className="text-sm font-semibold text-zinc-900">
                    7. Explainable Preliminary Risk &amp; Fraud Category Assessment
                  </h2>
                  <p className="text-xs text-zinc-500">
                    Preliminary only — human verification is mandatory. Config: {complaint.latest_risk_assessment.config_version} •{' '}
                    History runs: {complaint.risk_assessment_history.length}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded border border-zinc-300 bg-zinc-50 px-2.5 py-1 font-mono text-xs font-semibold text-zinc-900">
                    {complaint.latest_risk_assessment.overall_score !== null
                      ? `Overall Score: ${complaint.latest_risk_assessment.overall_score}/100`
                      : 'Insufficient Data'}
                  </span>
                  <span className="rounded border border-zinc-200 bg-zinc-100 px-2 py-1 text-xs font-medium uppercase text-zinc-800">
                    {complaint.latest_risk_assessment.risk_level}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 text-xs lg:grid-cols-2">
                <div className="rounded border border-amber-200 bg-amber-50/40 p-4">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-zinc-900">Preliminary Fraud Category Suggestion</span>
                    <ProvenanceBadge kind="ai_advisory" />
                  </div>
                  <div className="mt-1.5 font-mono text-sm font-semibold text-zinc-900">
                    {complaint.latest_risk_assessment.fraud_type}
                  </div>
                  <p className="mt-1 text-zinc-700">
                    {complaint.latest_risk_assessment.classification_explanation}
                  </p>
                  {complaint.latest_risk_assessment.alternative_categories &&
                    complaint.latest_risk_assessment.alternative_categories.length > 0 && (
                      <div className="mt-1.5 text-[11px] text-zinc-600">
                        Alternatives: {complaint.latest_risk_assessment.alternative_categories.join(', ')}
                      </div>
                    )}
                </div>

                <div className="rounded border border-zinc-200 bg-zinc-50 p-4">
                  <div className="font-semibold text-zinc-900">
                    AI Analysis &amp; Confidence Transparency
                  </div>
                  <p className="mt-1 text-zinc-700">{complaint.latest_risk_assessment.llm_summary}</p>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-zinc-600">
                    <div>Rule Certainty: <strong>{complaint.latest_risk_assessment.rule_certainty}</strong></div>
                    <div>Evidence Completeness: <strong>{Math.round((complaint.latest_risk_assessment.evidence_completeness ?? 0) * 100)}%</strong></div>
                    <div>External Intel: <strong>{complaint.latest_risk_assessment.external_source_confidence}</strong></div>
                    <div>LLM Status: <strong>{complaint.latest_risk_assessment.llm_available ? 'Available' : 'Unavailable'}</strong></div>
                  </div>
                </div>
              </div>

              {complaint.latest_risk_assessment.factor_contributions && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-zinc-600">
                    Individual Factor Contributions
                  </div>
                  {complaint.latest_risk_assessment.factor_contributions.map((fc) => (
                    <div key={fc.factor} className="rounded border border-zinc-200 bg-zinc-50 p-3 text-xs">
                      <div className="flex justify-between font-semibold text-zinc-900">
                        <span>{fc.factor}</span>
                        <span className="font-mono">+{fc.points} / {fc.weight} pts</span>
                      </div>
                      <div className="mt-0.5 text-zinc-600">{fc.rationale}</div>
                    </div>
                  ))}
                </div>
              )}

              {complaint.latest_risk_assessment.missing_information &&
                complaint.latest_risk_assessment.missing_information.length > 0 && (
                  <div className="rounded border border-zinc-200 bg-zinc-50 p-3 text-xs text-zinc-700">
                    <div className="font-semibold text-zinc-900">Missing Information &amp; Limitations</div>
                    <ul className="mt-1 list-disc pl-4">
                      {complaint.latest_risk_assessment.missing_information.map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  </div>
                )}
            </div>
          )}
        </div>
      )}

      {/* Section 8: Officer Verification & Section 79(3)(b) Notice */}
      {activeSection === 'verification' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleSaveVerification}
            className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6"
          >
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
              <h2 className="text-sm font-semibold text-zinc-900">
                8. Mandatory Officer Verification
              </h2>
              {complaint.latest_verification && (
                <ProvenanceBadge kind="officer_verified" />
              )}
            </div>

            {savedBanner && (
              <div className="flex items-center gap-2 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                <span>{savedBanner}</span>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-zinc-700">
                  Review Action
                </label>
                <select
                  value={actionType}
                  onChange={(e) => {
                    const v = e.target.value;
                    setActionType(v);
                    if (v === 'further_examination') setDecision('needs_more_info');
                    else if (v === 'benign_false_positive') {
                      setDecision('false_positive');
                      setSelectedCategory('benign');
                    } else if (v === 'accept_ai' && complaint.latest_risk_assessment?.fraud_type) {
                      setDecision('confirmed_fraud');
                      setSelectedCategory(complaint.latest_risk_assessment.fraud_type as FraudCategoryCode);
                    }
                  }}
                  className="mt-1 w-full rounded-md border border-zinc-300 bg-white px-2.5 py-2 text-xs text-zinc-900"
                >
                  <option value="accept_ai">Accept Suggested Classification</option>
                  <option value="modify_classification">Modify Classification</option>
                  <option value="reject_classification">Reject Classification</option>
                  <option value="further_examination">Mark for Further Examination</option>
                  <option value="benign_false_positive">Mark Benign / False Positive</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">
                  Verification Decision
                </label>
                <select
                  value={decision}
                  onChange={(e) =>
                    setDecision(
                      e.target.value as
                        | 'confirmed_fraud'
                        | 'suspicious_monitor'
                        | 'false_positive'
                        | 'needs_more_info'
                    )
                  }
                  className="mt-1 w-full rounded-md border border-zinc-300 bg-white px-2.5 py-2 text-xs text-zinc-900"
                >
                  <option value="confirmed_fraud">Confirmed Fraud</option>
                  <option value="suspicious_monitor">Suspicious — Monitor</option>
                  <option value="needs_more_info">Further Examination</option>
                  <option value="false_positive">Benign / False Positive</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-700">
                Final Fraud Classification Category
              </label>
              <select
                value={selectedCategory}
                onChange={(e) =>
                  setSelectedCategory(e.target.value as FraudCategoryCode)
                }
                className="mt-1 w-full rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900"
              >
                {FRAUD_CATEGORIES.map((cat) => (
                  <option key={cat.code} value={cat.code}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Individual Red Flag Confirmation/Rejection */}
            {complaint.latest_payment_assessment &&
              complaint.latest_payment_assessment.red_flags.length > 0 && (
                <div className="space-y-1.5 rounded border border-zinc-200 bg-zinc-50 p-3 text-xs">
                  <div className="font-semibold text-zinc-800">Confirm / Reject Individual Red Flags</div>
                  {complaint.latest_payment_assessment.red_flags.map((rf) => {
                    const isConf = confirmedFlags.includes(rf.rule_code);
                    const isRej = rejectedFlags.includes(rf.rule_code);
                    return (
                      <div key={rf.rule_code} className="flex items-center justify-between gap-2 py-1">
                        <span className="text-zinc-700">{rf.title}</span>
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmedFlags((p) => Array.from(new Set([...p, rf.rule_code])));
                              setRejectedFlags((p) => p.filter((x) => x !== rf.rule_code));
                            }}
                            className={`rounded border px-2 py-0.5 text-[11px] ${
                              isConf ? 'border-emerald-600 bg-emerald-600 text-white' : 'border-zinc-300 bg-white text-zinc-700'
                            }`}
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setRejectedFlags((p) => Array.from(new Set([...p, rf.rule_code])));
                              setConfirmedFlags((p) => p.filter((x) => x !== rf.rule_code));
                            }}
                            className={`rounded border px-2 py-0.5 text-[11px] ${
                              isRej ? 'border-rose-600 bg-rose-600 text-white' : 'border-zinc-300 bg-white text-zinc-700'
                            }`}
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-zinc-700">
                  Reason for Accept / Modify / Reject
                </label>
                <input
                  type="text"
                  value={decisionReason}
                  onChange={(e) => setDecisionReason(e.target.value)}
                  placeholder="Basis for officer decision..."
                  className="mt-1 w-full rounded-md border border-zinc-300 px-3 py-1.5 text-xs text-zinc-900"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-700">
                  Recommended Next Action
                </label>
                <input
                  type="text"
                  value={recommendedAction}
                  onChange={(e) => setRecommendedAction(e.target.value)}
                  placeholder="e.g. Draft Sec 79(3)(b) / Monitor"
                  className="mt-1 w-full rounded-md border border-zinc-300 px-3 py-1.5 text-xs text-zinc-900"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-700">
                Reviewer Remarks
              </label>
              <textarea
                rows={3}
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="Enter verification rationale, evidence observations, or follow-up instructions..."
                className="mt-1 w-full rounded-md border border-zinc-300 p-3 text-sm text-zinc-900"
              />
            </div>

            <button
              type="submit"
              disabled={submitting || currentUser?.role === 'viewer'}
              className="w-full rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-400"
            >
              {submitting ? 'Saving...' : 'Record Officer Verification Decision'}
            </button>

            {complaint.verifications.length > 0 && (
              <div className="border-t border-zinc-100 pt-3 text-xs">
                <div className="font-semibold text-zinc-700">
                  Verification Decision History ({complaint.verifications.length})
                </div>
                <ul className="mt-1.5 space-y-1 text-zinc-600">
                  {complaint.verifications.map((v) => (
                    <li key={v.id}>
                      {new Date(v.decided_at).toLocaleString()} — <strong>{v.decision}</strong> ({v.final_category}) by {v.officer_name}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </form>

          {/* Section 79(3)(b) Draft Notice Builder */}
          <div className="space-y-4 rounded-lg border border-zinc-200 bg-white p-6">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3">
              <h2 className="text-sm font-semibold text-zinc-900">
                Section 79(3)(b) Draft Notice
              </h2>
              <span className="text-[11px] text-zinc-500">
                Requires officer verification • Never auto-issued
              </span>
            </div>

            {noticeError && (
              <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {noticeError}
              </div>
            )}

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <select
                value={recipientType}
                onChange={(e) => setRecipientType(e.target.value)}
                className="rounded border border-zinc-300 bg-white px-2 py-1.5 text-xs text-zinc-900"
              >
                <option value="domain_registrar">Domain Registrar</option>
                <option value="hosting_provider">Hosting Provider</option>
                <option value="intermediary_isp">Intermediary / ISP</option>
                <option value="social_platform">Social Platform</option>
                <option value="payment_aggregator">Payment Aggregator</option>
              </select>
              <input
                type="text"
                value={recipientName}
                onChange={(e) => setRecipientName(e.target.value)}
                placeholder="Intermediary / Grievance Officer"
                className="rounded border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-900"
              />
              <input
                type="text"
                value={complianceDeadline}
                onChange={(e) => setComplianceDeadline(e.target.value)}
                placeholder="Deadline (optional)"
                className="rounded border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-900"
              />
            </div>

            <button
              type="button"
              disabled={noticeBusy || !complaint.latest_verification || currentUser?.role === 'viewer'}
              onClick={async () => {
                setNoticeBusy(true);
                setNoticeError(null);
                try {
                  const targets = complaint.indicators
                    .filter((i) => i.indicator_type === 'url' || i.indicator_type === 'domain')
                    .map((i) => i.normalized_value);
                  const created = await apiClient.createNoticeDraft(complaint.id, {
                    recipient_type: recipientType,
                    recipient_name: recipientName,
                    target_indicators: targets,
                    compliance_deadline: complianceDeadline || undefined,
                    custom_text: editedNoticeText.trim() || undefined,
                  });
                  setEditedNoticeText(created.draft_text);
                  await loadDetail();
                } catch (err) {
                  setNoticeError(err instanceof Error ? err.message : 'Failed to draft notice.');
                } finally {
                  setNoticeBusy(false);
                }
              }}
              className="rounded-md bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
            >
              {noticeBusy
                ? 'Generating Draft...'
                : complaint.notices.length > 0
                  ? 'Save New Draft Version'
                  : 'Generate Section 79(3)(b) Draft'}
            </button>

            {complaint.notices.length > 0 && (
              <div className="space-y-3 border-t border-zinc-100 pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-zinc-900">
                    Latest: v{complaint.notices[0].version_number} ({complaint.notices[0].status})
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => apiClient.downloadNotice(complaint.notices[0].id, 'pdf')}
                      className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
                    >
                      Download PDF
                    </button>
                    <button
                      type="button"
                      onClick={() => apiClient.downloadNotice(complaint.notices[0].id, 'docx')}
                      className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
                    >
                      Download DOCX
                    </button>
                    {complaint.notices[0].status !== 'officer_approved' && (
                      <button
                        type="button"
                        disabled={currentUser?.role === 'viewer'}
                        onClick={async () => {
                          await apiClient.approveNotice(complaint.notices[0].id);
                          await loadDetail();
                        }}
                        className="rounded bg-emerald-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-800"
                      >
                        Approve Notice
                      </button>
                    )}
                  </div>
                </div>
                <textarea
                  rows={8}
                  value={editedNoticeText || complaint.notices[0].draft_text}
                  onChange={(e) => setEditedNoticeText(e.target.value)}
                  className="w-full rounded border border-zinc-300 bg-zinc-50 p-3 font-mono text-[11px] text-zinc-800"
                />
                <div className="text-[11px] text-zinc-500">
                  Total versions preserved: {complaint.notices.length}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
