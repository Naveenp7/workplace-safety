import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bone, Camera, Expand, Grid2x2, LayoutGrid, Map, Maximize2, Minimize2, Play, Square, Tag, Users } from 'lucide-react';
import { api } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Chip, Empty, LiveDot, PageHeader, Segmented, Skeleton } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { DEFAULT_OVERLAY, LiveView, type OverlayOptions } from '../components/live/LiveView';
import type { Camera as Cam, FrameMeta, LiveWorker } from '../lib/types';
import { SOURCE_LABEL, WORKER_STATUS, cn } from '../lib/format';

const OVERLAY_KEY = 'safetyai.overlay';

function WorkerList({ meta }: { meta?: FrameMeta }) {
  if (!meta) return <div className="p-4 text-xs text-slate-500">Waiting for data…</div>;
  if (!meta.workers.length) return <div className="p-4 text-xs text-slate-500">Nobody in view.</div>;
  return (
    <div className="divide-y divide-white/[0.04]">
      {meta.workers.map((w: LiveWorker) => {
        const st = w.fallen ? { label: 'FALL DETECTED', color: '#e879f9' } : WORKER_STATUS[w.status] ?? { label: w.status, color: '#94a3b8' };
        return (
          <div key={w.id} className="flex items-center gap-3 px-4 py-2.5">
            <span className="h-8 w-1 rounded-full" style={{ background: st.color }} />
            <div className="min-w-0 flex-1">
              <div className={cn('truncate text-sm font-medium', w.name ? 'text-ident' : 'text-white')}>{w.name || `Unidentified #${w.id}`}</div>
              <div className="truncate text-[11px] text-slate-400">
                {[w.posture && w.posture !== 'unknown' ? w.posture : null, w.zones.join(', ') || null].filter(Boolean).join(' · ') || '—'}
              </div>
            </div>
            <div className="flex flex-col items-end gap-1">
              <span className="text-[11px] font-semibold" style={{ color: st.color }}>{st.label}</span>
              <div className="flex gap-1">
                <PPEPill label="Helmet" worn={w.helmet?.worn} />
                <PPEPill label="Vest" worn={w.vest?.worn} />
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function PPEPill({ label, worn }: { label: string; worn: boolean | null | undefined }) {
  const cls = worn === true ? 'bg-emerald-500/15 text-emerald-300' : worn === false ? 'bg-red-500/15 text-red-300' : 'bg-white/5 text-slate-500';
  return <span className={cn('rounded px-1.5 py-0.5 text-[10px] font-medium', cls)}>{label}{worn === true ? ' ✓' : worn === false ? ' ✗' : ' ?'}</span>;
}

function Tile({ cam, overlay, focused, onFocus, onToggle, canControl }: {
  cam: Cam; overlay: OverlayOptions; focused: boolean; onFocus: () => void; onToggle: () => void; canControl: boolean;
}) {
  const [meta, setMeta] = useState<FrameMeta>();
  const last = useRef(0);
  const ref = useRef<HTMLDivElement>(null);
  const onMeta = useCallback((m: FrameMeta) => {
    const now = Date.now();
    if (now - last.current > 500) {
      last.current = now;
      setMeta(m);
    }
  }, []);
  const counts = meta?.counts;
  const alert = (counts?.violations ?? 0) > 0 || meta?.workers.some((w) => w.fallen);

  return (
    <Card className={cn('flex flex-col overflow-hidden', alert && 'ring-1 ring-red-400/40')}>
      <div className="flex items-center gap-3 border-b border-white/[0.05] px-4 py-2.5">
        <LiveDot color={cam.live.running ? (alert ? '#f87171' : '#34d399') : '#64748b'} pulse={cam.live.running} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-white">{cam.name}</div>
          <div className="truncate text-[11px] text-slate-500">{cam.location || SOURCE_LABEL[cam.source_type]}</div>
        </div>
        {counts && cam.live.running && (
          <div className="hidden items-center gap-1.5 sm:flex">
            <Badge dot="#38bdf8">{counts.workers ?? 0} people</Badge>
            <Badge dot="#34d399">{counts.compliant ?? 0} OK</Badge>
            {!!counts.violations && <Badge className="bg-red-500/15 text-red-300 ring-red-400/30" dot="#f87171">{counts.violations} no PPE</Badge>}
          </div>
        )}
        {canControl && (
          <Button size="icon" variant="ghost" onClick={onToggle} title={cam.live.running ? 'Stop camera' : 'Start camera'}>
            {cam.live.running ? <Square className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          </Button>
        )}
        <Button size="icon" variant="ghost" onClick={onFocus} title={focused ? 'Back to grid' : 'Focus'}>
          {focused ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
        </Button>
        <Button size="icon" variant="ghost" title="Full screen" onClick={() => ref.current?.requestFullscreen?.()}>
          <Expand className="h-4 w-4" />
        </Button>
      </div>
      <div className={cn('flex flex-1', focused ? 'flex-col lg:flex-row' : 'flex-col')}>
        <div ref={ref} className="dark relative flex-1 bg-black">
          {cam.live.running ? <LiveView cameraId={cam.id} overlay={overlay} onMeta={onMeta} className="aspect-video h-full w-full" />
            : (
              <div className="grid aspect-video place-items-center text-center text-sm text-slate-500">
                <div>
                  <Camera className="mx-auto mb-2 h-6 w-6" />
                  {cam.live.error ? <span className="text-red-300">{cam.live.error}</span> : 'Camera stopped'}
                </div>
              </div>
            )}
        </div>
        {focused && (
          <div className="w-full shrink-0 border-t border-white/[0.05] lg:w-80 lg:border-l lg:border-t-0">
            <div className="flex items-center gap-2 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-400"><Users className="h-3.5 w-3.5" /> People in view</div>
            <WorkerList meta={meta} />
            {meta?.timings && (
              <div className="border-t border-white/[0.05] px-4 py-3 font-mono text-[10px] text-slate-500">
                {Object.entries(meta.timings).map(([k, v]) => `${k} ${Math.round(v)}ms`).join(' · ')}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

export default function Live() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const toast = useToast();
  const cams = useQuery(() => api.cameras(), [], { interval: 5000 });
  const [layout, setLayout] = useState<1 | 2 | 3>(2);
  const [focus, setFocus] = useState<number | null>(null);
  const [overlay, setOverlay] = useState<OverlayOptions>(() => {
    try {
      return { ...DEFAULT_OVERLAY, ...JSON.parse(localStorage.getItem(OVERLAY_KEY) || '{}') };
    } catch {
      return DEFAULT_OVERLAY;
    }
  });
  useEffect(() => localStorage.setItem(OVERLAY_KEY, JSON.stringify(overlay)), [overlay]);

  const list = cams.data ?? [];
  const shown = useMemo(() => (focus ? list.filter((c) => c.id === focus) : list), [list, focus]);

  const toggle = async (c: Cam) => {
    try {
      if (c.live.running) await api.stopCamera(c.id);
      else await api.startCamera(c.id);
      cams.refetch(true);
    } catch (e) {
      toast.error('Camera action failed', (e as Error).message);
    }
  };

  return (
    <>
      <PageHeader
        title="Live view"
        subtitle="Real-time AI monitoring of every camera"
        actions={<>
          <div className="flex flex-wrap gap-1.5">
            <Chip active={overlay.boxes} onClick={() => setOverlay({ ...overlay, boxes: !overlay.boxes })}><span className="flex items-center gap-1"><Square className="h-3 w-3" /> Boxes</span></Chip>
            <Chip active={overlay.labels} onClick={() => setOverlay({ ...overlay, labels: !overlay.labels })}><span className="flex items-center gap-1"><Tag className="h-3 w-3" /> Labels</span></Chip>
            <Chip active={overlay.skeleton} onClick={() => setOverlay({ ...overlay, skeleton: !overlay.skeleton })}><span className="flex items-center gap-1"><Bone className="h-3 w-3" /> Pose</span></Chip>
            <Chip active={overlay.zones} onClick={() => setOverlay({ ...overlay, zones: !overlay.zones })}><span className="flex items-center gap-1"><Map className="h-3 w-3" /> Zones</span></Chip>
          </div>
          {!focus && (
            <Segmented value={layout} onChange={setLayout} options={[
              { value: 1, label: <Square className="h-3.5 w-3.5" /> },
              { value: 2, label: <Grid2x2 className="h-3.5 w-3.5" /> },
              { value: 3, label: <LayoutGrid className="h-3.5 w-3.5" /> },
            ]} />
          )}
        </>}
      />
      {cams.loading && !cams.data ? (
        <div className="grid gap-4 md:grid-cols-2"><Skeleton className="aspect-video" /><Skeleton className="aspect-video" /></div>
      ) : list.length === 0 ? (
        <Card><Empty icon={<Camera className="h-5 w-5" />} title="No cameras yet" text="Add your first camera to start monitoring."
          action={<Button variant="primary" onClick={() => navigate('/cameras')}>Add camera</Button>} /></Card>
      ) : (
        <div className={cn('grid gap-4', !focus && layout === 2 && 'lg:grid-cols-2', !focus && layout === 3 && 'md:grid-cols-2 2xl:grid-cols-3')}>
          {shown.map((c) => (
            <Tile key={c.id} cam={c} overlay={overlay} focused={focus === c.id} canControl={can('admin', 'supervisor')}
              onFocus={() => setFocus(focus === c.id ? null : c.id)} onToggle={() => toggle(c)} />
          ))}
        </div>
      )}
      <p className="mt-4 text-xs text-slate-500">
        Colours: <span className="text-emerald-300">green</span> full PPE · <span className="text-orange-300">orange</span> one item missing ·{' '}
        <span className="text-red-300">red</span> helmet and vest missing · <span className="text-slate-300">grey</span> still checking ·{' '}
        <span className="text-fuchsia-300">pink</span> fall · <span className="text-violet-300">purple name</span> recognised face.
      </p>
    </>
  );
}
