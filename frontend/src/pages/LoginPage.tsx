import React, { useState } from 'react';
import { ShieldAlert, ShieldCheck, UserCheck, Lock } from 'lucide-react';
import { useAppState } from '../context/AppStateContext';

type LoginRole = 'investigator' | 'admin';

export const LoginPage: React.FC = () => {
  const { login, logout } = useAppState();

  const [selectedRole, setSelectedRole] = useState<LoginRole>('investigator');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = await login(email.trim(), password);
      if (selectedRole === 'admin' && user.role !== 'admin') {
        logout();
        setError('Admin role required. Switch to Investigator Login to sign in with this account.');
      } else if (selectedRole === 'investigator' && user.role === 'admin') {
        logout();
        setError('This account has Admin privileges. Switch to Admin Login to sign in.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setBusy(false);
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

      {/* Right Unified Login Panel */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md">
          <form
            onSubmit={handleSubmit}
            className="bg-[#fcfaf5] border border-[#e5dec9] rounded-lg p-7 shadow-sm"
          >
            <div className="flex items-center justify-between mb-5">
              <div>
                <h2 className="text-lg font-semibold text-[#111827]">
                  {selectedRole === 'admin' ? 'Admin sign in' : 'Investigator sign in'}
                </h2>
                <p className="text-xs text-[#5c6370] mt-0.5">
                  {selectedRole === 'admin'
                    ? 'Review submitted cases, approve notices, and manage rules'
                    : 'Intake NCRP files, inspect sites, and submit cases for approval'}
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-1 rounded border ${
                  selectedRole === 'admin'
                    ? 'bg-orange-50 border-orange-200 text-[#ea580c]'
                    : 'bg-[#f5efe6] border-[#e5dec9] text-[#5c6370]'
                }`}
              >
                {selectedRole === 'admin' ? (
                  <>
                    <ShieldCheck className="w-3.5 h-3.5" />
                    Admin
                  </>
                ) : (
                  <>
                    <UserCheck className="w-3.5 h-3.5" />
                    Officer
                  </>
                )}
              </span>
            </div>

            {error && (
              <div className="mb-4 px-3 py-2.5 text-xs text-red-800 bg-red-50 border border-red-200 rounded">
                {error}
              </div>
            )}

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1.5">
                  {selectedRole === 'admin' ? 'Admin email' : 'Investigator email'}
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={
                    selectedRole === 'admin'
                      ? 'admin@cyberpatrol.local'
                      : 'karthikeyan@cyberpatrol.local'
                  }
                  className="w-full px-3.5 py-2.5 text-sm bg-white border border-[#e5dec9] rounded-md focus:outline-none focus:border-[#111827] transition-colors"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#111827] mb-1.5">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2.5 text-sm bg-white border border-[#e5dec9] rounded-md focus:outline-none focus:border-[#111827] transition-colors"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 px-4 text-sm font-medium text-white bg-[#111827] hover:bg-[#1f2937] rounded-md transition-colors disabled:opacity-50"
              >
                {busy
                  ? 'Signing in...'
                  : selectedRole === 'admin'
                  ? 'Sign in as Admin'
                  : 'Sign in as Investigator'}
              </button>
            </div>

            {/* Role Selector Options Below Login Section */}
            <div className="mt-6 pt-5 border-t border-[#e5dec9]">
              <p className="text-[11px] font-medium uppercase tracking-wider text-[#5c6370] mb-2.5 text-center">
                Select login portal
              </p>
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedRole('investigator');
                    setError(null);
                  }}
                  className={`flex items-center justify-center gap-2 py-2 px-3 rounded-md text-xs font-medium border transition-all ${
                    selectedRole === 'investigator'
                      ? 'bg-[#111827] text-white border-[#111827] shadow-sm'
                      : 'bg-white text-[#5c6370] border-[#e5dec9] hover:bg-[#f5efe6] hover:text-[#111827]'
                  }`}
                >
                  <UserCheck className="w-3.5 h-3.5" />
                  Investigator Login
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedRole('admin');
                    setError(null);
                  }}
                  className={`flex items-center justify-center gap-2 py-2 px-3 rounded-md text-xs font-medium border transition-all ${
                    selectedRole === 'admin'
                      ? 'bg-[#ea580c] text-white border-[#ea580c] shadow-sm'
                      : 'bg-white text-[#5c6370] border-[#e5dec9] hover:bg-[#f5efe6] hover:text-[#111827]'
                  }`}
                >
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Admin Login
                </button>
              </div>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};
