import { formatDistanceToNowStrict, format } from 'date-fns';
import type { EventType, Severity } from './types';

export function cn(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(' ');
}

export const EVENT_LABEL: Record<string, string> = {
  ppe_violation: 'PPE violation',
  restricted_area: 'Restricted area',
  fall_detected: 'Fall detected',
  unsafe_posture: 'Unsafe posture',
  obstacle_detected: 'Walkway obstruction',
  test: 'Test alert',
};

export const EVENT_COLOR: Record<string, string> = {
  ppe_violation: '#fb923c',
  restricted_area: '#f87171',
  fall_detected: '#e879f9',
  unsafe_posture: '#38bdf8',
  obstacle_detected: '#facc15',
};

export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: 'bg-fuchsia-500/15 text-fuchsia-300 ring-fuchsia-400/30',
  high: 'bg-red-500/15 text-red-300 ring-red-400/30',
  medium: 'bg-orange-500/15 text-orange-300 ring-orange-400/30',
  low: 'bg-sky-500/15 text-sky-300 ring-sky-400/30',
};

export const STATUS_STYLE: Record<string, string> = {
  open: 'bg-red-500/10 text-red-300 ring-red-400/25',
  acknowledged: 'bg-amber-500/10 text-amber-300 ring-amber-400/25',
  resolved: 'bg-emerald-500/10 text-emerald-300 ring-emerald-400/25',
  false_alarm: 'bg-slate-500/10 text-slate-300 ring-slate-400/25',
};

export const WORKER_STATUS: Record<string, { label: string; color: string }> = {
  compliant: { label: 'PPE OK', color: '#34d399' },
  verifying: { label: 'Checking…', color: '#94a3b8' },
  helmet_missing: { label: 'No helmet', color: '#fb923c' },
  vest_missing: { label: 'No vest', color: '#fb923c' },
  violation: { label: 'No helmet & vest', color: '#f87171' },
  not_required: { label: 'PPE not required', color: '#64748b' },
};

export const ZONE_TYPES: Record<string, { label: string; color: string; help: string }> = {
  ppe_required: { label: 'PPE required', color: '#facc15', help: 'Workers inside must wear the selected PPE. Alerts name this zone.' },
  restricted: { label: 'Restricted / no entry', color: '#f87171', help: 'Alert when anyone not on the authorised list enters.' },
  walkway: { label: 'Walkway / keep clear', color: '#38bdf8', help: 'Alert when an object blocks this area for too long.' },
  work_area: { label: 'Work area', color: '#a78bfa', help: 'Labels where a worker is - used in alerts and analytics.' },
};

export const SOURCE_LABEL: Record<string, string> = {
  webcam: 'USB / laptop webcam',
  ip: 'Phone / IP camera (HTTP)',
  rtsp: 'CCTV / RTSP stream',
  file: 'Video file',
  browser: 'Phone browser',
};

export function timeAgo(iso?: string | null) {
  if (!iso) return '—';
  try {
    return formatDistanceToNowStrict(new Date(iso), { addSuffix: true });
  } catch {
    return '—';
  }
}

export function fmtTime(iso?: string | null, pattern = 'dd MMM yyyy, HH:mm:ss') {
  if (!iso) return '—';
  try {
    return format(new Date(iso), pattern);
  } catch {
    return '—';
  }
}

export function fmtDuration(seconds: number) {
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  return `${m}m`;
}

export function eventLabel(t: EventType | string) {
  return EVENT_LABEL[t] ?? t.replace(/_/g, ' ');
}
