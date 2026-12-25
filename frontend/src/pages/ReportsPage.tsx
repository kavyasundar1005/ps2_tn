import React, { useEffect, useState } from 'react';
import { Bell, CheckCircle2, Download, FileText, Plus } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';
import {
  apiClient,
  type BackendGeneratedReport,
  type BackendMonitoringAlert,
} from '../api/client';

export const ReportsPage: React.FC = () => {
  const { complaints, currentUser } = useAppState();
  const [reports, setReports] = useState<BackendGeneratedReport[]>([]);
  const [alerts, setAlerts] = useState<BackendMonitoringAlert[]>([]);
  const [selectedComplaintId, setSelectedComplaintId] = useState<string>('all');
  const [format, setFormat] = useState<'pdf' | 'docx' | 'csv' | 'xlsx'>('pdf');
  const [generating, setGenerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [repData, alertData] = await Promise.all([
        apiClient.listReports(),
        apiClient.listMonitoringAlerts(),
      ]);
      setReports(repData);
      setAlerts(alertData);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load reports.');
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([apiClient.listReports(), apiClient.listMonitoringAlerts()])
      .then(([repData, alertData]) => {
        if (!active) return;
        setReports(repData);
        setAlerts(alertData);
      })
      .catch((err) => {
        if (!active) return;
        setErrorMsg(err instanceof Error ? err.message : 'Failed to load reports.');
      });
    return () => {
      active = false;
    };
  }, []);

  const handleGenerateReport = async () => {
    const ids =
      selectedComplaintId === 'all'
        ? complaints.map((c) => c.id)
        : [selectedComplaintId];
    if (ids.length === 0) return;
    setGenerating(true);
    setErrorMsg(null);
    try {
      await apiClient.createReport({
        complaint_ids: ids,
        report_format: format,
        report_type: selectedComplaintId === 'all' ? 'consolidated' : 'single_complaint',
      });
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Report generation failed.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold text-zinc-900">
            Reports &amp; Monitoring Alerts
          </h1>
          <p className="text-sm text-zinc-500">
            Generate 24-field investigation reports (PDF, DOCX, CSV, XLSX) and manage periodic monitoring alerts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedComplaintId}
            onChange={(e) => setSelectedComplaintId(e.target.value)}
            className="rounded border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-800"
          >
            <option value="all">All Complaints ({complaints.length})</option>
            {complaints.map((c) => (
              <option key={c.id} value={c.id}>
                {c.ncrp_ack_no}
              </option>
            ))}
          </select>
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value as 'pdf' | 'docx' | 'csv' | 'xlsx')}
            className="rounded border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs uppercase text-zinc-800"
          >
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="csv">CSV</option>
            <option value="xlsx">XLSX</option>
          </select>
          <button
            type="button"
            disabled={generating || complaints.length === 0 || currentUser?.role === 'viewer'}
            onClick={handleGenerateReport}
            className="inline-flex items-center gap-1.5 rounded-md bg-zinc-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-300"
          >
            <Plus className="h-3.5 w-3.5" />
            {generating ? 'Generating...' : 'Generate Report'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {errorMsg}
        </div>
      )}

      {/* Generated Reports */}
      <section className="rounded-lg border border-zinc-200 bg-white">
        <div className="flex items-center gap-2 border-b border-zinc-200 px-5 py-4">
          <FileText className="h-4 w-4 text-zinc-500" />
          <h2 className="text-sm font-semibold text-zinc-900">
            Generated 24-Field Investigation Reports ({reports.length})
          </h2>
        </div>
        {reports.length === 0 ? (
          <div className="p-6 text-xs text-zinc-500">
            No reports generated yet. Select a complaint or "All Complaints" above to generate a PDF, DOCX, CSV, or XLSX report.
          </div>
        ) : (
          <div className="divide-y divide-zinc-100">
            {reports.map((rep) => (
              <div
                key={rep.id}
                className="flex flex-col justify-between gap-3 px-5 py-4 sm:flex-row sm:items-center"
              >
                <div>
                  <div className="text-sm font-medium text-zinc-900">
                    {rep.title || `Report ${rep.id.slice(0, 8)}`}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-3 text-xs text-zinc-500">
                    <span>By {rep.created_by_name || 'Officer'}</span>
                    <span>• {new Date(rep.created_at).toLocaleString()}</span>
                    <span>• {rep.complaint_count} complaint(s)</span>
                    {rep.sha256_hash && (
                      <span className="font-mono">
                        SHA-256: {rep.sha256_hash.slice(0, 16)}...
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-xs uppercase text-zinc-700">
                    {rep.report_format}
                  </span>
                  <button
                    type="button"
                    disabled={currentUser?.role === 'viewer'}
                    onClick={() => apiClient.downloadReport(rep.id, rep.report_format)}
                    className="inline-flex items-center gap-1.5 rounded border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:bg-zinc-100"
                  >
                    <Download className="h-3.5 w-3.5" /> Download
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Monitoring Alerts */}
      <section className="rounded-lg border border-zinc-200 bg-white">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-zinc-500" />
            <h2 className="text-sm font-semibold text-zinc-900">
              Periodic Monitoring Alerts ({alerts.length})
            </h2>
          </div>
          <span className="text-xs text-zinc-500">
            Changes are monitoring observations requiring officer review
          </span>
        </div>
        {alerts.length === 0 ? (
          <div className="p-6 text-xs text-zinc-500">
            No monitoring alerts recorded yet. Enable monitoring inside any complaint&apos;s Domain &amp; Monitoring section.
          </div>
        ) : (
          <div className="divide-y divide-zinc-100">
            {alerts.map((al) => (
              <div
                key={al.id}
                className="flex flex-col justify-between gap-3 px-5 py-4 sm:flex-row sm:items-center"
              >
                <div className="space-y-1 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-zinc-900">
                      {al.alert_type}
                    </span>
                    <span className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] uppercase text-zinc-700">
                      {al.status}
                    </span>
                  </div>
                  <div className="font-mono text-[11px] text-zinc-600">
                    Previous: {al.previous_value || 'N/A'} → Current: {al.current_value || 'N/A'}
                  </div>
                  <div className="text-zinc-500">
                    {new Date(al.created_at).toLocaleString()}
                    {al.resolution_note ? ` • Note: ${al.resolution_note}` : ''}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {al.status === 'open' && (
                    <button
                      type="button"
                      disabled={currentUser?.role === 'viewer'}
                      onClick={async () => {
                        await apiClient.acknowledgeAlert(al.id);
                        await loadData();
                      }}
                      className="rounded border border-zinc-300 bg-white px-2.5 py-1 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
                    >
                      Acknowledge
                    </button>
                  )}
                  {al.status !== 'resolved' && (
                    <button
                      type="button"
                      disabled={currentUser?.role === 'viewer'}
                      onClick={async () => {
                        await apiClient.resolveAlert(al.id, 'Reviewed and resolved by officer.');
                        await loadData();
                      }}
                      className="inline-flex items-center gap-1 rounded bg-zinc-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-zinc-800"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Resolve
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
