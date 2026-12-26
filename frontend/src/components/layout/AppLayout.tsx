import React, { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Briefcase,
  Upload,
  Eye,
  FileText,
  CheckSquare,
  Settings,
  LogOut,
  ShieldAlert,
  Menu,
  X,
} from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import { LoginPage } from '../../pages/LoginPage';

export const AppLayout: React.FC = () => {
  const { currentUser, authChecked, logout } = useAppState();
  const [mobileOpen, setMobileOpen] = useState(false);

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[#f5efe6] flex items-center justify-center text-sm text-[#5c6370]">
        Loading Cyber Patrol workspace...
      </div>
    );
  }

  if (!currentUser) {
    return <LoginPage />;
  }

  const isAdmin = currentUser.role === 'admin';

  const navItems = isAdmin
    ? [
        { to: '/admin/approvals', label: 'Approvals', icon: CheckSquare },
        { to: '/watch-list', label: 'Watch list', icon: Eye },
        { to: '/admin/settings', label: 'Settings', icon: Settings },
      ]
    : [
        { to: '/', label: 'My work', icon: Briefcase },
        { to: '/upload', label: 'Upload complaints', icon: Upload },
        { to: '/watch-list', label: 'Watch list', icon: Eye },
        { to: '/reports', label: 'Reports', icon: FileText },
      ];

  const SidebarContent = (
    <div className="flex flex-col h-full bg-[#0d1424] text-slate-200 select-none">
      <div className="px-5 py-5 border-b border-slate-800/80">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-[#ea580c]">
          <ShieldAlert className="w-4 h-4" />
          <span>CYBER PATROL</span>
        </div>
        <div className="mt-2.5 text-sm font-medium text-white truncate">
          {currentUser.full_name}
        </div>
        <div className="mt-0.5 text-[11px] text-slate-400">
          {isAdmin ? 'Admin' : currentUser.designation || 'Investigator'}
        </div>
      </div>

      <nav className="flex-1 py-4 px-2.5 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded text-sm transition-colors border-l-2 ${
                  isActive
                    ? 'bg-[#162036] text-white font-medium border-[#ea580c]'
                    : 'border-transparent text-slate-300 hover:bg-[#162036]/60 hover:text-white'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="p-3 border-t border-slate-800/80">
        <button
          type="button"
          onClick={logout}
          className="w-full flex items-center gap-2.5 px-3 py-2 rounded text-sm text-slate-300 hover:bg-[#162036] hover:text-white transition-colors"
        >
          <LogOut className="w-4 h-4" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#f5efe6] text-[#111827]">
      {/* Desktop Sidebar */}
      <aside className="hidden md:block w-56 min-w-[14rem] max-w-[14rem] shrink-0 sticky top-0 h-screen border-r border-slate-700/80 shadow-sm z-10">
        {SidebarContent}
      </aside>

      {/* Mobile Header + Drawer */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="md:hidden bg-[#0d1424] text-white px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-[#ea580c]">
            <ShieldAlert className="w-4 h-4" />
            <span>CYBER PATROL</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            className="p-1 text-slate-200"
            aria-label="Toggle navigation"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </header>

        {mobileOpen && (
          <div className="md:hidden fixed inset-0 z-40 flex">
            <div className="w-60 h-full">{SidebarContent}</div>
            <div
              className="flex-1 bg-black/40"
              onClick={() => setMobileOpen(false)}
            />
          </div>
        )}

        <main className="flex-1 min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
