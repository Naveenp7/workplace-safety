import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Camera, Eraser, Map, MousePointer2, Pencil, Plus, RefreshCw, Save, Trash2, Undo2 } from 'lucide-react';
import { api, getToken } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, CardHeader, Chip, Empty, Field, Input, PageHeader, Select, Spinner, Toggle } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import type { Point, Zone, ZoneType } from '../lib/types';
import { ZONE_TYPES, cn } from '../lib/format';

interface Draft {
  id?: number;
  name: string;
  zone_type: ZoneType;
  points: Point[];
  color: string;
  is_active: boolean;
  persistence_seconds: number;
  detection_threshold: number;
  authorized_workers: number[];
  required_ppe: string[];
}

const newDraft = (n: number): Draft => ({
  name: `Zone ${n}`, zone_type: 'ppe_required', points: [], color: ZONE_TYPES.ppe_required.color, is_active: true,
  persistence_seconds: 5, detection_threshold: 0.3, authorized_workers: [], required_ppe: ['helmet', 'vest'],
});

function useSnapshot(cameraId: number | null) {
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const load = useCallback(async () => {
    if (!cameraId) return;
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`/api/cameras/${cameraId}/snapshot`, { headers: { Authorization: `Bearer ${getToken()}` } });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail || 'Camera unavailable');
      const url = URL.createObjectURL(await res.blob());
      setSrc((old) => { if (old) URL.revokeObjectURL(old); return url; });
    } catch (e) {
      setError((e as Error).message);
      setSrc(null);
    } finally {
      setLoading(false);
    }
  }, [cameraId]);
  useEffect(() => { load(); }, [load]);
  return { src, error, loading, reload: load };
}

function Editor({ src, zones, draft, selectedId, onAddPoint, onMovePoint, onSelect }: {
  src: string; zones: Zone[]; draft: Draft | null; selectedId?: number;
  onAddPoint: (p: Point) => void; onMovePoint: (i: number, p: Point) => void; onSelect: (z: Zone) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<number | null>(null);
  const [aspect, setAspect] = useState(16 / 9);

  const toPoint = (e: { clientX: number; clientY: number }): Point => {
    const r = box.current!.getBoundingClientRect();
    return {
      x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)),
      y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)),
    };
  };

  useEffect(() => {
    if (drag === null) return;
    const move = (e: PointerEvent) => onMovePoint(drag, toPoint(e));
    const up = () => setDrag(null);
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
  }, [drag, onMovePoint]);

  const poly = (pts: Point[]) => pts.map((p) => `${p.x * 1000},${p.y * 1000 / aspect}`).join(' ');
  const H = 1000 / aspect;

  return (
    // the box takes exactly the image's aspect ratio, so normalised coordinates map 1:1 onto the camera frame
    <div ref={box} className="dark relative w-full select-none overflow-hidden rounded-xl bg-black ring-1 ring-white/10" style={{ aspectRatio: String(aspect) }}>
      <img src={src} alt="Camera view" className="absolute inset-0 h-full w-full" draggable={false}
        onLoad={(e) => setAspect(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight || 16 / 9)} />
      <svg viewBox={`0 0 1000 ${H}`} className={cn('absolute inset-0 h-full w-full', draft ? 'cursor-crosshair' : 'cursor-default')}
        onPointerDown={(e) => { if (draft) onAddPoint(toPoint(e)); }}>
        {zones.filter((z) => z.id !== draft?.id).map((z) => (
          <g key={z.id} pointerEvents={draft ? 'none' : undefined} onPointerDown={(e) => { e.stopPropagation(); onSelect(z); }} className="cursor-pointer">
            <polygon points={poly(z.points)} fill={`${z.color}${z.id === selectedId ? '40' : '22'}`} stroke={z.color} strokeWidth={z.id === selectedId ? 3 : 2}
              strokeDasharray={z.is_active ? undefined : '8 6'} />
            <text x={z.points[0].x * 1000 + 8} y={z.points[0].y * H + 24} fill="white" fontSize={20} fontWeight={600}
              style={{ paintOrder: 'stroke', stroke: 'rgba(0,0,0,0.7)', strokeWidth: 4 }}>{z.name}</text>
          </g>
        ))}
        {draft && draft.points.length > 0 && (
          <g pointerEvents="none">
            <polygon points={poly(draft.points)} fill={`${draft.color}33`} stroke={draft.color} strokeWidth={3} />
          </g>
        )}
        {draft?.points.map((p, i) => (
          <circle key={i} cx={p.x * 1000} cy={p.y * H} r={i === 0 ? 11 : 9} fill={i === 0 ? draft.color : '#0a0e16'} stroke={draft.color} strokeWidth={3}
            className="cursor-grab" onPointerDown={(e) => { e.stopPropagation(); setDrag(i); }} />
        ))}
      </svg>
      {draft && draft.points.length < 3 && (
        <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-black/70 px-3 py-1.5 text-xs text-white backdrop-blur">
          <MousePointer2 className="mr-1 inline h-3 w-3" /> Click on the image to place corners ({draft.points.length}/3 minimum) · drag a corner to adjust
        </div>
      )}
    </div>
  );
}

