import React, { useCallback, useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { Plus, Save } from 'lucide-react';
import {
  apiClient,
  type BackendAuditLog,
  type BackendBlacklistSource,
  type BackendRiskRuleConfig,
  type BackendUserListItem,
} from '../api/client';
import { useAppState } from '../context/AppStateContext';

export const AdminSettingsPage: React.FC = () => {
  const { currentUser } = useAppState();

  const [config, setConfig] = useState<BackendRiskRuleConfig | null>(null);
  const [warningPoints, setWarningPoints] = useState<Record<string, number>>({});
  const [thresholds, setThresholds] = useState<Record<string, number>>({});
  const [paymentWeights, setPaymentWeights] = useState<Record<string, number>>({});
  const [categories, setCategories] = useState<{ code: string; label: string }[]>([]);
  const [paymentIndicators, setPaymentIndicators] = useState<string[]>([]);

  const [sources, setSources] = useState<BackendBlacklistSource[]>([]);
  const [users, setUsers] = useState<BackendUserListItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<BackendAuditLog[]>([]);

  // Inline add forms
  const [newWarnKey, setNewWarnKey] = useState('');
  const [newWarnPts, setNewWarnPts] = useState('15');
  const [newCatLabel, setNewCatLabel] = useState('');
  const [newPayInd, setNewPayInd] = useState('');
  const [newSrcName, setNewSrcName] = useState('');
  const [newSrcType, setNewSrcType] = useState('domain');
  const [newSrcUrl, setNewSrcUrl] = useState('');

  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserName, setNewUserName] = useState('');
  const [newUserPass, setNewUserPass] = useState('');
  const [newUserRole, setNewUserRole] = useState('officer');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [cfg, srcs, usrs, logs] = await Promise.all([
        apiClient.getRiskConfig(),
        apiClient.listBlacklistSources(),
        apiClient.listUsers(),
        apiClient.listAuditLogs(50),
      ]);
      setConfig(cfg);
      setWarningPoints(
        cfg.warning_sign_points || {
          domain_under_30_days: 20,
          missing_ssl: 15,
          login_form_detected: 20,
          blacklisted_domain: 40,
        }
      );
      setThresholds(cfg.thresholds || { low: 0, medium: 30, high: 60, critical: 85 });
      setPaymentWeights(cfg.payment_weights || {});
      setCategories(cfg.fraud_categories || []);
      setPaymentIndicators(
        cfg.payment_indicators || [
          'Anonymous transfer',
          'Consumer UPI for commercial use',
          'Crypto-only request',
          'Gift-card request',
        ]
      );
      setSources(srcs);
      setUsers(usrs);
      setAuditLogs(logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load settings.');
    }
  }, []);

  useEffect(() => {
    if (currentUser?.role !== 'admin') return;
    const t = setTimeout(() => {
      void loadAll();
    }, 0);
    return () => clearTimeout(t);
  }, [currentUser?.role, loadAll]);

  if (currentUser?.role !== 'admin') {
    return <Navigate to="/" replace />;
  }

  const handleSaveRules = async () => {
    if (!config) return;
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      const version = `v${new Date().toISOString().replace(/[-:.TZ]/g, '').slice(0, 14)}`;
      await apiClient.updateRiskConfig({
        version,
        payment_weights: paymentWeights,
        overall_weights: config.overall_weights,
        thresholds,
        fraud_categories: categories,
        warning_sign_points: warningPoints,
        payment_indicators: paymentIndicators,
      });
      await loadAll();
      setBanner(`Saved rule configuration (${version}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save rules.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-6 lg:p-8 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-[#111827] tracking-tight">Settings</h1>
          <p className="text-xs text-[#5c6370] mt-1">
            Configure risk scoring rules, blacklist sources, fraud categories, officers, and review audit logs.
          </p>
        </div>
        <button
          type="button"
          disabled={busy || !config}
          onClick={handleSaveRules}
          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium bg-[#111827] text-white rounded disabled:opacity-50"
        >
          <Save className="w-3.5 h-3.5 text-[#ea580c]" />
          <span>Save rule changes</span>
        </button>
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

      {/* Warning Sign Points + Risk Levels + Payment Weights */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#111827]">Warning sign points</h2>
          <div className="space-y-2 text-xs">
            {Object.entries(warningPoints).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-2">
                <span className="font-mono text-[#111827] truncate">{k}</span>
                <input
                  type="number"
                  value={v}
                  onChange={(e) =>
                    setWarningPoints((prev) => ({ ...prev, [k]: Number(e.target.value) }))
                  }
                  className="w-16 px-2 py-1 bg-white border border-[#e5dec9] rounded text-right"
                />
              </div>
            ))}
          </div>
          <div className="pt-2 border-t border-[#e5dec9] flex gap-1.5 text-xs">
            <input
              type="text"
              value={newWarnKey}
              onChange={(e) => setNewWarnKey(e.target.value)}
              placeholder="New sign key"
              className="flex-1 px-2 py-1 bg-white border border-[#e5dec9] rounded"
            />
            <input
              type="number"
              value={newWarnPts}
              onChange={(e) => setNewWarnPts(e.target.value)}
              className="w-14 px-2 py-1 bg-white border border-[#e5dec9] rounded"
            />
            <button
              type="button"
              onClick={() => {
                if (!newWarnKey.trim()) return;
                setWarningPoints((prev) => ({
                  ...prev,
                  [newWarnKey.trim()]: Number(newWarnPts) || 10,
                }));
                setNewWarnKey('');
              }}
              className="px-2.5 py-1 bg-[#111827] text-white rounded"
            >
              + Add
            </button>
          </div>
        </div>

        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#111827]">Risk levels</h2>
          <div className="space-y-2 text-xs">
            {Object.entries(thresholds).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-2">
                <span className="capitalize font-medium text-[#111827]">{k}</span>
                <input
                  type="number"
                  value={v}
                  onChange={(e) =>
                    setThresholds((prev) => ({ ...prev, [k]: Number(e.target.value) }))
                  }
                  className="w-20 px-2 py-1 bg-white border border-[#e5dec9] rounded text-right"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#111827]">Payment risk weights</h2>
          <div className="space-y-2 text-xs max-h-56 overflow-y-auto pr-1">
            {Object.entries(paymentWeights).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-2">
                <span className="font-mono text-[#111827] truncate">{k}</span>
                <input
                  type="number"
                  value={v}
                  onChange={(e) =>
                    setPaymentWeights((prev) => ({ ...prev, [k]: Number(e.target.value) }))
                  }
                  className="w-16 px-2 py-1 bg-white border border-[#e5dec9] rounded text-right"
                />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Blacklist Sources + Fraud Categories & Payment Indicators */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#111827]">Blacklist sources</h2>
          <div className="space-y-2 text-xs">
            {sources.length === 0 ? (
              <p className="text-[#5c6370]">No custom blacklist sources added yet.</p>
            ) : (
              sources.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between bg-white border border-[#e5dec9] rounded px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-[#111827]">{s.name}</div>
                    <div className="text-[11px] text-[#5c6370]">
                      {s.source_type} {s.api_url ? `· ${s.api_url}` : ''}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiClient.toggleBlacklistSource(s.id, !s.is_enabled);
                      await loadAll();
                    }}
                    className={`px-2 py-0.5 rounded border text-[11px] ${
                      s.is_enabled
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                        : 'bg-stone-100 border-[#e5dec9] text-[#5c6370]'
                    }`}
                  >
                    {s.is_enabled ? 'Enabled' : 'Disabled'}
                  </button>
                </div>
              ))
            )}
          </div>
          <div className="pt-2 border-t border-[#e5dec9] grid grid-cols-3 gap-2 text-xs">
            <input
              type="text"
              value={newSrcName}
              onChange={(e) => setNewSrcName(e.target.value)}
              placeholder="Source name"
              className="px-2 py-1.5 bg-white border border-[#e5dec9] rounded"
            />
            <select
              value={newSrcType}
              onChange={(e) => setNewSrcType(e.target.value)}
              className="px-2 py-1.5 bg-white border border-[#e5dec9] rounded"
            >
              <option value="domain">Domain</option>
              <option value="url">URL</option>
              <option value="ip">IP</option>
              <option value="payment">Payment</option>
            </select>
            <button
              type="button"
              onClick={async () => {
                if (!newSrcName.trim()) return;
                await apiClient.createBlacklistSource({
                  name: newSrcName.trim(),
                  source_type: newSrcType,
                  api_url: newSrcUrl.trim() || undefined,
                });
                setNewSrcName('');
                setNewSrcUrl('');
                await loadAll();
              }}
              className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 bg-[#111827] text-white rounded"
            >
              <Plus className="w-3 h-3" />
              <span>Add source</span>
            </button>
          </div>
        </div>

        <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#111827]">
            Fraud categories &amp; payment indicators
          </h2>
          <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
            {categories.map((c) => (
              <span
                key={c.code}
                className="text-[11px] px-2 py-0.5 bg-white border border-[#e5dec9] rounded"
              >
                {c.label}
              </span>
            ))}
          </div>
          <div className="flex gap-2 text-xs">
            <input
              type="text"
              value={newCatLabel}
              onChange={(e) => setNewCatLabel(e.target.value)}
              placeholder="New fraud category"
              className="flex-1 px-2 py-1.5 bg-white border border-[#e5dec9] rounded"
            />
            <button
              type="button"
              onClick={() => {
                if (!newCatLabel.trim()) return;
                const code = newCatLabel.trim().toLowerCase().replace(/\s+/g, '_');
                setCategories((prev) => [...prev, { code, label: newCatLabel.trim() }]);
                setNewCatLabel('');
              }}
              className="px-3 py-1.5 bg-[#111827] text-white rounded"
            >
              + Add category
            </button>
          </div>

          <div className="pt-2 border-t border-[#e5dec9] flex flex-wrap gap-1.5">
            {paymentIndicators.map((pi) => (
              <span
                key={pi}
                className="text-[11px] px-2 py-0.5 bg-orange-50 border border-orange-200 text-[#ea580c] rounded"
              >
                {pi}
              </span>
            ))}
          </div>
          <div className="flex gap-2 text-xs">
            <input
              type="text"
              value={newPayInd}
              onChange={(e) => setNewPayInd(e.target.value)}
              placeholder="New payment indicator"
              className="flex-1 px-2 py-1.5 bg-white border border-[#e5dec9] rounded"
            />
            <button
              type="button"
              onClick={() => {
                if (!newPayInd.trim()) return;
                setPaymentIndicators((prev) => [...prev, newPayInd.trim()]);
                setNewPayInd('');
              }}
              className="px-3 py-1.5 bg-[#111827] text-white rounded"
            >
              + Add payment indicator
            </button>
          </div>
        </div>
      </div>

      {/* Users and Access */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-4">
        <h2 className="text-sm font-semibold text-[#111827]">Users and access</h2>
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 text-xs">
          <input
            type="text"
            value={newUserName}
            onChange={(e) => setNewUserName(e.target.value)}
            placeholder="Full name"
            className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
          />
          <input
            type="email"
            value={newUserEmail}
            onChange={(e) => setNewUserEmail(e.target.value)}
            placeholder="Email"
            className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
          />
          <input
            type="password"
            value={newUserPass}
            onChange={(e) => setNewUserPass(e.target.value)}
            placeholder="Password (min 6)"
            className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
          />
          <select
            value={newUserRole}
            onChange={(e) => setNewUserRole(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-[#e5dec9] rounded"
          >
            <option value="officer">Officer</option>
            <option value="admin">Admin</option>
            <option value="viewer">Viewer</option>
          </select>
          <button
            type="button"
            onClick={async () => {
              if (!newUserEmail.trim() || !newUserName.trim() || newUserPass.length < 6) return;
              try {
                await apiClient.createUser({
                  email: newUserEmail.trim(),
                  full_name: newUserName.trim(),
                  password: newUserPass,
                  role: newUserRole,
                });
                setNewUserEmail('');
                setNewUserName('');
                setNewUserPass('');
                await loadAll();
                setBanner('User created.');
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Failed to create user.');
              }
            }}
            className="px-3 py-1.5 bg-[#111827] text-white rounded font-medium"
          >
            + Add officer
          </button>
        </div>

        <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2 px-3 font-medium">Name</th>
                <th className="py-2 px-3 font-medium">Email</th>
                <th className="py-2 px-3 font-medium">Role</th>
                <th className="py-2 px-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-2 px-3 font-medium text-[#111827]">{u.full_name}</td>
                  <td className="py-2 px-3 font-mono text-[#5c6370]">{u.email}</td>
                  <td className="py-2 px-3 capitalize">{u.role}</td>
                  <td className="py-2 px-3">{u.is_active ? 'Active' : 'Disabled'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Activity Log */}
      <div className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-5 space-y-3">
        <h2 className="text-sm font-semibold text-[#111827]">Activity log</h2>
        <div className="overflow-x-auto border border-[#e5dec9] rounded bg-white max-h-64 overflow-y-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#e5dec9] bg-[#f5efe6]/60 text-[#5c6370]">
                <th className="py-2 px-3 font-medium">Time</th>
                <th className="py-2 px-3 font-semibold">User</th>
                <th className="py-2 px-3 font-semibold">Activity</th>
                <th className="py-2 px-3 font-medium">Target</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#e5dec9]">
              {auditLogs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 px-3 text-[#5c6370]">
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                  <td className="py-2 px-3 font-medium text-[#111827]">{l.actor_name}</td>
                  <td className="py-2 px-3 font-mono">{l.action}</td>
                  <td className="py-2 px-3 text-[#5c6370]">{l.entity_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
