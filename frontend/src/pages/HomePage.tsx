import React, { useEffect, useMemo, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { Plus, Search, AlertTriangle, ArrowRight, FileText, Download, X } from 'lucide-react';
import {
  apiClient,
  type BackendDashboardSummary,
  type BackendSection79Notice,
} from '../api/client';
import { useAppState } from '../context/AppStateContext';
import { NoticePreviewCard } from '../components/NoticePreviewCard';

function riskBadgeClass(level?: string | null): string {
  const l = (level || '').toLowerCase();
  if (l === 'critical') return 'bg-red-100 text-red-800 border-red-200';
  if (l === 'high') return 'bg-orange-100 text-orange-800 border-orange-200';
  if (l === 'medium') return 'bg-amber-100 text-amber-800 border-amber-200';
  if (l === 'low') return 'bg-emerald-100 text-emerald-800 border-emerald-200';
  return 'bg-stone-100 text-[#5c6370] border-[#e5dec9]';
}

function stageLabel(
  processingStatus: string,
  adminStatus?: string | null
): { label: string; cls: string } {
  if (adminStatus === 'sent_back') {
    return { label: 'Sent back by Admin', cls: 'bg-red-50 text-red-700 border-red-200' };
  }
  if (adminStatus === 'waiting_for_admin') {
    return { label: 'Waiting for Admin', cls: 'bg-amber-50 text-amber-800 border-amber-200' };
  }
  if (adminStatus === 'approved' || processingStatus === 'verified') {
    return { label: 'Approved', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200' };
  }
  if (processingStatus === 'closed') {
    return { label: 'Closed', cls: 'bg-stone-100 text-[#5c6370] border-[#e5dec9]' };
  }
  if (processingStatus === 'processing') {
    return { label: 'In progress', cls: 'bg-stone-100 text-[#111827] border-[#e5dec9]' };
  }
  return { label: 'To check', cls: 'bg-orange-50 text-[#ea580c] border-orange-200' };
}

function formatInr(val: number | null): string {
  if (val === null || val === undefined) return '—';
  return `₹${val.toLocaleString('en-IN')}`;
}

export const HomePage: React.FC = () => {
  const { currentUser, complaints } = useAppState();
  const navigate = useNavigate();

  const [dash, setDash] = useState<BackendDashboardSummary | null>(null);
  const [dashError, setDashError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('all');
  const [stageFilter, setStageFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [noticeModal, setNoticeModal] = useState<{
    ackNo: string;
    notice: BackendSection79Notice;
  } | null>(null);
  const [noticeLoadingId, setNoticeLoadingId] = useState<string | null>(null);

  const openNoticePreview = async (complaintId: string, ackNo: string) => {
    setNoticeLoadingId(complaintId);
    try {
      const detail = await apiClient.getComplaintDetail(complaintId);
      if (detail.notices.length > 0) {
        setNoticeModal({ ackNo, notice: detail.notices[0] });
      }
    } catch (err) {
      setDashError(err instanceof Error ? err.message : 'Unable to load notice.');
    } finally {
      setNoticeLoadingId(null);
    }
  };

  useEffect(() => {
    let active = true;
    apiClient
      .getDashboard()
      .then((d) => {
        if (active) setDash(d);
      })
      .catch((err) => {
        if (active) setDashError(err instanceof Error ? err.message : 'Failed to load dashboard');
      });
    return () => {
      active = false;
    };
  }, [complaints.length]);

  const fraudTypes = useMemo(() => {
    const set = new Set<string>();
    complaints.forEach((c) => {
      const t = c.fraud_type || c.reported_category;
      if (t) set.add(t);
    });
    return Array.from(set).sort();
  }, [complaints]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return complaints.filter((c) => {
      if (q) {
        const hay = `${c.ncrp_ack_no} ${c.primary_indicator || ''} ${c.reported_category || ''} ${c.fraud_type || ''} ${c.state_district || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (riskFilter !== 'all') {
        const lvl = (c.risk_level || 'unscored').toLowerCase();
        if (lvl !== riskFilter) return false;
      }
      if (stageFilter !== 'all') {
        const st = stageLabel(c.processing_status, c.admin_review_status).label;
        if (st.toLowerCase() !== stageFilter) return false;
      }
      if (typeFilter !== 'all') {
        const t = c.fraud_type || c.reported_category || '';
        if (t !== typeFilter) return false;
      }
      return true;
    });
  }, [complaints, search, riskFilter, stageFilter, typeFilter]);

  if (currentUser?.role === 'admin') {
    return <Navigate to="/admin/approvals" replace />;
  }

  const summaryCards = [
    { label: 'New complaints today', value: dash?.new_complaints_today ?? 0, tone: 'text-[#111827]' },
    { label: 'Websites and IDs found', value: dash?.websites_and_ids_found ?? 0, tone: 'text-[#111827]' },
    { label: 'Cases to check', value: dash?.cases_to_check ?? 0, tone: 'text-[#ea580c]' },
    { label: 'Sent back by Admin', value: dash?.sent_back_by_admin ?? 0, tone: 'text-red-700' },
    { label: 'Waiting for Admin', value: dash?.waiting_for_admin ?? 0, tone: 'text-amber-700' },
    { label: 'Website changes', value: dash?.website_changes ?? 0, tone: 'text-[#111827]' },
  ];

  return (
    <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">
            What needs your attention today
          </h1>
          <p className="text-xs text-[#5c6370] mt-1">
            Daily NCRP intake, extracted digital indicators, and cases awaiting verification.
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate('/upload')}
          className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded transition-colors self-start"
        >
          <Plus className="w-4 h-4 text-[#ea580c]" />
          <span>Upload today&apos;s NCRP file</span>
        </button>
      </div>

      {dashError && (
        <div className="px-4 py-2.5 text-xs text-red-800 bg-red-50 border border-red-200 rounded">
          {dashError}
        </div>
      )}

      {/* 6 Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {summaryCards.map((card) => (
          <div
            key={card.label}
            className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4"
          >
            <div className="text-[11px] font-medium text-[#5c6370]">{card.label}</div>
            <div className={`mt-1.5 text-2xl font-semibold ${card.tone}`}>{card.value}</div>
          </div>
        ))}
      </div>

      {/* 3 Breakdown Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* A. Open cases by risk */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
            Open cases by risk
          </h2>
          <div className="grid grid-cols-2 gap-2.5">
            {(['Critical', 'High', 'Medium', 'Low'] as const).map((lvl) => (
              <div
                key={lvl}
                className="flex items-center justify-between px-3 py-2 bg-white border border-[#e5dec9] rounded"
              >
                <span className="text-xs font-medium text-[#111827]">{lvl}</span>
                <span className={`text-xs font-semibold px-2 py-0.5 rounded border ${riskBadgeClass(lvl)}`}>
                  {dash?.open_cases_by_risk?.[lvl] ?? 0}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* B. Today's complaints by type */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
            Complaints by type
          </h2>
          {dash?.today_by_type && dash.today_by_type.length > 0 ? (
            <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
              {dash.today_by_type.map((row) => (
                <div key={row.category} className="flex items-center justify-between text-xs">
                  <span className="text-[#111827] truncate pr-2">{row.category}</span>
                  <span className="font-semibold text-[#111827] bg-white border border-[#e5dec9] px-2 py-0.5 rounded">
                    {row.count}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#5c6370]">No complaints uploaded yet.</p>
          )}
        </div>

        {/* C. Items found */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
            Items found
          </h2>
          <div className="grid grid-cols-2 gap-2.5">
            {[
              { label: 'Phone numbers', key: 'phone_numbers' },
              { label: 'Websites', key: 'websites' },
              { label: 'Payment IDs', key: 'payment_ids' },
              { label: 'Social handles', key: 'social_handles' },
            ].map((item) => (
              <div
                key={item.key}
                className="px-3 py-2 bg-white border border-[#e5dec9] rounded flex items-center justify-between"
              >
                <span className="text-xs text-[#5c6370]">{item.label}</span>
                <span className="text-sm font-semibold text-[#111827]">
                  {dash?.items_found_breakdown?.[item.key] ?? 0}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* D. Searchable Investigation Table */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md">
        <div className="p-4 border-b border-[#e5dec9] flex flex-col lg:flex-row lg:items-center gap-3 justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-[#5c6370] absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search complaint ID, website, UPI, district..."
              className="w-full pl-9 pr-3 py-1.5 text-sm bg-white border border-[#e5dec9] rounded focus:outline-none focus:border-[#111827]"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs bg-white border border-[#e5dec9] rounded"
            >
              <option value="all">All risks</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
              <option value="unscored">Not scored</option>
            </select>
            <select
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs bg-white border border-[#e5dec9] rounded"
            >
              <option value="all">All stages</option>
              <option value="to check">To check</option>
              <option value="in progress">In progress</option>
              <option value="sent back by admin">Sent back by Admin</option>
              <option value="waiting for admin">Waiting for Admin</option>
              <option value="approved">Approved</option>
            </select>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs bg-white border border-[#e5dec9] rounded max-w-[180px]"
            >
              <option value="all">All fraud types</option>
              {fraudTypes.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] text-[11px] uppercase tracking-wider text-[#5c6370] bg-[#f5efe6]/60">
                <th className="py-2.5 px-4 font-medium">Risk</th>
                <th className="py-2.5 px-4 font-medium">Website / ID</th>
                <th className="py-2.5 px-4 font-medium">Looks like</th>
                <th className="py-2.5 px-4 font-medium">Seen before?</th>
                <th className="py-2.5 px-4 font-medium">Money lost</th>
                <th className="py-2.5 px-4 font-medium">Stage</th>
                <th className="py-2.5 px-4 font-medium text-right">Do this</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9] text-sm">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-[#5c6370]">
                    No complaints match the current filters. Upload an NCRP CSV/XLSX file to begin.
                  </td>
                </tr>
              ) : (
                filtered.map((c) => {
                  const st = stageLabel(c.processing_status, c.admin_review_status);
                  return (
                    <tr key={c.id} className="hover:bg-[#f5efe6]/40 transition-colors">
                      <td className="py-2.5 px-4">
                        <span
                          className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded border ${riskBadgeClass(
                            c.risk_level
                          )}`}
                        >
                          {c.risk_level ? `${c.risk_level}${c.overall_score != null ? ` (${Math.round(c.overall_score)})` : ''}` : 'Not scored'}
                        </span>
                      </td>
                      <td className="py-2.5 px-4">
                        <div className="font-medium text-[#111827] text-xs font-mono">
                          {c.primary_indicator || c.ncrp_ack_no}
                        </div>
                        <div className="text-[11px] text-[#5c6370]">
                          {c.ncrp_ack_no} {c.state_district ? `· ${c.state_district}` : ''}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-xs text-[#5c6370]">
                        {c.fraud_type || c.reported_category || '—'}
                      </td>
                      <td className="py-2.5 px-4 text-xs">
                        {c.seen_before ? (
                          <span className="text-amber-800 font-medium">
                            Yes ({c.correlation_count})
                          </span>
                        ) : (
                          <span className="text-[#5c6370]">No</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 text-xs font-medium text-[#111827]">
                        {formatInr(c.amount_lost_inr)}
                      </td>
                      <td className="py-2.5 px-4">
                        <span className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded border ${st.cls}`}>
                          {st.label}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-right space-x-2">
                        {c.notice_count != null && c.notice_count > 0 && (
                          <button
                            type="button"
                            disabled={noticeLoadingId === c.id}
                            onClick={() => openNoticePreview(c.id, c.ncrp_ack_no)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-[#111827] bg-white border border-[#e5dec9] hover:bg-[#f5efe6] rounded transition-colors"
                          >
                            <FileText className="w-3 h-3 text-[#ea580c]" />
                            <span>{noticeLoadingId === c.id ? '...' : 'View Notice'}</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => navigate(`/complaints/${c.id}`)}
                          className="inline-flex items-center gap-1 px-3 py-1 text-xs font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded transition-colors"
                        >
                          <span>Open case</span>
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bottom 2 Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* E. Latest alerts */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370]">
              Latest alerts
            </h2>
            <button
              type="button"
              onClick={() => navigate('/watch-list')}
              className="text-xs font-medium text-[#ea580c] hover:underline"
            >
              View watch list
            </button>
          </div>
          {dash?.latest_alerts && dash.latest_alerts.length > 0 ? (
            <div className="space-y-2">
              {dash.latest_alerts.map((al) => (
                <div
                  key={al.id}
                  className="flex items-start gap-2.5 p-2.5 bg-white border border-[#e5dec9] rounded text-xs"
                >
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-[#111827]">{al.alert_type}</div>
                    <div className="text-[#5c6370] truncate">
                      {al.previous_value || '—'} → {al.current_value || '—'}
                    </div>
                  </div>
                  <span className="text-[11px] px-1.5 py-0.5 rounded bg-stone-100 text-[#5c6370]">
                    {al.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#5c6370]">No active monitoring alerts.</p>
          )}
        </div>

        {/* F. Repeated across complaints */}
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5c6370] mb-3">
            Repeated across complaints
          </h2>
          {dash?.repeated_across_complaints && dash.repeated_across_complaints.length > 0 ? (
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#e5dec9] text-[#5c6370]">
                  <th className="py-1.5 font-medium">Item</th>
                  <th className="py-1.5 font-medium">Value</th>
                  <th className="py-1.5 font-medium text-right">Seen in</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e5dec9]">
                {dash.repeated_across_complaints.map((r, idx) => (
                  <tr key={`${r.value}-${idx}`}>
                    <td className="py-2 text-[#5c6370] uppercase text-[11px]">{r.item}</td>
                    <td className="py-2 font-mono text-[#111827] truncate max-w-[240px]">{r.value}</td>
                    <td className="py-2 text-right font-semibold text-[#111827]">
                      {r.seen_in} cases
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-xs text-[#5c6370]">
              No repeated indicators detected across uploaded complaints yet.
            </p>
          )}
        </div>
      </div>

      {/* Inspector View Notice Modal */}
      {noticeModal && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md max-w-3xl w-full max-h-[90vh] flex flex-col">
            <div className="px-5 py-3.5 border-b border-[#e5dec9] flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-[#111827]">
                  Section 79(3)(b) Notice — <span className="font-mono">{noticeModal.ackNo}</span>
                </h3>
                <p className="text-xs text-[#5c6370]">
                  Ref. No.: {noticeModal.ackNo} (v{noticeModal.notice.version_number}) · Generated:{' '}
                  {new Date(noticeModal.notice.created_at).toLocaleString()} · Status:{' '}
                  <strong>
                    {noticeModal.notice.status === 'officer_approved'
                      ? 'Approved'
                      : noticeModal.notice.status === 'under_review'
                      ? 'Under Review'
                      : 'Draft'}
                  </strong>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setNoticeModal(null)}
                className="p-1 text-[#5c6370] hover:text-[#111827]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto flex-1">
              <NoticePreviewCard notice={noticeModal.notice} />
            </div>
            <div className="px-5 py-3 border-t border-[#e5dec9] flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => apiClient.downloadNotice(noticeModal.notice.id, 'docx')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download DOCX</span>
              </button>
              <button
                type="button"
                onClick={() => apiClient.downloadNotice(noticeModal.notice.id, 'pdf')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white border border-[#e5dec9] text-[#111827] rounded"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download PDF</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
