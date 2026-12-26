import React, { useCallback, useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { CheckCircle2, RotateCcw, Download, FileText, ExternalLink } from 'lucide-react';
import {
  apiClient,
  type BackendComplaintDetail,
  type BackendComplaintSummary,
} from '../api/client';
import { useAppState } from '../context/AppStateContext';

export const AdminApprovalsPage: React.FC = () => {
  const { currentUser, complaints, refreshAll } = useAppState();
  const navigate = useNavigate();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<BackendComplaintDetail | null>(null);
  const [noticeText, setNoticeText] = useState('');
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [queueFilter, setQueueFilter] = useState<'waiting' | 'all'>('waiting');

  const waitingCases = complaints.filter((c) =>
    queueFilter === 'waiting'
      ? c.admin_review_status === 'waiting_for_admin'
      : Boolean(c.admin_review_status)
  );

  const loadSelected = useCallback(async (id: string) => {
    setError(null);
    try {
      const d = await apiClient.getComplaintDetail(id);
      setDetail(d);
      setNoticeText(d.notices[0]?.draft_text || '');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load case.');
    }
  }, []);

  const effectiveSelectedId = selectedId || waitingCases[0]?.id || null;

  useEffect(() => {
    if (!effectiveSelectedId) return;
    let active = true;
    apiClient
      .getComplaintDetail(effectiveSelectedId)
      .then((d) => {
        if (!active) return;
        setDetail(d);
        setNoticeText(d.notices[0]?.draft_text || '');
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Failed to load case.');
      });
    return () => {
      active = false;
    };
  }, [effectiveSelectedId]);

  if (currentUser?.role !== 'admin') {
    return <Navigate to="/" replace />;
  }

  const handleSelect = (c: BackendComplaintSummary) => {
    setSelectedId(c.id);
    setBanner(null);
    setComment('');
    loadSelected(c.id);
  };

  const handleSaveNoticeEdit = async () => {
    if (!detail || !noticeText.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const latest = detail.notices[0];
      await apiClient.createNoticeDraft(detail.id, {
        recipient_type: latest?.recipient_type || 'domain_registrar',
        recipient_name: latest?.recipient_name || '',
        target_indicators:
          latest?.target_indicators || detail.indicators.map((i) => i.normalized_value).slice(0, 5),
        compliance_deadline: latest?.compliance_deadline || '48 hours',
        custom_text: noticeText,
      });
      await loadSelected(detail.id);
      setBanner('Notice draft updated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save notice edit.');
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (decision: 'approve_release' | 'send_back') => {
    if (!detail) return;
    if (decision === 'send_back' && !comment.trim()) {
      setError('A comment is required when sending a case back to the investigator.');
      return;
    }
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      await apiClient.submitAdminDecision(detail.id, {
        decision,
        comment: comment.trim() || undefined,
      });
      await refreshAll();
      await loadSelected(detail.id);
      setBanner(
        decision === 'approve_release'
          ? 'Case approved and Section 79(3)(b) notice released.'
          : 'Case sent back to Investigator with your comment.'
      );
      setComment('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Admin decision failed.');
    } finally {
      setBusy(false);
    }
  };

  const latestNotice = detail?.notices[0] || null;

  return (
    <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">Approvals</h1>
          <p className="text-xs text-[#5c6370] mt-1">
            Review cases submitted by investigators, edit draft Section 79(3)(b) notices, and approve or send back.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setQueueFilter('waiting')}
            className={`px-3 py-1.5 rounded border ${
              queueFilter === 'waiting'
                ? 'bg-[#111827] text-white border-[#111827]'
                : 'bg-white border-[#e5dec9] text-[#111827]'
            }`}
          >
            Waiting for Approval
          </button>
          <button
            type="button"
            onClick={() => setQueueFilter('all')}
            className={`px-3 py-1.5 rounded border ${
              queueFilter === 'all'
                ? 'bg-[#111827] text-white border-[#111827]'
                : 'bg-white border-[#e5dec9] text-[#111827]'
            }`}
          >
            All reviewed
          </button>
        </div>
      </div>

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

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Queue */}
        <div className="lg:col-span-4 bg-[#fcfaf5] border border-[#e5dec9] rounded-md overflow-hidden self-start">
          <div className="px-4 py-3 border-b border-[#e5dec9] text-xs font-semibold uppercase tracking-wider text-[#5c6370]">
            Waiting for Approval ({waitingCases.length})
          </div>
          <div className="divide-y divide-[#e5dec9] bg-white max-h-[620px] overflow-y-auto">
            {waitingCases.length === 0 ? (
              <div className="p-6 text-center text-xs text-[#5c6370]">
                No cases currently waiting for Admin approval.
              </div>
            ) : (
              waitingCases.map((c) => {
                const active = effectiveSelectedId === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => handleSelect(c)}
                    className={`w-full text-left p-3.5 transition-colors border-l-2 ${
                      active
                        ? 'bg-[#f5efe6] border-[#ea580c]'
                        : 'border-transparent hover:bg-[#f5efe6]/40'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-[#111827]">
                        {c.ncrp_ack_no}
                      </span>
                      <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9]">
                        {c.risk_level || 'Unscored'}
                      </span>
                    </div>
                    <div className="text-xs text-[#5c6370] mt-1 truncate">
                      {c.primary_indicator || c.reported_category || '—'}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right Review Detail */}
        <div className="lg:col-span-8 space-y-5">
          {!detail ? (
            <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-8 text-center text-xs text-[#5c6370]">
              Select a case from the queue to review its evidence and draft notice.
            </div>
          ) : (
            <>
              {/* Evidence Card */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[#111827]">
                      Evidence — <span className="font-mono">{detail.ncrp_ack_no}</span>
                    </h2>
                    <p className="text-xs text-[#5c6370]">
                      Investigator: {detail.latest_verification?.officer_name || '—'} · Classification:{' '}
                      <strong>{detail.latest_verification?.final_category || detail.latest_risk_assessment?.fraud_type || '—'}</strong>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => navigate(`/complaints/${detail.id}`)}
                      className="inline-flex items-center gap-1 text-xs px-2.5 py-1 border border-[#e5dec9] bg-white rounded hover:bg-[#f5efe6]"
                    >
                      <ExternalLink className="w-3 h-3" />
                      <span>Open case</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => navigate(`/complaints/${detail.id}/record`)}
                      className="inline-flex items-center gap-1 text-xs px-2.5 py-1 border border-[#e5dec9] bg-white rounded hover:bg-[#f5efe6]"
                    >
                      <FileText className="w-3 h-3" />
                      <span>24-field record</span>
                    </button>
                  </div>
                </div>

                {detail.latest_verification && (
                  <div className="bg-white border border-[#e5dec9] rounded p-3 text-xs space-y-1">
                    <div>
                      <span className="text-[#5c6370]">Investigator remarks: </span>
                      <span className="text-[#111827]">{detail.latest_verification.remarks}</span>
                    </div>
                    {detail.latest_verification.recommended_action && (
                      <div>
                        <span className="text-[#5c6370]">Recommended action: </span>
                        <span className="text-[#111827]">
                          {detail.latest_verification.recommended_action}
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Draft Section 79(3)(b) Notice */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-[#111827]">
                      Draft Section 79(3)(b) notice
                    </h2>
                    <p className="text-xs text-[#5c6370]">
                      {latestNotice
                        ? `Version ${latestNotice.version_number} · Status: ${
                            latestNotice.status === 'officer_approved' ? 'Approved' : 'DRAFT'
                          }`
                        : 'No draft created yet by investigator.'}
                    </p>
                  </div>
                  {latestNotice && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => apiClient.downloadNotice(latestNotice.id, 'pdf')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-xs border border-[#e5dec9] bg-white rounded"
                      >
                        <Download className="w-3 h-3" />
                        <span>PDF</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => apiClient.downloadNotice(latestNotice.id, 'docx')}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-xs border border-[#e5dec9] bg-white rounded"
                      >
                        <Download className="w-3 h-3" />
                        <span>DOCX</span>
                      </button>
                    </div>
                  )}
                </div>

                <textarea
                  rows={8}
                  value={noticeText}
                  onChange={(e) => setNoticeText(e.target.value)}
                  placeholder="Edit draft Section 79(3)(b) notice text..."
                  className="w-full p-3 text-xs font-mono bg-white border border-[#e5dec9] rounded"
                />
                <button
                  type="button"
                  disabled={busy || !noticeText.trim()}
                  onClick={handleSaveNoticeEdit}
                  className="px-3 py-1.5 text-xs font-medium bg-white border border-[#e5dec9] hover:bg-[#f5efe6] rounded disabled:opacity-50"
                >
                  Save notice changes (new version)
                </button>
              </div>

              {/* Your Decision */}
              <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
                <h2 className="text-sm font-semibold text-[#111827]">Your decision</h2>
                <textarea
                  rows={3}
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="Admin review comment (required if sending back to investigator)..."
                  className="w-full p-3 text-xs bg-white border border-[#e5dec9] rounded"
                />
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleDecision('approve_release')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-[#111827] hover:bg-[#1f2937] text-white rounded disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    <span>Approve and release notice</span>
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleDecision('send_back')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-white border border-red-300 text-red-700 hover:bg-red-50 rounded disabled:opacity-50"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>Send back to Investigator</span>
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
