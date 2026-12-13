import { useEffect, useState } from 'react';
import { BellRing, Mail, MessageCircle, Monitor, Pencil, Plus, Send, Trash2, UserCheck } from 'lucide-react';
import { api } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, CardHeader, Chip, Empty, Field, Input, Modal, PageHeader, Segmented, Select, Skeleton, Toggle } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import type { Supervisor } from '../lib/types';
import { EVENT_LABEL, cn, fmtTime, timeAgo } from '../lib/format';

const CHANNELS = [
  { id: 'in_app', label: 'Dashboard', icon: <Monitor className="h-3.5 w-3.5" /> },
  { id: 'telegram', label: 'Telegram', icon: <Send className="h-3.5 w-3.5" /> },
  { id: 'email', label: 'Email', icon: <Mail className="h-3.5 w-3.5" /> },
  { id: 'whatsapp', label: 'WhatsApp', icon: <MessageCircle className="h-3.5 w-3.5" /> },
];

const EMPTY: Partial<Supervisor> = {
  name: '', title: 'Supervisor', phone: '', email: '', telegram_chat_id: '', whatsapp_apikey: '', channels: ['in_app'],
  receive_all: true, zone_ids: [], camera_ids: [], min_severity: 'medium', event_types: [], is_active: true,
};

function SupervisorForm({ open, editing, onClose, onSaved }: { open: boolean; editing: Supervisor | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [d, setD] = useState<Partial<Supervisor>>(EMPTY);
  const [busy, setBusy] = useState(false);
  const zones = useQuery(() => api.zones(), [], { enabled: open });
  const cams = useQuery(() => api.cameras(), [], { enabled: open });
  useEffect(() => { if (open) setD(editing ? { ...editing } : { ...EMPTY }); }, [open, editing]);
  const has = (c: string) => d.channels?.includes(c);
  const toggleList = <K extends 'channels' | 'zone_ids' | 'camera_ids' | 'event_types'>(k: K, v: any) => {
    const cur = (d[k] as any[]) ?? [];
    setD({ ...d, [k]: cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v] });
  };
  const save = async () => {
    if (!d.name?.trim()) return toast.error('Name is required');
    if (has('telegram') && !d.telegram_chat_id) return toast.error('Enter the Telegram chat ID or remove Telegram');
    if (has('email') && !d.email) return toast.error('Enter an email address or remove Email');
    if (has('whatsapp') && (!d.phone || !d.whatsapp_apikey)) return toast.error('WhatsApp needs the phone number and the CallMeBot API key');
    setBusy(true);
    try {
      if (editing) await api.updateSupervisor(editing.id, d);
      else await api.createSupervisor(d);
      toast.success('Supervisor saved');
      onSaved();
      onClose();
    } catch (e) {
      toast.error('Could not save', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} size="lg" title={editing ? `Edit ${editing.name}` : 'Add supervisor'}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={save}>Save</Button></>}>
      <div className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name"><Input value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} autoFocus /></Field>
          <Field label="Role / title"><Input value={d.title} onChange={(e) => setD({ ...d, title: e.target.value })} /></Field>
        </div>

        <div>
          <span className="label">Send alerts via</span>
          <div className="flex flex-wrap gap-2">
            {CHANNELS.map((c) => (
              <Chip key={c.id} active={!!has(c.id)} onClick={() => toggleList('channels', c.id)}><span className="flex items-center gap-1.5">{c.icon}{c.label}</span></Chip>
            ))}
          </div>
        </div>

        {(has('telegram') || has('email') || has('whatsapp')) && (
          <div className="grid gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 sm:grid-cols-2">
            {has('telegram') && (
              <Field label="Telegram chat ID" className="sm:col-span-2"
                hint={<>Free & instant, with photo. Supervisor opens your bot in Telegram and presses Start, then sends any message to <b>@userinfobot</b> to get their ID. The bot token is set once in Settings.</>}>
                <Input value={d.telegram_chat_id} onChange={(e) => setD({ ...d, telegram_chat_id: e.target.value })} placeholder="e.g. 123456789" className="font-mono" />
              </Field>
            )}
            {has('email') && (
              <Field label="Email" className="sm:col-span-2" hint="Uses the SMTP account in Settings (a free Gmail with an app password works).">
                <Input type="email" value={d.email} onChange={(e) => setD({ ...d, email: e.target.value })} />
              </Field>
            )}
            {has('whatsapp') && (<>
              <Field label="WhatsApp number" hint="With country code, e.g. +919812345678">
                <Input value={d.phone} onChange={(e) => setD({ ...d, phone: e.target.value })} className="font-mono" />
              </Field>
              <Field label="CallMeBot API key" hint={<>Free: the supervisor sends “I allow callmebot to send me messages” to CallMeBot on WhatsApp and gets a key back.</>}>
                <Input value={d.whatsapp_apikey} onChange={(e) => setD({ ...d, whatsapp_apikey: e.target.value })} className="font-mono" />
              </Field>
            </>)}
          </div>
        )}
        {!has('whatsapp') && (
          <Field label="Phone (optional)"><Input value={d.phone} onChange={(e) => setD({ ...d, phone: e.target.value })} /></Field>
        )}

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="label mb-0">Responsible for</span>
            <Toggle checked={!!d.receive_all} onChange={(v) => setD({ ...d, receive_all: v })} label="Whole site" />
          </div>
          {!d.receive_all && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <p className="mb-1.5 text-xs text-slate-400">Zones</p>
                <div className="flex flex-wrap gap-1.5">
                  {(zones.data ?? []).map((z) => <Chip key={z.id} active={!!d.zone_ids?.includes(z.id)} onClick={() => toggleList('zone_ids', z.id)}>{z.name}</Chip>)}
                  {!zones.data?.length && <span className="text-xs text-slate-500">No zones yet</span>}
                </div>
              </div>
              <div>
                <p className="mb-1.5 text-xs text-slate-400">Cameras</p>
                <div className="flex flex-wrap gap-1.5">
                  {(cams.data ?? []).map((c) => <Chip key={c.id} active={!!d.camera_ids?.includes(c.id)} onClick={() => toggleList('camera_ids', c.id)}>{c.name}</Chip>)}
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Minimum severity">
            <Select value={d.min_severity} onChange={(e) => setD({ ...d, min_severity: e.target.value as any })}>
              <option value="low">Everything</option>
              <option value="medium">Medium and above</option>
              <option value="high">High and critical only</option>
              <option value="critical">Critical only</option>
            </Select>
          </Field>
          <div>
            <span className="label">Event types (none selected = all)</span>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(EVENT_LABEL).filter(([k]) => k !== 'test').map(([k, v]) => (
                <Chip key={k} active={!!d.event_types?.includes(k)} onClick={() => toggleList('event_types', k)}>{v}</Chip>
              ))}
            </div>
          </div>
        </div>
        <Toggle checked={!!d.is_active} onChange={(v) => setD({ ...d, is_active: v })} label="Active (receives alerts)" />
      </div>
    </Modal>
  );
}

