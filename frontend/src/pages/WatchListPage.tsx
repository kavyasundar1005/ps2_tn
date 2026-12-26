import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Download, RefreshCw, Check, Eye } from 'lucide-react';
import {
  apiClient,
  type BackendMonitoringAlert,
  type BackendMonitoringRecord,
} from '../api/client';

const WATCHED_SIGNALS = [
  'Website availability',
  'DNS & IP changes',
  'Hosting & ASN changes',
  'Registrar & domain status',
  'SSL certificate & expiry',
  'Website content changes',
  'Payment gateway changes',
  'Payment identifier changes',
  'Related domains',
  'Blacklist status changes',
];

export const WatchListPage: React.FC = () => {
  const navigate = useNavigate();
  const [records, setRecords] = useState<BackendMonitoringRecord[]>([]);
  const [alerts, setAlerts] = useState<BackendMonitoringAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [recs, als] = await Promise.all([
        apiClient.listMonitoring(),
        apiClient.listMonitoringAlerts(),
      ]);
      setRecords(recs);
      setAlerts(als);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load watch list.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadAll();
    }, 0);
    return () => clearTimeout(t);
  }, [loadAll]);

  const handleIntervalChange = async (id: string, hours: number) => {
    setBusyId(id);
    try {
      await apiClient.updateMonitoring(id, { frequency_hours: hours });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed.');
    } finally {
      setBusyId(null);
    }
  };

  const handleToggle = async (rec: BackendMonitoringRecord) => {
    setBusyId(rec.id);
    try {
      await apiClient.updateMonitoring(rec.id, { is_active: !rec.is_active });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Toggle failed.');
    } finally {
      setBusyId(null);
    }
  };

  const handleCheckNow = async (id: string) => {
    setBusyId(id);
    try {
      await apiClient.runMonitoringCheck(id);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Check failed.');
    } finally {
      setBusyId(null);
    }
  };

  const handleAck = async (alertId: string) => {
    setBusyId(alertId);
    try {
      await apiClient.acknowledgeAlert(alertId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Acknowledge failed.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">Watch list</h1>
          <p className="text-xs text-[#5c6370] mt-1">
            Periodic monitoring of investigated websites and domains. Changes are surfaced as alerts for officer review.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => apiClient.exportWatchList('xlsx')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#111827] text-white rounded"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export Excel</span>
          </button>
          <button
            type="button"
            onClick={() => apiClient.exportWatchList('csv')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white border border-[#e5dec9] text-[#111827] rounded"
          >
            <Download className="w-3.5 h-3.5" />
            <span>CSV</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded px-4 py-2.5 text-xs text-red-800">
          {error}
        </div>
      )}

      {/* What is watched */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#5c6370] mb-2">
          What is watched
        </div>
        <div className="flex flex-wrap gap-1.5">
          {WATCHED_SIGNALS.map((sig) => (
            <span
              key={sig}
              className="text-xs px-2.5 py-1 rounded bg-white border border-[#e5dec9] text-[#111827]"
            >
              {sig}
            </span>
          ))}
        </div>
      </div>

      {/* Websites we are watching */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-[#e5dec9] flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#111827] flex items-center gap-2">
            <Eye className="w-4 h-4 text-[#ea580c]" />
            <span>Websites we are watching ({records.length})</span>
          </h2>
        </div>

        <div className="overflow-x-auto bg-white">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2.5 px-4 font-medium">Domain / URL</th>
                <th className="py-2.5 px-4 font-medium">Interval</th>
                <th className="py-2.5 px-4 font-medium">Last status</th>
                <th className="py-2.5 px-4 font-medium">Last checked</th>
                <th className="py-2.5 px-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#5c6370]">
                    Loading watch list...
                  </td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#5c6370]">
                    No websites are currently on the watch list. Enable monitoring from Step 6 of any case.
                  </td>
                </tr>
              ) : (
                records.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 px-4">
                      <button
                        type="button"
                        onClick={() => navigate(`/complaints/${r.complaint_id}`)}
                        className="font-mono font-medium text-[#111827] hover:text-[#ea580c] hover:underline"
                      >
                        {r.domain_name || r.target_url || r.complaint_id}
                      </button>
                      {r.last_error && (
                        <div className="text-[11px] text-amber-800 mt-0.5">{r.last_error}</div>
                      )}
                    </td>
                    <td className="py-2.5 px-4">
                      <select
                        value={r.frequency_hours}
                        disabled={busyId === r.id}
                        onChange={(e) => handleIntervalChange(r.id, Number(e.target.value))}
                        className="px-2 py-1 border border-[#e5dec9] rounded bg-white"
                      >
                        <option value={6}>Every 6h</option>
                        <option value={12}>Every 12h</option>
                        <option value={24}>Every 24h</option>
                        <option value={72}>Every 72h</option>
                      </select>
                    </td>
                    <td className="py-2.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9]">
                        {r.last_status || (r.is_active ? 'Scheduled' : 'Paused')}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-[#5c6370]">
                      {r.last_checked_at ? new Date(r.last_checked_at).toLocaleString() : 'Never'}
                    </td>
                    <td className="py-2.5 px-4 text-right space-x-2">
                      <button
                        type="button"
                        disabled={busyId === r.id}
                        onClick={() => handleCheckNow(r.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 bg-[#111827] text-white rounded"
                      >
                        <RefreshCw className="w-3 h-3" />
                        <span>Check now</span>
                      </button>
                      <button
                        type="button"
                        disabled={busyId === r.id}
                        onClick={() => handleToggle(r)}
                        className="px-2.5 py-1 border border-[#e5dec9] rounded text-[#111827]"
                      >
                        {r.is_active ? 'Pause' : 'Resume'}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* New alerts */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-[#e5dec9]">
          <h2 className="text-sm font-semibold text-[#111827]">
            New alerts ({alerts.filter((a) => a.status === 'open').length} open)
          </h2>
        </div>
        <div className="overflow-x-auto bg-white">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2.5 px-4 font-medium">Change</th>
                <th className="py-2.5 px-4 font-medium">Previous value</th>
                <th className="py-2.5 px-4 font-medium">Current value</th>
                <th className="py-2.5 px-4 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {alerts.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#5c6370]">
                    No monitoring alerts generated yet.
                  </td>
                </tr>
              ) : (
                alerts.map((al) => (
                  <tr key={al.id}>
                    <td className="py-2.5 px-4 font-medium text-[#111827]">{al.alert_type}</td>
                    <td className="py-2.5 px-4 font-mono text-[#5c6370]">{al.previous_value || '—'}</td>
                    <td className="py-2.5 px-4 font-mono text-[#111827]">{al.current_value || '—'}</td>
                    <td className="py-2.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9]">
                        {al.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      {al.status === 'open' ? (
                        <button
                          type="button"
                          disabled={busyId === al.id}
                          onClick={() => handleAck(al.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 bg-[#111827] text-white rounded"
                        >
                          <Check className="w-3 h-3" />
                          <span>Seen</span>
                        </button>
                      ) : (
                        <span className="text-[#5c6370]">
                          {al.acknowledged_by_name || 'Reviewed'}
                        </span>
                      )}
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
