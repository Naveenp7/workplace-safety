import { useEffect, useRef, useState, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity, AlertTriangle, BarChart3, Bell, BellRing, Camera, ChevronDown, Cpu, HardHat, LayoutDashboard, LogOut,
  Map, Menu, MonitorPlay, Moon, Settings, ShieldCheck, Sun, UserCog, Users, Volume2, VolumeX, X, KeyRound,
} from 'lucide-react';
import { useAuth } from '../../lib/auth';
import { useTheme } from '../../lib/theme';
import { useAlerts } from '../../lib/alerts';
import { useConnStatus } from '../../hooks/useLive';
import { useQuery } from '../../hooks/useQuery';
import { api } from '../../lib/api';
import { cn, eventLabel, timeAgo, EVENT_COLOR } from '../../lib/format';
import { Badge, Button, LiveDot } from '../ui';
import { ChangePasswordModal } from './ChangePassword';
import type { Role } from '../../lib/types';

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  roles?: Role[];
}

const NAV: { section: string; items: NavItem[] }[] = [
  {
    section: 'Monitor',
    items: [
      { to: '/', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
      { to: '/live', label: 'Live view', icon: <MonitorPlay className="h-4 w-4" /> },
      { to: '/events', label: 'Events', icon: <AlertTriangle className="h-4 w-4" /> },
      { to: '/analytics', label: 'Analytics', icon: <BarChart3 className="h-4 w-4" /> },
    ],
  },
  {
    section: 'Configure',
    items: [
      { to: '/cameras', label: 'Cameras', icon: <Camera className="h-4 w-4" /> },
      { to: '/zones', label: 'Safety zones', icon: <Map className="h-4 w-4" /> },
      { to: '/workers', label: 'Workers & faces', icon: <Users className="h-4 w-4" /> },
      { to: '/supervisors', label: 'Supervisors & alerts', icon: <BellRing className="h-4 w-4" /> },
    ],
  },
  {
    section: 'Admin',
    items: [
      { to: '/users', label: 'Users & roles', icon: <UserCog className="h-4 w-4" />, roles: ['admin'] },
      { to: '/settings', label: 'Settings', icon: <Settings className="h-4 w-4" /> },
    ],
  },
];

function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <div className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-onbrand shadow-glow">
        <HardHat className="h-5 w-5" strokeWidth={2.4} />
      </div>
      <div className="leading-tight">
        <div className="text-[15px] font-bold tracking-tight text-white">SafetyAI</div>
        <div className="text-[10px] font-medium uppercase tracking-[0.14em] text-slate-500">Site command centre</div>
      </div>
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth();
  const { data: status } = useQuery(() => api.status(), [], { interval: 10000 });
  return (
    <div className="flex h-full flex-col gap-6 px-3 py-5">
      <Brand />
      <nav className="flex-1 space-y-6 overflow-y-auto">
        {NAV.map((g) => {
          const items = g.items.filter((i) => !i.roles || can(...i.roles));
          if (!items.length) return null;
          return (
            <div key={g.section}>
              <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">{g.section}</div>
              <div className="space-y-0.5">
                {items.map((i) => (
                  <NavLink
                    key={i.to}
                    to={i.to}
                    end={i.to === '/'}
                    onClick={onNavigate}
                    className={({ isActive }) => cn(
                      'group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                      isActive ? 'bg-white/[0.07] text-white' : 'text-slate-400 hover:bg-white/[0.04] hover:text-slate-200',
                    )}
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r bg-brand" />}
                        <span className={cn(isActive ? 'text-brand-fg' : 'text-slate-500 group-hover:text-slate-300')}>{i.icon}</span>
                        {i.label}
                        {i.to === '/events' && !!status?.counts.open_events && (
                          <span className="num ml-auto rounded-full bg-red-500/20 px-1.5 text-[11px] font-semibold text-red-300">{status.counts.open_events}</span>
                        )}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          );
        })}
      </nav>
      <div className="space-y-3">
        <ThemeSwitch />
        <SystemCard />
      </div>
    </div>
  );
}

function ThemeSwitch() {
  const { theme, setTheme } = useTheme();
  const opts = [
    { value: 'light' as const, label: 'Light', icon: <Sun className="h-3.5 w-3.5" /> },
    { value: 'dark' as const, label: 'Dark', icon: <Moon className="h-3.5 w-3.5" /> },
  ];
  return (
    <div role="radiogroup" aria-label="Colour theme" className="grid grid-cols-2 gap-1 rounded-xl border border-white/[0.06] bg-white/[0.03] p-1">
      {opts.map((o) => {
        const active = theme === o.value;
        return (
          <button key={o.value} role="radio" aria-checked={active} onClick={() => setTheme(o.value)}
            className={cn('flex items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium transition-colors',
              active ? 'bg-ink-850 text-white shadow-sm ring-1 ring-white/10' : 'text-slate-500 hover:text-slate-300')}>
            {o.icon}{o.label}
          </button>
        );
      })}
    </div>
  );
}

function SystemCard() {
  const { data } = useQuery(() => api.status(), [], { interval: 5000 });
  if (!data) return null;
  const modelColor = data.model_status === 'ready' ? '#34d399' : data.model_status === 'loading' ? '#facc15' : '#f87171';
  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-xs">
      <div className="mb-2 flex items-center justify-between">
        <span className="flex items-center gap-2 font-medium text-slate-300"><Cpu className="h-3.5 w-3.5" /> AI engine</span>
        <span className="flex items-center gap-1.5 text-slate-400"><LiveDot color={modelColor} pulse={data.model_status !== 'ready'} />{data.model_status}</span>
      </div>
      <Meter label="CPU" value={data.cpu_percent} />
      <Meter label="RAM" value={data.memory_percent} />
      <div className="mt-2 flex justify-between text-slate-500">
        <span>{data.running_cameras} camera{data.running_cameras === 1 ? '' : 's'} live</span>
        <span className="capitalize">{data.performance_mode} mode</span>
      </div>
    </div>
  );
}

function Meter({ label, value }: { label: string; value: number }) {
  const color = value > 85 ? 'bg-red-400' : value > 65 ? 'bg-amber-400' : 'bg-emerald-400';
  return (
    <div className="mt-1.5">
      <div className="mb-1 flex justify-between text-[11px] text-slate-500"><span>{label}</span><span className="num">{Math.round(value)}%</span></div>
      <div className="h-1 overflow-hidden rounded-full bg-white/[0.06]"><div className={cn('h-full rounded-full transition-all', color)} style={{ width: `${Math.min(100, value)}%` }} /></div>
    </div>
  );
}

function AlertsMenu() {
  const { items, unread, markRead, clear, sound, setSound, desktop, enableDesktop } = useAlerts();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  useEffect(() => {
    const onDoc = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, []);
  return (
    <div className="relative" ref={ref}>
      <Button variant="ghost" size="icon" aria-label="Alerts" onClick={() => { setOpen(!open); markRead(); }}
        className={cn(unread > 0 && 'text-red-300')}>
        {unread > 0 ? <BellRing className="h-[18px] w-[18px]" /> : <Bell className="h-[18px] w-[18px]" />}
        {unread > 0 && <span className="num absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-snow animate-pulse-ring">{unread}</span>}
      </Button>
      {open && (
        <div className="absolute right-0 top-11 z-40 w-[min(380px,calc(100vw-1.5rem))] overflow-hidden rounded-xl border border-white/10 bg-ink-800 shadow-2xl animate-fade-in">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
            <span className="text-sm font-semibold text-white">Live alerts</span>
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon" onClick={() => setSound(!sound)} title={sound ? 'Mute alert sound' : 'Enable alert sound'}>
                {sound ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
              </Button>
              {items.length > 0 && <Button variant="ghost" size="sm" onClick={clear}>Clear</Button>}
            </div>
          </div>
          {desktop === 'default' && (
            <button onClick={enableDesktop} className="flex w-full items-center gap-2 border-b border-white/[0.06] bg-brand/10 px-4 py-2.5 text-left text-xs text-brand-fg hover:bg-brand/15">
              <BellRing className="h-4 w-4" /> Turn on desktop notifications so alerts show even when this tab is hidden
            </button>
          )}
          <div className="max-h-[420px] overflow-y-auto">
            {items.length === 0 && <div className="px-4 py-10 text-center text-sm text-slate-500">No alerts since you opened the dashboard.</div>}
            {items.map((n, i) => (
              <button key={i} onClick={() => { setOpen(false); navigate(n.event_id ? `/events?id=${n.event_id}` : '/events'); }}
                className="flex w-full gap-3 border-b border-white/[0.04] px-4 py-3 text-left hover:bg-white/[0.03]">
                {n.snapshot ? <img src={n.snapshot} className="h-11 w-11 shrink-0 rounded-md object-cover" alt="" />
                  : <span className="mt-1 h-2 w-2 shrink-0 rounded-full" style={{ background: EVENT_COLOR[n.event_type] ?? '#94a3b8' }} />}
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-white">{n.title || eventLabel(n.event_type)}</div>
                  <div className="truncate text-xs text-slate-400">{[n.worker_name || 'Unidentified', n.zone_name, n.camera_name].filter(Boolean).join(' · ')}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">{timeAgo(n.timestamp)}{n.supervisors?.length ? ` · sent to ${n.supervisors.join(', ')}` : ''}</div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [pw, setPw] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const onDoc = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, []);
  if (!user) return null;
  const initials = (user.full_name || user.username).split(/\s+/).map((s) => s[0]).slice(0, 2).join('').toUpperCase();
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-lg py-1 pl-1 pr-2 hover:bg-white/[0.05]">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-brand to-amber-600 text-xs font-bold text-onbrand">{initials}</span>
        <span className="hidden text-left leading-tight sm:block">
          <span className="block text-sm font-medium text-white">{user.full_name || user.username}</span>
          <span className="block text-[11px] capitalize text-slate-500">{user.role}</span>
        </span>
        <ChevronDown className="h-4 w-4 text-slate-500" />
      </button>
      {open && (
        <div className="absolute right-0 top-11 z-40 w-52 overflow-hidden rounded-xl border border-white/10 bg-ink-800 p-1 shadow-2xl animate-fade-in">
          <button onClick={() => { setOpen(false); setPw(true); }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-white/[0.06]">
            <KeyRound className="h-4 w-4" /> Change password
          </button>
          <button onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-red-300 hover:bg-red-500/10">
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      )}
      <ChangePasswordModal open={pw || user.must_change_password} onClose={() => setPw(false)} forced={user.must_change_password} />
    </div>
  );
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const conn = useConnStatus();
  const location = useLocation();
  const { data: status } = useQuery(() => api.status(), [], { interval: 15000 });
  useEffect(() => setMobileOpen(false), [location.pathname]);

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-white/[0.05] bg-ink-950/60 lg:block">
        <Sidebar />
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-72 border-r border-white/10 bg-ink-900 animate-slide-in">
            <button className="absolute right-3 top-5 text-slate-400" onClick={() => setMobileOpen(false)}><X className="h-5 w-5" /></button>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-white/[0.05] bg-ink-900/80 px-4 backdrop-blur-md sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)}><Menu className="h-5 w-5" /></Button>
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <LiveDot color={conn === 'open' ? '#34d399' : conn === 'connecting' ? '#facc15' : '#f87171'} pulse={conn === 'open'} />
            <span className="hidden sm:inline">{conn === 'open' ? 'Real-time link active' : conn === 'connecting' ? 'Connecting…' : 'Offline - retrying'}</span>
          </div>
          {status && status.model_status !== 'ready' && (
            <Badge className={status.model_status === 'error' ? 'bg-red-500/15 text-red-300 ring-red-400/30' : 'bg-amber-500/15 text-amber-300 ring-amber-400/30'}>
              <Activity className="h-3 w-3" />
              {status.model_status === 'loading' ? 'AI models loading (first start optimises them for this CPU)…' : `AI error: ${status.model_error}`}
            </Badge>
          )}
          <div className="ml-auto flex items-center gap-1.5">
            <span className="mr-2 hidden items-center gap-1.5 text-xs text-slate-500 md:flex"><ShieldCheck className="h-3.5 w-3.5" /> v{status?.version ?? '—'}</span>
            <AlertsMenu />
            <UserMenu />
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1600px] p-4 sm:p-6 animate-fade-in" key={location.pathname}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