function NotificationLog() {
  const [status, setStatus] = useState('');
  const { data, loading } = useQuery(() => api.notifications({ status, limit: 100 }), [status], { interval: 10000 });
  return (
    <Card>
      <CardHeader title="Delivery log" subtitle="Every alert sent and whether it arrived" icon={<BellRing className="h-4 w-4" />}
        action={<Segmented value={status} onChange={setStatus} options={[{ value: '', label: 'All' }, { value: 'sent', label: 'Sent' }, { value: 'failed', label: 'Failed' }]} />} />
      <div className="max-h-[560px] divide-y divide-white/[0.04] overflow-y-auto">
        {loading && !data && <div className="p-4"><Skeleton className="h-24" /></div>}
        {data?.items.length === 0 && <Empty icon={<BellRing className="h-5 w-5" />} title="Nothing sent yet" />}
        {data?.items.map((n) => (
          <div key={n.id} className="flex items-start gap-3 px-4 py-2.5 text-xs">
            <span className={cn('mt-1 h-2 w-2 shrink-0 rounded-full', n.status === 'sent' ? 'bg-emerald-400' : 'bg-red-400')} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm text-slate-200">{n.event_title || 'Test message'}</div>
              <div className="text-slate-400"><span className="capitalize">{n.channel.replace('_', ' ')}</span> → {n.recipient}</div>
              {n.error && <div className="mt-0.5 text-red-300">{n.error}</div>}
            </div>
            <span className="shrink-0 text-slate-500" title={fmtTime(n.created_at)}>{timeAgo(n.created_at)}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function Supervisors() {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const list = useQuery(() => api.supervisors(), []);
  const [form, setForm] = useState<{ open: boolean; editing: Supervisor | null }>({ open: false, editing: null });
  const [testing, setTesting] = useState<number | null>(null);
  const staff = can('admin', 'supervisor');

  const test = async (s: Supervisor) => {
    setTesting(s.id);
    try {
      const r = await api.testSupervisor(s.id);
      const bad = r.results.filter((x) => !x.ok);
      if (bad.length) toast.error('Some channels failed', bad.map((b) => `${b.channel}: ${b.info}`).join(' · '));
      else toast.success('Test alert sent', r.results.map((x) => x.channel).join(', '));
    } catch (e) {
      toast.error('Test failed', (e as Error).message);
    } finally {
      setTesting(null);
    }
  };
  const remove = async (s: Supervisor) => {
    if (!(await confirm({ title: `Remove ${s.name}?`, danger: true, confirmLabel: 'Remove' }))) return;
    await api.deleteSupervisor(s.id);
    list.refetch(true);
  };

  return (
    <>
      <PageHeader title="Supervisors & alerts" subtitle="Who is told about a violation, for which areas, and how - all channels are free"
        actions={staff && <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setForm({ open: true, editing: null })}>Add supervisor</Button>} />
      <div className="grid gap-4 xl:grid-cols-[1fr_420px]">
        <div className="space-y-3">
          {list.loading && !list.data && <Skeleton className="h-32" />}
          {list.data?.length === 0 && (
            <Card><Empty icon={<UserCheck className="h-5 w-5" />} title="No supervisors yet"
              text="Add the people who should be alerted, e.g. “No helmet - Ravi - Scaffold zone” straight to their phone."
              action={staff && <Button variant="primary" onClick={() => setForm({ open: true, editing: null })}>Add supervisor</Button>} /></Card>
          )}
          {list.data?.map((s) => (
            <Card key={s.id} className={cn('p-4', !s.is_active && 'opacity-60')}>
              <div className="flex flex-wrap items-start gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-xl bg-brand/10 text-sm font-bold text-brand-fg">{s.name.slice(0, 2).toUpperCase()}</div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2"><h3 className="font-semibold text-white">{s.name}</h3>{!s.is_active && <Badge>paused</Badge>}</div>
                  <p className="text-xs text-slate-400">{s.title} · {s.receive_all || (!s.zone_ids.length && !s.camera_ids.length) ? 'Whole site' : `${s.zone_ids.length} zones, ${s.camera_ids.length} cameras`} · {s.min_severity}+</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {s.channels.map((c) => {
                      const ch = CHANNELS.find((x) => x.id === c);
                      return <Badge key={c}><span className="flex items-center gap-1">{ch?.icon}{ch?.label ?? c}</span></Badge>;
                    })}
                  </div>
                </div>
                {staff && (
                  <div className="flex gap-1">
                    <Button size="sm" loading={testing === s.id} icon={<Send className="h-3.5 w-3.5" />} onClick={() => test(s)}>Send test</Button>
                    <Button size="icon" variant="ghost" onClick={() => setForm({ open: true, editing: s })}><Pencil className="h-4 w-4" /></Button>
                    <Button size="icon" variant="ghost" className="text-red-300" onClick={() => remove(s)}><Trash2 className="h-4 w-4" /></Button>
                  </div>
                )}
              </div>
            </Card>
          ))}
        </div>
        <NotificationLog />
      </div>
      <SupervisorForm open={form.open} editing={form.editing} onClose={() => setForm({ open: false, editing: null })} onSaved={() => list.refetch(true)} />
    </>
  );
}
