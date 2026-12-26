import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Download, History } from 'lucide-react';
import { apiClient, type BackendComplaintDetail } from '../api/client';

export const FullCaseReportPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [detail, setDetail] = useState<BackendComplaintDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let active = true;
    apiClient
      .getComplaintDetail(id)
      .then((d) => {
        if (active) setDetail(d);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load case record.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id]);

  const handleExport = async (fmt: 'pdf' | 'docx' | 'xlsx' | 'csv') => {
    if (!detail) return;
    setExporting(fmt);
    setError(null);
    try {
      const rep = await apiClient.createReport({
        complaint_ids: [detail.id],
        report_format: fmt,
        report_type: 'single_complaint',
        title: `Case Record ${detail.ncrp_ack_no}`,
      });
      await apiClient.downloadReport(rep.id, fmt);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    } finally {
      setExporting(null);
    }
  };

  if (loading) {
    return <div className="p-8 text-sm text-[#5c6370]">Loading full case record...</div>;
  }

  if (error && !detail) {
    return (
      <div className="p-8 max-w-2xl mx-auto">
        <div className="bg-red-50 border border-red-200 rounded p-4 text-xs text-red-800">{error}</div>
      </div>
    );
  }

  if (!detail) return null;

  const insp = detail.website_inspections[0] || null;
  const dom = detail.domain_intel[0] || null;
  const pay = detail.latest_payment_assessment;
  const risk = detail.latest_risk_assessment;
  const ver = detail.latest_verification;
  const bl = detail.blacklist_lookups[0] || null;

  const fields: { label: string; value: string }[] = [
    { label: '1. Complaint ID', value: detail.ncrp_ack_no },
    { label: '2. URL', value: insp?.original_url || detail.indicators.find((i) => i.indicator_type === 'url')?.raw_value || 'Unavailable' },
    { label: '3. Final URL', value: insp?.final_url || 'Not Inspected' },
    { label: '4. Domain', value: dom?.domain_name || detail.indicators.find((i) => i.indicator_type === 'domain')?.normalized_value || 'Unavailable' },
    { label: '5. Website Type', value: risk?.fraud_type || detail.reported_category || 'Unknown' },
    { label: '6. Fraud Type', value: ver?.final_category || risk?.fraud_type || 'Pending Verification' },
    { label: '7. Blacklist Status', value: bl?.outcome || 'Not Checked' },
    { label: '8. Blacklist Source', value: bl?.source_name || 'Unavailable' },
    { label: '9. Domain Age', value: dom?.domain_age_days != null ? `${dom.domain_age_days} days` : 'Unknown' },
    { label: '10. Hosting / IP', value: dom?.hosting_ip ? `${dom.hosting_ip}${dom.hosting_provider ? ` (${dom.hosting_provider})` : ''}` : 'Unknown' },
    { label: '11. Payment Mode', value: pay?.detected_modes.join(', ') || 'Unknown' },
    { label: '12. Payment Gateway', value: 'See payment proof' },
    { label: '13. Anonymous Transfer', value: pay?.red_flags.some((r) => r.rule_code.includes('ANON')) ? 'Yes' : 'Unknown' },
    { label: '14. Suspicious Payment', value: pay?.red_flags.length ? `Yes (${pay.red_flags.length} flags)` : 'No / Not Assessed' },
    { label: '15. Payment Red Flags', value: pay?.red_flags.map((r) => r.title).join('; ') || 'None' },
    { label: '16. Website Red Flags', value: insp?.suspicious_claims.join('; ') || 'None' },
    { label: '17. Red-Flag Percentage', value: risk?.overall_score != null ? `${Math.round(risk.overall_score)}%` : 'Not Scored' },
    { label: '18. Risk Level', value: risk?.risk_level || 'Insufficient Data' },
    { label: '19. AI Confidence', value: risk?.llm_reported_confidence != null ? `${Math.round(risk.llm_reported_confidence * 100)}%` : 'LLM Not Configured' },
    { label: '20. Evidence Available', value: insp?.screenshot_evidence_id ? 'Screenshot + NCRP File' : 'NCRP File' },
    { label: '21. Human Verification', value: ver ? `${ver.decision} (${ver.officer_name})` : 'Pending Officer Review' },
    { label: '22. Reviewer Remarks', value: ver?.remarks || '—' },
    { label: '23. Action Recommended', value: ver?.recommended_action || '—' },
    { label: '24. Date / Time', value: new Date(detail.updated_at).toLocaleString() },
  ];

  return (
    <div className="p-6 lg:p-8 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={() => navigate(`/complaints/${detail.id}`)}
            className="inline-flex items-center gap-1.5 text-xs text-[#5c6370] hover:text-[#111827] mb-1.5"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to case</span>
          </button>
          <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">
            Full case record — <span className="font-mono">{detail.ncrp_ack_no}</span>
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(['pdf', 'docx', 'xlsx', 'csv'] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              disabled={exporting === fmt}
              onClick={() => handleExport(fmt)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] hover:bg-[#1f2937] text-white rounded uppercase disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{exporting === fmt ? '...' : fmt}</span>
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded px-4 py-2.5 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* 24-Field Consolidated Record */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md overflow-hidden">
        <div className="px-5 py-3 border-b border-[#e5dec9] bg-[#f5efe6]/60 text-xs font-semibold uppercase tracking-wider text-[#5c6370]">
          24-Field Consolidated Investigation Record
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:gap-px bg-[#e5dec9]">
          {fields.map((f) => (
            <div key={f.label} className="bg-white p-3.5">
              <div className="text-[11px] font-medium text-[#5c6370]">{f.label}</div>
              <div className="text-xs font-medium text-[#111827] mt-1 break-words">{f.value}</div>
            </div>
          ))}
        </div>
      </div>

      {/* History of this case */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
        <h2 className="text-sm font-semibold text-[#111827] flex items-center gap-2">
          <History className="w-4 h-4 text-[#ea580c]" />
          <span>History of this case</span>
        </h2>
        {detail.case_history && detail.case_history.length > 0 ? (
          <div className="divide-y divide-[#e5dec9] border border-[#e5dec9] rounded bg-white text-xs">
            {detail.case_history.map((h) => (
              <div key={h.id} className="px-3.5 py-2.5 flex items-center justify-between gap-3">
                <div>
                  <span className="font-medium text-[#111827]">{h.action.replace(/_/g, ' ')}</span>
                  <span className="text-[#5c6370]"> · by {h.actor_name}</span>
                </div>
                <span className="text-[11px] text-[#5c6370]">
                  {new Date(h.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-[#5c6370]">No audit history recorded for this case yet.</p>
        )}
      </div>
    </div>
  );
};
