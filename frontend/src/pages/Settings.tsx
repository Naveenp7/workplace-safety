import { useEffect, useState, type ReactNode } from 'react';
import { BellRing, Cpu, Gauge, HardHat, Save, ScanFace, ShieldAlert, Video } from 'lucide-react';
import { api } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { Badge, Button, Card, CardHeader, Chip, Field, Input, PageHeader, Segmented, Skeleton, Toggle } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { cn } from '../lib/format';

function Slider({ label, value, min, max, step = 1, unit = '', onChange, hint, disabled }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string; onChange: (v: number) => void; hint?: ReactNode; disabled?: boolean;
}) {
  return (
    <Field label={`${label}: ${Number.isInteger(step) ? value : value.toFixed(2)}${unit}`} hint={hint}>
      <input type="range" min={min} max={max} step={step} value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))} className="w-full" />
    </Field>
  );
}

const MODES = [
  { value: 'speed', label: 'Speed', text: 'Older / low-end laptops, 3+ cameras' },
  { value: 'balanced', label: 'Balanced', text: 'Recommended for most PCs' },
  { value: 'accuracy', label: 'Accuracy', text: 'Strong CPU, 1-2 cameras, small/far workers' },
];

export default function Settings() {
  const toast = useToast();
  const { data, loading, refetch } = useQuery(() => api.settings(), []);
  const status = useQuery(() => api.status(), [], { interval: 5000 });
  const [v, setV] = useState<Record<string, any>>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setV(data.values); }, [data]);
  const editable = !!data?.editable;
  const set = (k: string, val: any) => setV((s) => ({ ...s, [k]: val }));
  const dirty = data && JSON.stringify(v) !== JSON.stringify(data.values);

  const save = async () => {
    setBusy(true);
    try {
      await api.saveSettings(v);
      toast.success('Settings saved', v.performance_mode !== data?.values.performance_mode ? 'AI models are reloading for the new mode…' : 'Applied immediately.');
      refetch(true);
    } catch (e) {
      toast.error('Could not save', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) return <Skeleton className="h-96" />;
  const s = status.data;
  const togglePPE = (item: string) => set('required_ppe', (v.required_ppe ?? []).includes(item) ? v.required_ppe.filter((x: string) => x !== item) : [...(v.required_ppe ?? []), item]);

  return (
    <>
      <PageHeader title="Settings" subtitle={editable ? 'Changes apply live - no restart needed' : 'Only admins can change settings'}
        actions={editable && <Button variant="primary" disabled={!dirty} loading={busy} icon={<Save className="h-4 w-4" />} onClick={save}>Save changes</Button>} />
      <fieldset disabled={!editable} className="grid gap-4 xl:grid-cols-2">
        <Card className="xl:col-span-2">
          <CardHeader title="Performance" subtitle="Tune the AI for this computer" icon={<Gauge className="h-4 w-4" />} />
          <div className="grid gap-4 p-5 lg:grid-cols-[1fr_340px]">
            <div className="grid gap-2 sm:grid-cols-3">
              {MODES.map((m) => (
                <button key={m.value} type="button" onClick={() => set('performance_mode', m.value)}
                  className={cn('rounded-xl border p-4 text-left transition', v.performance_mode === m.value ? 'border-brand/60 bg-brand/[0.07]' : 'border-white/[0.07] hover:border-white/15')}>
                  <div className="flex items-center justify-between"><span className="font-semibold text-white">{m.label}</span>{v.performance_mode === m.value && <Badge className="bg-brand/20 text-brand-fg ring-brand/30">active</Badge>}</div>
                  <p className="mt-1 text-xs text-slate-400">{m.text}</p>
                  {data?.presets[m.value] && <p className="mt-2 font-mono text-[10px] text-slate-500">pose {data.presets[m.value].pose_imgsz} · PPE {data.presets[m.value].ppe_imgsz}px</p>}
                </button>
              ))}
            </div>
            {s && (
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 text-xs">
                <div className="mb-2 flex items-center gap-2 font-medium text-slate-200"><Cpu className="h-4 w-4" /> Engine status: <span className="capitalize">{s.model_status}</span></div>
                {Object.entries(s.models ?? {}).map(([k, m]) => (
                  <div key={k} className="flex justify-between py-0.5 text-slate-400"><span className="capitalize">{k}</span><span className="font-mono">{m.backend} · {m.imgsz}px</span></div>
                ))}
                <div className="mt-2 flex justify-between border-t border-white/[0.05] pt-2 text-slate-400"><span>CPU threads</span><span>{s.cpu_count}</span></div>
                <div className="flex justify-between text-slate-400"><span>App memory</span><span>{Math.round(s.process_memory_mb)} MB</span></div>
              </div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="PPE rules" icon={<HardHat className="h-4 w-4" />} />
          <div className="space-y-5 p-5">
            <div>
              <span className="label">Required everywhere</span>
              <div className="flex gap-2">
                <Chip active={(v.required_ppe ?? []).includes('helmet')} onClick={() => togglePPE('helmet')}>Helmet</Chip>
                <Chip active={(v.required_ppe ?? []).includes('vest')} onClick={() => togglePPE('vest')}>Safety vest</Chip>
              </div>
            </div>
            <div>
              <span className="label">Where to enforce</span>
              <Segmented value={v.ppe_enforcement ?? 'everywhere'} onChange={(x) => set('ppe_enforcement', x)}
                options={[{ value: 'everywhere', label: 'Whole camera view' }, { value: 'ppe_zones_only', label: 'Only inside PPE zones' }]} />
            </div>
            <Slider label="Alert after missing for" unit=" s" value={v.violation_seconds ?? 3} min={1} max={30} step={0.5} onChange={(x) => set('violation_seconds', x)}
              hint="Prevents alerts for someone just putting a helmet on." />
            <Slider label="Repeat alert for same worker after" unit=" s" value={v.event_cooldown_seconds ?? 60} min={10} max={1800} step={10} onChange={(x) => set('event_cooldown_seconds', x)} />
            <Slider label="PPE detection confidence" value={v.ppe_confidence ?? 0.35} min={0.15} max={0.8} step={0.01} onChange={(x) => set('ppe_confidence', x)}
              hint="Lower finds more PPE (fewer false 'missing'), higher is stricter." />
            <Slider label="Person detection confidence" value={v.person_confidence ?? 0.4} min={0.2} max={0.8} step={0.01} onChange={(x) => set('person_confidence', x)} />
            <Slider label="Ignore people smaller than" unit=" px" value={v.min_person_height ?? 70} min={30} max={250} step={5} onChange={(x) => set('min_person_height', x)}
              hint="Too far away to judge PPE reliably." />
          </div>
        </Card>

        <Card>
          <CardHeader title="Other detections" icon={<ShieldAlert className="h-4 w-4" />} />
          <div className="space-y-5 p-5">
            <Toggle checked={!!v.fall_detection} onChange={(x) => set('fall_detection', x)} label="Fall detection (pose based)" />
            <Toggle checked={!!v.posture_detection} onChange={(x) => set('posture_detection', x)} label="Unsafe posture (prolonged bending)" />
            {v.posture_detection && <Slider label="Bending alert after" unit=" s" value={v.unsafe_posture_seconds ?? 6} min={2} max={60} onChange={(x) => set('unsafe_posture_seconds', x)} />}
            <Slider label="Restricted-zone alert after" unit=" s" value={v.restricted_seconds ?? 1.5} min={0} max={15} step={0.5} onChange={(x) => set('restricted_seconds', x)} />
            <Slider label="Check walkways for obstacles every" unit=" frames" value={v.obstacle_interval ?? 5} min={1} max={30} onChange={(x) => set('obstacle_interval', x)} />
            <div className="border-t border-white/[0.05] pt-5">
              <div className="mb-3 flex items-center gap-2 text-sm font-medium text-white"><ScanFace className="h-4 w-4" /> Face recognition</div>
              <Toggle checked={!!v.face_recognition} onChange={(x) => set('face_recognition', x)} label="Identify enrolled workers" />
              {v.face_recognition && <div className="mt-4"><Slider label="Match strictness" value={v.face_match_threshold ?? 0.42} min={0.3} max={0.6} step={0.01} onChange={(x) => set('face_match_threshold', x)}
                hint="Higher = fewer wrong names but more 'unidentified'. 0.40-0.45 works well." /></div>}
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title="Notifications (free channels)" icon={<BellRing className="h-4 w-4" />} />
          <div className="space-y-4 p-5">
            <Field label="Site name (shown in alerts)"><Input value={v.site_name ?? ''} onChange={(e) => set('site_name', e.target.value)} /></Field>
            <Toggle checked={!!v.notify_in_app} onChange={(x) => set('notify_in_app', x)} label="Pop-up alerts on the dashboard" />
            <Field label="Telegram bot token" hint={<>Create a free bot with <b>@BotFather</b> in Telegram (/newbot) and paste the token here.</>}>
              <Input type="password" value={v.telegram_bot_token ?? ''} onChange={(e) => set('telegram_bot_token', e.target.value)} className="font-mono" autoComplete="off" />
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="SMTP server"><Input value={v.smtp_host ?? ''} onChange={(e) => set('smtp_host', e.target.value)} /></Field>
              <Field label="Port"><Input type="number" value={v.smtp_port ?? 587} onChange={(e) => set('smtp_port', Number(e.target.value))} /></Field>
              <Field label="SMTP user"><Input value={v.smtp_user ?? ''} onChange={(e) => set('smtp_user', e.target.value)} autoComplete="off" /></Field>
              <Field label="SMTP password" hint="For Gmail use an App Password."><Input type="password" value={v.smtp_password ?? ''} onChange={(e) => set('smtp_password', e.target.value)} autoComplete="new-password" /></Field>
            </div>
            <Field label="Webhook URL (optional)" hint="POSTs every event as JSON - for n8n, Zapier, Home Assistant, etc."><Input value={v.webhook_url ?? ''} onChange={(e) => set('webhook_url', e.target.value)} /></Field>
            <Field label="Dashboard address for links in messages" hint="e.g. http://192.168.1.10:3000"><Input value={v.public_base_url ?? ''} onChange={(e) => set('public_base_url', e.target.value)} /></Field>
          </div>
        </Card>

        <Card>
          <CardHeader title="Video stream" icon={<Video className="h-4 w-4" />} />
          <div className="space-y-5 p-5">
            <Slider label="Max stream width" unit=" px" value={v.stream_max_width ?? 960} min={480} max={1920} step={80} onChange={(x) => set('stream_max_width', x)}
              hint="Only affects what the dashboard shows; detection uses the full frame." />
            <Slider label="JPEG quality" value={v.stream_quality ?? 72} min={40} max={95} onChange={(x) => set('stream_quality', x)} />
          </div>
        </Card>
      </fieldset>
    </>
  );
}
