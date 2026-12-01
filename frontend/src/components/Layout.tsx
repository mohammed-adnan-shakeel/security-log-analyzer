import {
  Activity,
  Building2,
  ChevronDown,
  FileWarning,
  LayoutDashboard,
  LogOut,
  Search,
  Server,
  Settings as SettingsIcon,
  ShieldAlert,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useOrg } from '../context/OrgContext';

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/monitoring', label: 'Live Monitoring', icon: Activity },
  { to: '/alerts', label: 'Threat Alerts', icon: ShieldAlert },
  { to: '/events', label: 'Event Explorer', icon: Search },
  { to: '/sources', label: 'Sources', icon: Server },
  { to: '/rules', label: 'Detection Rules', icon: FileWarning },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const { organizations, selectedOrg, selectOrg } = useOrg();
  const [pickerOpen, setPickerOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const pickerRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close both menus on outside click.
  useEffect(() => {
    if (!pickerOpen && !menuOpen) return;
    const onMouseDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!pickerRef.current?.contains(target)) setPickerOpen(false);
      if (!menuRef.current?.contains(target)) setMenuOpen(false);
    };
    document.addEventListener('mousedown', onMouseDown);
    return () => document.removeEventListener('mousedown', onMouseDown);
  }, [pickerOpen, menuOpen]);

  const initial =
    user?.full_name?.[0]?.toUpperCase() ??
    user?.email?.[0]?.toUpperCase() ??
    '?';

  return (
    <div className="flex h-full">
      <aside className="w-64 bg-surface-800 border-r border-surface-700 flex flex-col">
        {/* Brand */}
        <div className="h-16 flex items-center px-5 border-b border-surface-700">
          <ShieldAlert className="w-6 h-6 text-emerald-400 mr-2" />
          <div>
            <div className="text-sm font-semibold text-slate-100">Security Log</div>
            <div className="text-[11px] text-slate-400 tracking-wider uppercase">
              Analyzer
            </div>
          </div>
        </div>

        {/* Org picker */}
        <div className="px-3 py-3 border-b border-surface-700 relative" ref={pickerRef}>
          {organizations.length > 0 ? (
            <>
              <button
                onClick={() => {
                  setPickerOpen((v) => !v);
                  setMenuOpen(false);
                }}
                className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-surface-700 hover:bg-surface-600 text-left text-sm"
                aria-haspopup="listbox"
                aria-expanded={pickerOpen}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Building2 className="w-4 h-4 text-slate-400 flex-shrink-0" />
                  <span className="truncate text-slate-200">
                    {selectedOrg?.name ?? 'Select organization'}
                  </span>
                </div>
                <ChevronDown className="w-4 h-4 text-slate-500 flex-shrink-0" />
              </button>

              {pickerOpen && (
                <div
                  className="absolute z-20 left-3 right-3 mt-1 bg-surface-700 border border-surface-600 rounded-md shadow-xl overflow-hidden"
                  role="listbox"
                >
                  {organizations.map((o) => (
                    <button
                      key={o.id}
                      role="option"
                      aria-selected={o.id === selectedOrg?.id}
                      onClick={() => {
                        selectOrg(o.id);
                        setPickerOpen(false);
                      }}
                      className={`w-full text-left px-3 py-2 text-sm hover:bg-surface-600 ${
                        o.id === selectedOrg?.id
                          ? 'text-emerald-300'
                          : 'text-slate-200'
                      }`}
                    >
                      <div className="truncate">{o.name}</div>
                      <div className="text-[11px] text-slate-500 capitalize">
                        {o.role}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="px-3 py-2 text-xs text-slate-500">
              No organizations yet
            </div>
          )}
        </div>

        {/* Nav */}
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors ${
                  isActive
                    ? 'bg-emerald-500/10 text-emerald-300 border border-emerald-500/20'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-surface-700'
                }`
              }
            >
              <Icon className="w-4 h-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* User menu */}
        <div className="p-3 border-t border-surface-700 relative" ref={menuRef}>
          <button
            onClick={() => {
              setMenuOpen((v) => !v);
              setPickerOpen(false);
            }}
            className="w-full flex items-center gap-2 px-2 py-2 rounded-md hover:bg-surface-700 text-left"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
          >
            <div className="w-7 h-7 rounded-full bg-emerald-500/20 text-emerald-300 flex items-center justify-center text-xs font-medium flex-shrink-0">
              {initial}
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-xs font-medium text-slate-200 truncate">
                {user?.full_name ?? user?.email ?? 'Unknown'}
              </div>
              <div className="text-[11px] text-slate-500 truncate">
                {user?.email}
              </div>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-500 flex-shrink-0" />
          </button>

          {menuOpen && (
            <div
              className="absolute z-20 left-3 right-3 bottom-full mb-1 bg-surface-700 border border-surface-600 rounded-md shadow-xl overflow-hidden"
              role="menu"
            >
              <button
                onClick={() => void logout()}
                className="w-full flex items-center gap-2 px-3 py-2 text-sm text-slate-200 hover:bg-surface-600"
                role="menuitem"
              >
                <LogOut className="w-4 h-4" />
                Sign out
              </button>
            </div>
          )}
        </div>
      </aside>

      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}