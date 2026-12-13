import { AlertTriangle, Ban, Box, PersonStanding, ShieldAlert } from 'lucide-react';
import type { SafetyEvent } from '../lib/types';
import { EVENT_COLOR, cn, eventLabel, timeAgo } from '../lib/format';
import { SeverityBadge, StatusBadge } from './ui';

export const EVENT_ICON: Record<string, JSX.Element> = {
  ppe_violation: <ShieldAlert className="h-4 w-4" />,
  restricted_area: <Ban className="h-4 w-4" />,
  fall_detected: <AlertTriangle className="h-4 w-4" />,
  unsafe_posture: <PersonStanding className="h-4 w-4" />,
  obstacle_detected: <Box className="h-4 w-4" />,
};

export function EventThumb({ ev, className }: { ev: SafetyEvent; className?: string }) {
  const src = ev.crop_path || ev.snapshot_path;
  const color = EVENT_COLOR[ev.event_type] ?? '#94a3b8';
  return (
    <div className={cn('relative shrink-0 overflow-hidden rounded-lg bg-ink-950 ring-1 ring-white/10', className ?? 'h-12 w-12')}>
      {src ? <img src={src} alt="" loading="lazy" className="h-full w-full object-cover" />
        : <div className="grid h-full w-full place-items-center" style={{ color }}>{EVENT_ICON[ev.event_type]}</div>}
      <span className="absolute bottom-0 left-0 right-0 h-0.5" style={{ background: color }} />
    </div>
  );
}

export function EventRow({ ev, onClick, compact }: { ev: SafetyEvent; onClick?: () => void; compact?: boolean }) {
  const who = ev.worker_name || (ev.event_type === 'obstacle_detected' ? (ev.details?.object ?? 'Object') : 'Unidentified worker');
  return (
    <button onClick={onClick} className="group flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-white/[0.03]">
      <EventThumb ev={ev} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium text-white">{ev.title || eventLabel(ev.event_type)}</span>
          {!compact && <SeverityBadge severity={ev.severity} />}
        </div>
        <div className="mt-0.5 truncate text-xs text-slate-400">
          <span className={cn(ev.worker_name && 'text-ident')}>{who}</span>
          {ev.zone_name && <> · {ev.zone_name}</>}
          {ev.camera_name && <> · {ev.camera_name}</>}
        </div>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        <span className="text-[11px] text-slate-500">{timeAgo(ev.timestamp)}</span>
        <StatusBadge status={ev.status} />
      </div>
    </button>
  );
}
