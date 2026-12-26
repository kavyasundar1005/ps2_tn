import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Download, FileText } from 'lucide-react';
import { apiClient, type BackendGeneratedReport } from '../api/client';
import { useAppState } from '../context/AppStateContext';

export const ReportsPage: React.FC = () => {
  const { complaints } = useAppState();
  const navigate = useNavigate();

  const [reports, setReports] = useState<BackendGeneratedReport[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [fmt, setFmt] = useState<'pdf' | 'docx' | 'xlsx' | 'csv'>('pdf');
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    try {
      const list = await apiClient.listReports();
      setReports(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load reports.');
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadReports();
    }, 0);
    return () => clearTimeout(t);
  }, [loadReports]);

  const toggleId = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleGenerate = async () => {
    if (selectedIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const rep = await apiClient.createReport({
        complaint_ids: selectedIds,
        report_format: fmt,
        report_type: selectedIds.length > 1 ? 'consolidated_batch' : 'single_complaint',
        title: title.trim() || undefined,
      });
      await loadReports();
      await apiClient.downloadReport(rep.id, fmt);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate report.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-6 lg:p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">Reports</h1>
        <p className="text-xs text-[#5c6370] mt-1">
          Generate 24-field consolidated investigation reports or open individual case records.
        </p>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded px-4 py-2.5 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* Generate Consolidated Report */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-[#111827]">
            Generate consolidated report ({selectedIds.length} selected)
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Report title (optional)"
              className="px-2.5 py-1.5 text-xs bg-white border border-[#e5dec9] rounded"
            />
            <select
              value={fmt}
              onChange={(e) => setFmt(e.target.value as 'pdf' | 'docx' | 'xlsx' | 'csv')}
              className="px-2.5 py-1.5 text-xs bg-white border border-[#e5dec9] rounded uppercase"
            >
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="xlsx">Excel (XLSX)</option>
              <option value="csv">CSV</option>
            </select>
            <button
              type="button"
              disabled={selectedIds.length === 0 || busy}
              onClick={handleGenerate}
              className="px-4 py-1.5 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
            >
              {busy ? 'Generating...' : 'Generate & download'}
            </button>
          </div>
        </div>

        <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white max-h-64 overflow-y-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2 px-3 w-8"></th>
                <th className="py-2 px-3 font-medium">Complaint ID</th>
                <th className="py-2 px-3 font-medium">Primary indicator</th>
                <th className="py-2 px-3 font-medium">Stage</th>
                <th className="py-2 px-3 font-medium text-right">Full record</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {complaints.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#5c6370]">
                    No complaints available yet.
                  </td>
                </tr>
              ) : (
                complaints.map((c) => (
                  <tr key={c.id}>
                    <td className="py-2 px-3">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(c.id)}
                        onChange={() => toggleId(c.id)}
                      />
                    </td>
                    <td className="py-2 px-3 font-mono text-[#111827]">{c.ncrp_ack_no}</td>
                    <td className="py-2 px-3 font-mono text-[#5c6370]">
                      {c.primary_indicator || '—'}
                    </td>
                    <td className="py-2 px-3 text-[#5c6370]">
                      {c.admin_review_status || c.processing_status}
                    </td>
                    <td className="py-2 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => navigate(`/complaints/${c.id}/record`)}
                        className="inline-flex items-center gap-1 text-[#ea580c] hover:underline font-medium"
                      >
                        <FileText className="w-3 h-3" />
                        <span>View 24-field record</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Generated Reports History */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-[#e5dec9]">
          <h2 className="text-sm font-semibold text-[#111827]">
            Generated reports ({reports.length})
          </h2>
        </div>
        <div className="overflow-x-auto bg-white">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2.5 px-4 font-medium">Title</th>
                <th className="py-2.5 px-4 font-medium">Format</th>
                <th className="py-2.5 px-4 font-medium">Cases</th>
                <th className="py-2.5 px-4 font-medium">Created by</th>
                <th className="py-2.5 px-4 font-medium">Created at</th>
                <th className="py-2.5 px-4 font-medium text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {reports.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-[#5c6370]">
                    No reports generated yet.
                  </td>
                </tr>
              ) : (
                reports.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 px-4 font-medium text-[#111827]">
                      {r.title || r.report_type}
                    </td>
                    <td className="py-2.5 px-4 uppercase font-mono">{r.report_format}</td>
                    <td className="py-2.5 px-4">{r.complaint_count}</td>
                    <td className="py-2.5 px-4 text-[#5c6370]">{r.created_by_name || '—'}</td>
                    <td className="py-2.5 px-4 text-[#5c6370]">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => apiClient.downloadReport(r.id, r.report_format)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 bg-[#111827] text-white rounded"
                      >
                        <Download className="w-3 h-3" />
                        <span>Download</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
