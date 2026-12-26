import React, { useState } from 'react';
import { ShieldAlert, ShieldCheck, Lock } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';

export const LoginPage: React.FC = () => {
  const { login, logout } = useAppState();

  const [invEmail, setInvEmail] = useState('');
  const [invPassword, setInvPassword] = useState('');
  const [invError, setInvError] = useState<string | null>(null);
  const [invBusy, setInvBusy] = useState(false);

  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [adminError, setAdminError] = useState<string | null>(null);
  const [adminBusy, setAdminBusy] = useState(false);

  const handleInvestigatorLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setInvError(null);
    setInvBusy(true);
    try {
      const user = await login(invEmail.trim(), invPassword);
      if (user.role === 'admin') {
        logout();
        setInvError('This account has Admin privileges. Please use the Admin login card.');
      }
    } catch (err) {
      setInvError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setInvBusy(false);
    }
  };

  const handleAdminLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAdminError(null);
    setAdminBusy(true);
    try {
      const user = await login(adminEmail.trim(), adminPassword);
      if (user.role !== 'admin') {
        logout();
        setAdminError('Admin role required. Please sign in using the Investigator card.');
      }
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setAdminBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-[#f5efe6]">
      {/* Left Branding Panel */}
      <div className="lg:w-[44%] bg-[#0d1424] text-white p-10 lg:p-14 flex flex-col justify-between">
        <div>
          <div className="inline-flex items-center gap-2.5 text-xs font-semibold uppercase tracking-[0.18em] text-[#ea580c]">
            <ShieldAlert className="w-5 h-5" />
            <span>CYBER PATROL</span>
          </div>
          <h1 className="mt-10 text-3xl lg:text-4xl font-semibold tracking-tight leading-tight text-white">
            Digital intelligence for cyber crime investigation
          </h1>
          <p className="mt-4 text-base text-slate-300 leading-relaxed max-w-md">
            Complaint to verified evidence to approved notice.
          </p>
        </div>

        <div className="mt-12 pt-6 border-t border-slate-800 flex items-center gap-3 text-xs text-slate-400">
          <Lock className="w-4 h-4 text-[#ea580c] shrink-0" />
          <span>AI only suggests. A person makes every final decision.</span>
        </div>
      </div>

      {/* Right Login Cards Panel */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md space-y-6">
          {/* Investigator Login Card */}
          <form
            onSubmit={handleInvestigatorLogin}
            className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-6"
          >
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-[#111827]">Investigator sign in</h2>
                <p className="text-xs text-[#5c6370] mt-0.5">
                  Intake NCRP files, inspect sites, and submit cases for approval
                </p>
              </div>
              <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-[#f5efe6] border border-[#e5dec9] text-[#5c6370]">
                Officer
              </span>
            </div>

            {invError && (
              <div className="mb-3 px-3 py-2 text-xs text-red-800 bg-red-50 border border-red-200 rounded">
                {invError}
              </div>
            )}

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={invEmail}
                  onChange={(e) => setInvEmail(e.target.value)}
                  placeholder="officer@cyberpatrol.local"
                  className="w-full px-3 py-2 text-sm bg-white border border-[#e5dec9] rounded focus:outline-none focus:border-[#111827]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={invPassword}
                  onChange={(e) => setInvPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3 py-2 text-sm bg-white border border-[#e5dec9] rounded focus:outline-none focus:border-[#111827]"
                />
              </div>
              <button
                type="submit"
                disabled={invBusy}
                className="w-full py-2 px-4 text-sm font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded transition-colors disabled:opacity-50"
              >
                {invBusy ? 'Signing in...' : 'Sign in as Investigator'}
              </button>
            </div>
          </form>

          {/* Admin Login Card */}
          <form
            onSubmit={handleAdminLogin}
            className="bg-[#fcfaf5] border border-[#e5dec9] rounded-md p-6"
          >
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-[#111827]">Admin sign in</h2>
                <p className="text-xs text-[#5c6370] mt-0.5">
                  Review submitted cases, approve Section 79(3)(b) notices, and manage rules
                </p>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded bg-orange-50 border border-orange-200 text-[#ea580c]">
                <ShieldCheck className="w-3 h-3" />
                Admin
              </span>
            </div>

            {adminError && (
              <div className="mb-3 px-3 py-2 text-xs text-red-800 bg-red-50 border border-red-200 rounded">
                {adminError}
              </div>
            )}

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1">Admin email</label>
                <input
                  type="email"
                  required
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  placeholder="admin@cyberpatrol.local"
                  className="w-full px-3 py-2 text-sm bg-white border border-[#e5dec9] rounded focus:outline-none focus:border-[#111827]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={adminPassword}
                  onChange={(e) => setAdminPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3 py-2 text-sm bg-white border border-[#e5dec9] rounded focus:outline-none focus:border-[#111827]"
                />
              </div>
              <button
                type="submit"
                disabled={adminBusy}
                className="w-full py-2 px-4 text-sm font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded transition-colors disabled:opacity-50"
              >
                {adminBusy ? 'Signing in...' : 'Sign in as Admin'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};
