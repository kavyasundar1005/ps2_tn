import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  FileText,
  Home,
  Lock,
  LogOut,
  Menu,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
} from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';

const NAV_ITEMS = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/upload', label: 'Upload Complaints', icon: Upload, end: false },
  { to: '/review', label: 'Review Findings', icon: ShieldCheck, end: false },
  { to: '/reports', label: 'Reports', icon: FileText, end: false },
];

export const AppLayout: React.FC = () => {
  const { currentUser, authChecked, login, logout } = useAppState();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [email, setEmail] = useState('karthikeyan@cyberpatrol.local');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoggingIn(true);
    setLoginError(null);
    try {
      await login(email, password);
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setLoggingIn(false);
    }
  };

  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f4f5f7] text-sm text-zinc-600">
        Verifying session...
      </div>
    );
  }

  if (!currentUser) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f4f5f7] p-4">
        <div className="w-full max-w-md rounded-lg border border-zinc-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-3 border-b border-zinc-100 pb-4">
            <div className="flex h-9 w-9 items-center justify-center rounded bg-zinc-900 text-amber-400">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-zinc-900">
                Cyber Patrol Unit Sign-In
              </h1>
              <p className="text-xs text-zinc-500">
                Authenticated access required for NCRP complaint records
              </p>
            </div>
          </div>

          <form onSubmit={handleLoginSubmit} className="mt-4 space-y-4">
            {loginError && (
              <div className="rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                {loginError}
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-zinc-700">
                Officer Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-md border border-zinc-300 px-3 py-2 text-sm text-zinc-900"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-zinc-700">
                Password
              </label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password (dev: officer123)"
                className="mt-1 w-full rounded-md border border-zinc-300 px-3 py-2 text-sm text-zinc-900"
              />
            </div>
            <button
              type="submit"
              disabled={loggingIn}
              className="w-full rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:bg-zinc-400"
            >
              {loggingIn ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        </div>
      </div>
    );
  }

  const sidebarContent = (
    <div className="flex h-full flex-col bg-zinc-900 text-zinc-100">
      <div className="flex items-center gap-3 border-b border-zinc-800 px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded border border-zinc-700 bg-zinc-800">
          <ShieldAlert className="h-5 w-5 text-amber-400" />
        </div>
        <div>
          <div className="text-sm font-semibold tracking-tight text-white">
            Cyber Patrol Unit
          </div>
          <div className="text-[11px] text-zinc-400">
            NCRP Digital Intelligence
          </div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4" aria-label="Primary Navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'border border-zinc-700 bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-100'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="flex items-center justify-between border-t border-zinc-800 px-4 py-3 text-xs text-zinc-400">
        <div>
          <div className="font-medium text-zinc-200">{currentUser.full_name}</div>
          <div className="uppercase text-[10px] tracking-wider text-zinc-400">
            Role: {currentUser.role}
          </div>
        </div>
        <button
          type="button"
          onClick={logout}
          title="Sign out"
          className="rounded p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-white"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#f4f5f7] text-zinc-900">
      <aside className="hidden w-64 shrink-0 md:block">{sidebarContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-64">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded p-1 text-zinc-400 hover:text-white"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
            {sidebarContent}
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-zinc-200 bg-white px-4 py-3 md:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded border border-zinc-200 p-1.5 text-zinc-700 md:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
              Agentic Cyber Patrolling Workbench • NCRP Intake &amp; Extraction
            </span>
          </div>
          <div className="hidden text-xs text-zinc-500 sm:block">
            Human Verification Mandatory • AI Advisory Only
          </div>
        </header>

        <main className="flex-1 p-4 md:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
};
