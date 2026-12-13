import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CheckCheck, CheckCircle2, ChevronLeft, ChevronRight, Download, Eye, Filter, Search, ShieldAlert, Trash2, XCircle } from 'lucide-react';
import { api, authUrl, qs } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAlerts } from '../lib/alerts';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Drawer, Empty, Input, PageHeader, Select, SeverityBadge, Skeleton, Spinner, StatusBadge, Textarea } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import { EVENT_ICON, EventThumb } from '../components/EventRow';
import type { SafetyEvent } from '../lib/types';
import { EVENT_COLOR, EVENT_LABEL, cn, eventLabel, fmtTime, timeAgo } from '../lib/format';

const PAGE = 25;

function EventDetail({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const { data: ev, loading, refetch } = useQuery(() => api.event(id), [id]);
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [showFull, setShowFull] = useState(true);
  useEffect(() => setNotes(ev?.notes ?? ''), [ev?.id, ev?.notes]);

  const update = async (status?: string) => {
    if (!ev) return;
    setBusy(status ?? 'notes');
    try {
      await api.updateEvent(ev.id, { status, notes });
      toast.success(status ? `Marked as ${status.replace('_', ' ')}` : 'Notes saved');
      refetch(true);
      onChanged();
    } catch (e) {
      toast.error('Update failed', (e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    if (!ev || !(await confirm({ title: 'Delete event?', text: 'The event and its snapshots are permanently deleted.', danger: true, confirmLabel: 'Delete' }))) return;
    await api.deleteEvent(ev.id);
    onChanged();
    onClose();
  };

  const canEdit = can('admin', 'supervisor');
  return (
    <Drawer open onClose={onClose} width="max-w-2xl" title={ev ? <span className="flex items-center gap-2"><span style={{ color: EVENT_COLOR[ev.event_type] }}>{EVENT_ICON[ev.event_type]}</span>{ev.title}</span> : 'Event'}>
      {loading && !ev ? <div className="grid h-40 place-items-center"><Spinner /></div> : ev && (
        <div className="space-y-5 p-5">
          {(ev.snapshot_path || ev.crop_path) && (
            <div className="space-y-2">
              <div className="dark relative overflow-hidden rounded-xl bg-black ring-1 ring-white/10">
                <img src={(showFull ? ev.snapshot_path : ev.crop_path) || ev.snapshot_path || ev.crop_path || ''} alt="Event snapshot" className="max-h-[420px] w-full object-contain" />
              </div>
              {ev.snapshot_path && ev.crop_path && (
                <div className="flex gap-2">
                  <Button size="sm" variant={showFull ? 'primary' : 'secondary'} onClick={() => setShowFull(true)}>Full scene</Button>
                  <Button size="sm" variant={!showFull ? 'primary' : 'secondary'} onClick={() => setShowFull(false)}>Close-up</Button>
                  <a href={(showFull ? ev.snapshot_path : ev.crop_path) ?? '#'} target="_blank" rel="noreferrer" className="ml-auto"><Button size="sm" variant="ghost" icon={<Eye className="h-3.5 w-3.5" />}>Open</Button></a>
                </div>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={ev.severity} />
            <StatusBadge status={ev.status} />
            <Badge>{eventLabel(ev.event_type)}</Badge>
            {ev.details?.missing?.map((m: string) => <Badge key={m} className="bg-orange-500/15 text-orange-300 ring-orange-400/30">no {m}</Badge>)}
          </div>
          <p className="text-sm leading-relaxed text-slate-300">{ev.description}</p>

          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 text-sm">
            {[
              ['Worker', ev.worker_name || 'Unidentified'],
              ['Zone', ev.zone_name || '—'],
              ['Camera', ev.camera_name || '—'],
              ['Time', fmtTime(ev.timestamp)],
              ['Confidence', ev.confidence ? `${Math.round(ev.confidence * 100)}%` : '—'],
              ['Track', ev.track_id != null ? `#${ev.track_id}` : '—'],
              ...(ev.details?.seconds ? [['Duration', `${Number(ev.details.seconds).toFixed(0)} s`]] : []),
              ...(ev.details?.object ? [['Object', ev.details.object]] : []),
              ...(ev.details?.posture ? [['Posture', ev.details.posture]] : []),
              ...(ev.acknowledged_at ? [['Acknowledged', `${fmtTime(ev.acknowledged_at, 'dd MMM HH:mm')}${ev.handled_by ? ` by ${ev.handled_by}` : ''}`]] : []),
              ...(ev.resolved_at ? [['Resolved', fmtTime(ev.resolved_at, 'dd MMM HH:mm')]] : []),
            ].map(([k, v]) => (
              <div key={k as string}><dt className="text-[11px] uppercase tracking-wide text-slate-500">{k}</dt><dd className="mt-0.5 text-slate-200">{v}</dd></div>
            ))}
          </dl>

          {canEdit && (
            <div className="space-y-3">
              <label className="block">
                <span className="label">Supervisor notes</span>
                <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g. Spoke to worker, helmet issued from store." />
              </label>
              <div className="flex flex-wrap gap-2">
                {ev.status === 'open' && <Button variant="secondary" loading={busy === 'acknowledged'} icon={<Eye className="h-4 w-4" />} onClick={() => update('acknowledged')}>Acknowledge</Button>}
                {ev.status !== 'resolved' && <Button variant="success" loading={busy === 'resolved'} icon={<CheckCircle2 className="h-4 w-4" />} onClick={() => update('resolved')}>Resolve</Button>}
                {ev.status !== 'false_alarm' && <Button variant="ghost" loading={busy === 'false_alarm'} icon={<XCircle className="h-4 w-4" />} onClick={() => update('false_alarm')}>False alarm</Button>}
                <Button variant="ghost" loading={busy === 'notes'} onClick={() => update()}>Save notes</Button>
                {can('admin') && <Button variant="danger" className="ml-auto" icon={<Trash2 className="h-4 w-4" />} onClick={remove}>Delete</Button>}
              </div>
            </div>
          )}

          <div>
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Notifications sent</h4>
            {ev.notifications?.length ? (
              <div className="divide-y divide-white/[0.05] rounded-xl border border-white/[0.06]">
                {ev.notifications.map((n) => (
                  <div key={n.id} className="flex items-center gap-3 px-3 py-2 text-xs">
                    <Badge className={n.status === 'sent' ? 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/30' : 'bg-red-500/15 text-red-300 ring-red-400/30'}>{n.status}</Badge>
                    <span className="font-medium capitalize text-slate-200">{n.channel.replace('_', ' ')}</span>
                    <span className="truncate text-slate-400">{n.recipient}</span>
                    {n.error && <span className="truncate text-red-300" title={n.error}>{n.error}</span>}
                    <span className="ml-auto shrink-0 text-slate-500">{fmtTime(n.created_at, 'HH:mm:ss')}</span>
                  </div>
                ))}
              </div>
            ) : <p className="text-xs text-slate-500">None yet - add supervisors under “Supervisors &amp; alerts”.</p>}
          </div>
        </div>
      )}
    </Drawer>
  );
}

export default function Events() {
  const [params, setParams] = useSearchParams();
  const { eventsVersion } = useAlerts();
  const { can } = useAuth();
  const toast = useToast();
  const [type, setType] = useState('');
  const [severity, setSeverity] = useState('');
  const [status, setStatus] = useState('');
  const [cameraId, setCameraId] = useState('');
  const [q, setQ] = useState('');
  const [qDebounced, setQDebounced] = useState('');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const cams = useQuery(() => api.cameras(), []);

  useEffect(() => {
    const t = window.setTimeout(() => setQDebounced(q), 300);
    return () => window.clearTimeout(t);
  }, [q]);
  useEffect(() => setPage(0), [type, severity, status, cameraId, qDebounced]);

  const filters = { type, severity, status, camera_id: cameraId, q: qDebounced };
  const list = useQuery(() => api.events({ ...filters, skip: page * PAGE, limit: PAGE }), [type, severity, status, cameraId, qDebounced, page]);
  useEffect(() => {
    if (eventsVersion) list.refetch(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventsVersion]);

  const openId = Number(params.get('id')) || null;
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const items = list.data?.items ?? [];

  const toggleSel = (id: number) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const bulk = async (st: string) => {
    await api.bulkEvents([...selected], st);
    toast.success(`${selected.size} events marked as ${st.replace('_', ' ')}`);
    setSelected(new Set());
    list.refetch(true);
  };

  return (
    <>
      <PageHeader
        title="Safety events"
        subtitle={`${total} event${total === 1 ? '' : 's'} match the filters`}
        actions={<a href={authUrl(`/events/export.csv${qs(filters)}`)}><Button icon={<Download className="h-4 w-4" />}>Export CSV</Button></a>}
      />
      <Card className="mb-4 p-3">
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-[1fr_repeat(4,minmax(0,170px))]">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <Input className="pl-9" placeholder="Search worker, zone, camera…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All types</option>
            {Object.entries(EVENT_LABEL).filter(([k]) => k !== 'test').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Select value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">All severities</option>
            {['critical', 'high', 'medium', 'low'].map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {['open', 'acknowledged', 'resolved', 'false_alarm'].map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
          </Select>
          <Select value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
            <option value="">All cameras</option>
            {cams.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </div>
      </Card>

      {selected.size > 0 && can('admin', 'supervisor') && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-brand/30 bg-brand/10 px-4 py-2.5 text-sm animate-fade-in">
          <span className="font-medium text-brand-fg">{selected.size} selected</span>
          <Button size="sm" onClick={() => bulk('acknowledged')}>Acknowledge</Button>
          <Button size="sm" variant="success" icon={<CheckCheck className="h-3.5 w-3.5" />} onClick={() => bulk('resolved')}>Resolve</Button>
          <Button size="sm" variant="ghost" onClick={() => bulk('false_alarm')}>False alarm</Button>
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setSelected(new Set())}>Clear</Button>
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="w-10 px-4 py-3">
                  <input type="checkbox" className="accent-brand" checked={items.length > 0 && items.every((e) => selected.has(e.id))}
                    onChange={(e) => setSelected(e.target.checked ? new Set(items.map((i) => i.id)) : new Set())} />
                </th>
                <th className="px-2 py-3">Event</th>
                <th className="px-3 py-3">Worker</th>
                <th className="px-3 py-3">Zone / camera</th>
                <th className="px-3 py-3">Severity</th>
                <th className="px-3 py-3">Status</th>
                <th className="px-4 py-3 text-right">When</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {list.loading && !list.data && Array.from({ length: 6 }).map((_, i) => (
                <tr key={i}><td colSpan={7} className="px-4 py-3"><Skeleton className="h-10" /></td></tr>
              ))}
              {items.map((ev: SafetyEvent) => (
                <tr key={ev.id} onClick={() => setParams({ id: String(ev.id) })}
                  className={cn('cursor-pointer transition hover:bg-white/[0.03]', openId === ev.id && 'bg-white/[0.04]')}>
                  <td className="px-4 py-2.5" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" className="accent-brand" checked={selected.has(ev.id)} onChange={() => toggleSel(ev.id)} />
                  </td>
                  <td className="px-2 py-2.5">
                    <div className="flex items-center gap-3">
                      <EventThumb ev={ev} className="h-11 w-11" />
                      <div className="min-w-0">
                        <div className="truncate font-medium text-white">{ev.title}</div>
                        <div className="text-xs" style={{ color: EVENT_COLOR[ev.event_type] }}>{eventLabel(ev.event_type)}</div>
                      </div>
                    </div>
                  </td>
                  <td className={cn('px-3 py-2.5', ev.worker_name ? 'text-ident' : 'text-slate-500')}>{ev.worker_name || 'Unidentified'}</td>
                  <td className="px-3 py-2.5 text-slate-300">
                    <div>{ev.zone_name || '—'}</div>
                    <div className="text-xs text-slate-500">{ev.camera_name}</div>
                  </td>
                  <td className="px-3 py-2.5"><SeverityBadge severity={ev.severity} /></td>
                  <td className="px-3 py-2.5"><StatusBadge status={ev.status} /></td>
                  <td className="px-4 py-2.5 text-right">
                    <div className="text-slate-300">{timeAgo(ev.timestamp)}</div>
                    <div className="text-xs text-slate-500">{fmtTime(ev.timestamp, 'dd MMM, HH:mm')}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {list.data && items.length === 0 && (
          <Empty icon={<ShieldAlert className="h-5 w-5" />} title="No events" text={type || status || severity || q || cameraId ? 'Nothing matches these filters.' : 'All clear - nothing has been detected yet.'} />
        )}
        {total > PAGE && (
          <div className="flex items-center justify-between border-t border-white/[0.06] px-4 py-3 text-xs text-slate-400">
            <span><Filter className="mr-1 inline h-3 w-3" />{page * PAGE + 1}-{Math.min(total, (page + 1) * PAGE)} of {total}</span>
            <div className="flex gap-1">
              <Button size="icon" variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}><ChevronLeft className="h-4 w-4" /></Button>
              <span className="grid place-items-center px-2">{page + 1} / {pages}</span>
              <Button size="icon" variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}><ChevronRight className="h-4 w-4" /></Button>
            </div>
          </div>
        )}
      </Card>

      {openId && <EventDetail id={openId} onClose={() => setParams({})} onChanged={() => list.refetch(true)} />}
    </>
  );
}