export default function Zones() {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const cams = useQuery(() => api.cameras(), []);
  const workers = useQuery(() => api.workers(), []);
  const [cameraId, setCameraId] = useState<number | null>(null);
  useEffect(() => {
    if (!cameraId && cams.data?.length) setCameraId(cams.data[0].id);
  }, [cams.data, cameraId]);
  const zones = useQuery(() => (cameraId ? api.zones(cameraId) : Promise.resolve([])), [cameraId]);
  const snap = useSnapshot(cameraId);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const staff = can('admin', 'supervisor');

  const addPoint = useCallback((p: Point) => setDraft((d) => (d ? { ...d, points: [...d.points, p] } : d)), []);
  const movePoint = useCallback((i: number, p: Point) => setDraft((d) => (d ? { ...d, points: d.points.map((q, j) => (j === i ? p : q)) } : d)), []);
  const edit = (z: Zone) => {
    if (!staff) return;
    setDraft({ id: z.id, name: z.name, zone_type: z.zone_type, points: z.points, color: z.color, is_active: z.is_active,
      persistence_seconds: z.persistence_seconds, detection_threshold: z.detection_threshold,
      authorized_workers: z.authorized_workers, required_ppe: z.required_ppe });
  };

  const save = async () => {
    if (!draft || !cameraId) return;
    if (draft.points.length < 3) return toast.error('Place at least 3 corners');
    setSaving(true);
    try {
      const body = { ...draft, camera_id: cameraId };
      if (draft.id) await api.updateZone(draft.id, body);
      else await api.createZone(body);
      toast.success('Zone saved', 'Active immediately on the live camera.');
      setDraft(null);
      zones.refetch(true);
    } catch (e) {
      toast.error('Could not save zone', (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (z: Zone) => {
    if (!(await confirm({ title: `Delete zone “${z.name}”?`, danger: true, confirmLabel: 'Delete' }))) return;
    await api.deleteZone(z.id);
    if (draft?.id === z.id) setDraft(null);
    zones.refetch(true);
  };

  const list = zones.data ?? [];
  const selectedCam = useMemo(() => cams.data?.find((c) => c.id === cameraId), [cams.data, cameraId]);

  if (cams.data && !cams.data.length) {
    return (
      <>
        <PageHeader title="Safety zones" />
        <Card><Empty icon={<Camera className="h-5 w-5" />} title="Add a camera first" text="Zones are drawn on top of a camera's view." /></Card>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Safety zones" subtitle="Draw areas on the camera view: PPE-required areas, no-entry zones, walkways to keep clear"
        actions={<>
          <Select className="w-52" value={cameraId ?? ''} onChange={(e) => { setCameraId(Number(e.target.value)); setDraft(null); }}>
            {cams.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
          <Button icon={<RefreshCw className="h-4 w-4" />} onClick={snap.reload} loading={snap.loading}>Refresh image</Button>
          {staff && !draft && <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setDraft(newDraft(list.length + 1))}>New zone</Button>}
        </>} />

      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <Card className="self-start p-3">
          {snap.src ? (
            <Editor src={snap.src} zones={list} draft={draft} selectedId={draft?.id} onAddPoint={addPoint} onMovePoint={movePoint} onSelect={edit} />
          ) : (
            <div className="grid aspect-video place-items-center rounded-xl bg-ink-950 text-center text-sm text-slate-400">
              {snap.loading ? <Spinner /> : (
                <div className="space-y-3">
                  <p>{snap.error || 'No image'}</p>
                  <p className="text-xs text-slate-500">{selectedCam?.live.running ? 'Waiting for the first frame…' : 'Start the camera to see its view.'}</p>
                  <Button size="sm" onClick={snap.reload}>Try again</Button>
                </div>
              )}
            </div>
          )}
        </Card>

        <div className="space-y-4">
          {draft ? (
            <Card className="animate-fade-in">
              <CardHeader title={draft.id ? 'Edit zone' : 'New zone'} icon={<Pencil className="h-4 w-4" />}
                action={<div className="flex gap-1">
                  <Button size="icon" variant="ghost" title="Undo last corner" onClick={() => setDraft({ ...draft, points: draft.points.slice(0, -1) })}><Undo2 className="h-4 w-4" /></Button>
                  <Button size="icon" variant="ghost" title="Clear corners" onClick={() => setDraft({ ...draft, points: [] })}><Eraser className="h-4 w-4" /></Button>
                </div>} />
              <div className="space-y-4 p-5">
                <Field label="Name"><Input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} placeholder="e.g. Scaffold area" /></Field>
                <div>
                  <span className="label">Zone type</span>
                  <div className="grid grid-cols-2 gap-2">
                    {(Object.keys(ZONE_TYPES) as ZoneType[]).map((t) => (
                      <button key={t} onClick={() => setDraft({ ...draft, zone_type: t, color: ZONE_TYPES[t].color })}
                        className={cn('rounded-lg border px-3 py-2 text-left text-xs font-medium transition',
                          draft.zone_type === t ? 'border-white/30 bg-white/[0.06] text-white' : 'border-white/[0.07] text-slate-400 hover:text-slate-200')}>
                        <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: ZONE_TYPES[t].color }} />{ZONE_TYPES[t].label}
                      </button>
                    ))}
                  </div>
                  <p className="mt-2 text-xs text-slate-500">{ZONE_TYPES[draft.zone_type].help}</p>
                </div>
                {draft.zone_type === 'ppe_required' && (
                  <div>
                    <span className="label">PPE required here</span>
                    <div className="flex gap-2">
                      {['helmet', 'vest'].map((item) => (
                        <Chip key={item} active={draft.required_ppe.includes(item)} onClick={() => setDraft({
                          ...draft, required_ppe: draft.required_ppe.includes(item) ? draft.required_ppe.filter((x) => x !== item) : [...draft.required_ppe, item],
                        })}>{item === 'helmet' ? 'Helmet' : 'Safety vest'}</Chip>
                      ))}
                    </div>
                  </div>
                )}
                {draft.zone_type === 'restricted' && (
                  <div>
                    <span className="label">Authorised workers (no alert for them)</span>
                    <div className="flex max-h-32 flex-wrap gap-1.5 overflow-y-auto">
                      {(workers.data ?? []).map((w) => (
                        <Chip key={w.id} active={draft.authorized_workers.includes(w.id)} onClick={() => setDraft({
                          ...draft, authorized_workers: draft.authorized_workers.includes(w.id) ? draft.authorized_workers.filter((x) => x !== w.id) : [...draft.authorized_workers, w.id],
                        })}>{w.name}</Chip>
                      ))}
                      {!workers.data?.length && <p className="text-xs text-slate-500">Enrol workers' faces to authorise them.</p>}
                    </div>
                  </div>
                )}
                {draft.zone_type === 'walkway' && (
                  <div className="grid grid-cols-2 gap-3">
                    <Field label={`Alert after ${draft.persistence_seconds}s`}>
                      <input type="range" min={1} max={120} value={draft.persistence_seconds} onChange={(e) => setDraft({ ...draft, persistence_seconds: Number(e.target.value) })} className="w-full" />
                    </Field>
                    <Field label={`Overlap ${Math.round(draft.detection_threshold * 100)}%`}>
                      <input type="range" min={5} max={90} value={draft.detection_threshold * 100} onChange={(e) => setDraft({ ...draft, detection_threshold: Number(e.target.value) / 100 })} className="w-full" />
                    </Field>
                  </div>
                )}
                <div className="flex items-center justify-between">
                  <Toggle checked={draft.is_active} onChange={(v) => setDraft({ ...draft, is_active: v })} label="Active" />
                  <input type="color" value={draft.color} onChange={(e) => setDraft({ ...draft, color: e.target.value })} className="h-8 w-10 cursor-pointer rounded border border-white/10 bg-transparent" title="Colour" />
                </div>
                <div className="flex gap-2 pt-1">
                  <Button variant="ghost" onClick={() => setDraft(null)}>Cancel</Button>
                  <Button variant="primary" className="flex-1" loading={saving} disabled={draft.points.length < 3} icon={<Save className="h-4 w-4" />} onClick={save}>Save zone</Button>
                </div>
              </div>
            </Card>
          ) : null}

          <Card>
            <CardHeader title={`Zones on ${selectedCam?.name ?? 'camera'}`} subtitle={staff ? 'Click a zone (here or on the image) to edit it' : undefined} icon={<Map className="h-4 w-4" />} />
            <div className="divide-y divide-white/[0.04]">
              {list.length === 0 && <Empty icon={<Map className="h-5 w-5" />} title="No zones yet" text="Without zones, PPE is checked on everyone the camera sees." />}
              {list.map((z) => (
                <div key={z.id} className={cn('flex items-center gap-3 px-4 py-3', draft?.id === z.id && 'bg-white/[0.04]')}>
                  <span className="h-8 w-1.5 rounded-full" style={{ background: z.color }} />
                  <button className="min-w-0 flex-1 text-left" onClick={() => edit(z)}>
                    <div className="truncate text-sm font-medium text-white">{z.name}</div>
                    <div className="text-xs text-slate-400">{ZONE_TYPES[z.zone_type]?.label}{z.zone_type === 'ppe_required' && z.required_ppe.length ? ` · ${z.required_ppe.join(' + ')}` : ''}</div>
                  </button>
                  {!z.is_active && <Badge>off</Badge>}
                  {staff && <Button size="icon" variant="ghost" className="text-red-300" onClick={() => remove(z)}><Trash2 className="h-4 w-4" /></Button>}
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
