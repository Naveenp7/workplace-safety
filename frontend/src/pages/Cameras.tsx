import { useEffect, useState } from 'react';
import {
  Camera, CheckCircle2, Cctv, Copy, FileVideo, Laptop, Pencil, Play, Plus, QrCode, Smartphone, Square, Trash2, Upload, Wifi, XCircle,
} from 'lucide-react';
import { api, authUrl } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Empty, Field, Input, LiveDot, Modal, PageHeader, Skeleton, Toggle } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import type { Camera as Cam, SourceType } from '../lib/types';
import { SOURCE_LABEL, cn } from '../lib/format';

interface Preset {
  type: SourceType;
  title: string;
  text: string;
  icon: JSX.Element;
  placeholder: string;
  help: JSX.Element;
}

const PRESETS: Preset[] = [
  {
    type: 'webcam', title: 'Laptop / USB webcam', text: 'Built-in or USB camera on this computer', icon: <Laptop className="h-5 w-5" />,
    placeholder: '0', help: <>Use <span className="kbd">0</span> for the built-in camera, <span className="kbd">1</span> for the next USB camera.</>,
  },
  {
    type: 'ip', title: 'Phone camera app', text: 'IP Webcam (Android) or DroidCam over Wi-Fi', icon: <Smartphone className="h-5 w-5" />,
    placeholder: '192.168.1.23:8080',
    help: <>Install the free <b>IP Webcam</b> (Android) or <b>DroidCam</b> app, start the server, and type the address it shows, e.g. <span className="kbd">192.168.1.23:8080</span>. Phone and computer must be on the same Wi-Fi.</>,
  },
  {
    type: 'browser', title: 'Phone browser (no app)', text: 'Scan a QR code - the phone streams from its browser', icon: <QrCode className="h-5 w-5" />,
    placeholder: '', help: <>After saving, press <b>Connect phone</b> and scan the QR code. Works when SafetyAI was started with <span className="kbd">START.bat</span>.</>,
  },
  {
    type: 'rtsp', title: 'CCTV / IP camera (RTSP)', text: 'Hikvision, Dahua, CP Plus, ONVIF cameras', icon: <Cctv className="h-5 w-5" />,
    placeholder: 'rtsp://user:pass@192.168.1.64:554/Streaming/Channels/102',
    help: <>Use the camera's <b>sub-stream</b> (lower resolution) for best speed. Hikvision: <span className="kbd">/Streaming/Channels/102</span> · Dahua: <span className="kbd">/cam/realmonitor?channel=1&amp;subtype=1</span></>,
  },
  {
    type: 'file', title: 'Video file', text: 'Upload a recording to test or review', icon: <FileVideo className="h-5 w-5" />,
    placeholder: '', help: <>MP4, AVI, MOV or MKV. The video plays in real time and loops.</>,
  },
];

function CameraForm({ open, onClose, editing, onSaved }: { open: boolean; onClose: () => void; editing: Cam | null; onSaved: (c?: Cam) => void }) {
  const toast = useToast();
  const [type, setType] = useState<SourceType>('webcam');
  const [name, setName] = useState('');
  const [uri, setUri] = useState('0');
  const [location, setLocation] = useState('');
  const [fps, setFps] = useState(10);
  const [loop, setLoop] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [test, setTest] = useState<{ ok: boolean; message: string; preview?: string } | null>(null);
  const [busy, setBusy] = useState<'test' | 'save' | null>(null);

  useEffect(() => {
    if (!open) return;
    setTest(null);
    setFile(null);
    if (editing) {
      setType(editing.source_type); setName(editing.name); setUri(editing.source_uri); setLocation(editing.location);
      setFps(editing.fps_limit); setLoop(editing.loop_video);
    } else {
      setType('webcam'); setName(''); setUri('0'); setLocation(''); setFps(10); setLoop(true);
    }
  }, [open, editing]);

  const preset = PRESETS.find((p) => p.type === type)!;
  const runTest = async () => {
    setBusy('test');
    setTest(null);
    try {
      setTest(await api.testCamera(type, uri));
    } catch (e) {
      setTest({ ok: false, message: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const save = async () => {
    setBusy('save');
    try {
      let cam: Cam;
      if (type === 'file' && !editing) {
        if (!file) throw new Error('Choose a video file');
        cam = await api.uploadVideo(file, name || file.name.replace(/\.[^.]+$/, ''));
      } else {
        const body = { name: name || preset.title, source_type: type, source_uri: type === 'browser' ? '' : uri, location, fps_limit: fps, loop_video: loop, enabled: true };
        cam = editing ? await api.updateCamera(editing.id, body) : await api.createCamera(body);
      }
      toast.success(editing ? 'Camera updated' : 'Camera added and started');
      onSaved(cam);
      onClose();
    } catch (e) {
      toast.error('Could not save camera', (e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <Modal open={open} onClose={onClose} size="lg" title={editing ? `Edit ${editing.name}` : 'Add camera'}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        {type !== 'file' && type !== 'browser' && <Button loading={busy === 'test'} icon={<Wifi className="h-4 w-4" />} onClick={runTest}>Test connection</Button>}
        <Button variant="primary" loading={busy === 'save'} onClick={save}>{editing ? 'Save' : 'Add & start'}</Button>
      </>}>
      {!editing && (
        <div className="mb-5 grid gap-2 sm:grid-cols-2">
          {PRESETS.map((p) => (
            <button key={p.type} onClick={() => { setType(p.type); setUri(p.type === 'webcam' ? '0' : ''); setTest(null); }}
              className={cn('flex items-start gap-3 rounded-xl border p-3 text-left transition',
                type === p.type ? 'border-brand/60 bg-brand/[0.07]' : 'border-white/[0.07] bg-white/[0.02] hover:border-white/15')}>
              <span className={cn('grid h-9 w-9 shrink-0 place-items-center rounded-lg', type === p.type ? 'bg-brand text-onbrand' : 'bg-white/[0.05] text-slate-300')}>{p.icon}</span>
              <span>
                <span className="block text-sm font-medium text-white">{p.title}</span>
                <span className="block text-xs text-slate-400">{p.text}</span>
              </span>
            </button>
          ))}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={preset.title} /></Field>
        <Field label="Location (optional)"><Input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Gate 2, Block B" /></Field>
        {type === 'file' && !editing && (
          <Field label="Video file" className="sm:col-span-2" hint={preset.help}>
            <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-white/15 bg-white/[0.02] px-4 py-5 hover:border-brand/50">
              <Upload className="h-5 w-5 text-slate-400" />
              <span className="text-sm text-slate-300">{file ? `${file.name} (${(file.size / 1e6).toFixed(1)} MB)` : 'Click to choose a video'}</span>
              <input type="file" accept="video/*" className="hidden" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
          </Field>
        )}
        {(type === 'webcam' || type === 'ip' || type === 'rtsp' || (type === 'file' && editing)) && (
          <Field label={type === 'webcam' ? 'Camera index' : type === 'file' ? 'File path' : 'Address'} className="sm:col-span-2" hint={preset.help}>
            <Input value={uri} onChange={(e) => setUri(e.target.value)} placeholder={preset.placeholder} className="font-mono" />
          </Field>
        )}
        {type === 'browser' && <p className="text-xs text-slate-400 sm:col-span-2">{preset.help}</p>}
        <Field label={`Max analysis speed: ${fps} fps`} hint="Lower = less CPU. 8-12 fps is plenty for safety monitoring.">
          <input type="range" min={2} max={25} value={fps} onChange={(e) => setFps(Number(e.target.value))} className="w-full" />
        </Field>
        {type === 'file' && <div className="flex items-center"><Toggle checked={loop} onChange={setLoop} label="Loop video" /></div>}
      </div>
      {test && (
        <div className={cn('mt-4 rounded-xl border p-3', test.ok ? 'border-emerald-400/30 bg-emerald-500/5' : 'border-red-400/30 bg-red-500/5')}>
          <div className={cn('flex items-center gap-2 text-sm font-medium', test.ok ? 'text-emerald-300' : 'text-red-300')}>
            {test.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}{test.message}
          </div>
          {test.preview && <img src={test.preview} className="mt-3 max-h-56 rounded-lg" alt="Camera preview" />}
        </div>
      )}
    </Modal>
  );
}

function PhoneConnect({ cam, onClose }: { cam: Cam | null; onClose: () => void }) {
  const [url, setUrl] = useState('');
  const [error, setError] = useState('');
  const [httpsReady, setHttpsReady] = useState(true);
  const toast = useToast();
  useEffect(() => {
    if (!cam) return;
    setUrl('');
    setError('');
    Promise.all([api.networkInfo(), api.ingestToken(cam.id)])
      .then(([net, tok]) => {
        const host = ['localhost', '127.0.0.1'].includes(location.hostname) ? net.lan_ip : location.hostname;
        // START.bat serves phones on a separate HTTPS port; the dev server (npm run dev:https) uses its own port
        const port = location.protocol === 'https:' ? location.port || '443' : String(net.phone_port);
        setHttpsReady(location.protocol === 'https:' || net.phone_https);
        setUrl(`https://${host}:${port}/phone/${cam.id}?t=${encodeURIComponent(tok.token)}`);
      })
      .catch((e) => setError(e.message));
  }, [cam]);
  return (
    <Modal open={!!cam} onClose={onClose} title={`Connect a phone to “${cam?.name}”`} size="md">
      {error ? <p className="text-sm text-red-300">{error}</p> : !url ? <Skeleton className="h-64" /> : (
        <div className="grid gap-5 sm:grid-cols-[220px_1fr]">
          <div className="rounded-xl bg-snow p-3 ring-1 ring-white/10"><img src={authUrl(`/cameras/qr?text=${encodeURIComponent(url)}`)} alt="QR code" className="w-full" /></div>
          <ol className="space-y-3 text-sm text-slate-300">
            <li><b className="text-white">1.</b> Connect the phone to the same Wi-Fi as this computer.</li>
            <li><b className="text-white">2.</b> Scan the QR code with the phone camera.</li>
            <li><b className="text-white">3.</b> The phone warns that the connection is not private (it is your own computer) - tap <i>Advanced → Proceed</i>.</li>
            <li><b className="text-white">4.</b> Allow camera access and tap <b>Start streaming</b>. Keep the screen on.</li>
            <li className="pt-1">
              <Button size="sm" icon={<Copy className="h-3.5 w-3.5" />} onClick={() => { navigator.clipboard?.writeText(url); toast.success('Link copied'); }}>Copy link</Button>
              <p className="mt-2 text-xs text-slate-500">The link only allows streaming into this camera and expires in 24 hours.</p>
            </li>
          </ol>
        </div>
      )}
      {!httpsReady && url && (
        <p className="mt-4 rounded-lg border border-amber-400/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          This dashboard is open over plain HTTP. Phones only allow the camera over HTTPS, so start SafetyAI with <span className="kbd">START.bat</span> (it also runs the secure phone server) before scanning.
        </p>
      )}
    </Modal>
  );
}

export default function Cameras() {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const cams = useQuery(() => api.cameras(), [], { interval: 4000 });
  const [form, setForm] = useState<{ open: boolean; editing: Cam | null }>({ open: false, editing: null });
  const [phone, setPhone] = useState<Cam | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const staff = can('admin', 'supervisor');

  const act = async (c: Cam, fn: () => Promise<unknown>, msg: string) => {
    setBusy(c.id);
    try {
      await fn();
      toast.success(msg);
      cams.refetch(true);
    } catch (e) {
      toast.error('Action failed', (e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (c: Cam) => {
    if (await confirm({ title: `Delete ${c.name}?`, text: 'Its zones are deleted too. Past events are kept.', danger: true, confirmLabel: 'Delete' })) {
      act(c, () => api.deleteCamera(c.id), 'Camera deleted');
    }
  };

  return (
    <>
      <PageHeader title="Cameras" subtitle="Webcams, phones, CCTV and video files - as many as your PC can handle"
        actions={staff && <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setForm({ open: true, editing: null })}>Add camera</Button>} />
      {cams.loading && !cams.data ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-56" />)}</div>
      ) : !cams.data?.length ? (
        <Card><Empty icon={<Camera className="h-5 w-5" />} title="No cameras yet" text="Start with the laptop webcam, then add phones or CCTV cameras."
          action={staff && <Button variant="primary" onClick={() => setForm({ open: true, editing: null })}>Add your first camera</Button>} /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {cams.data.map((c) => {
            const lv = c.live;
            const color = !lv.running ? '#64748b' : lv.status === 'live' ? '#34d399' : lv.status === 'error' ? '#f87171' : '#facc15';
            return (
              <Card key={c.id} className="flex flex-col overflow-hidden">
                <div className="relative aspect-video bg-ink-950">
                  {lv.running && lv.status === 'live'
                    ? <img src={authUrl(`/cameras/${c.id}/snapshot?_=${Math.floor(Date.now() / 4000)}`)} className="h-full w-full object-cover" alt="" />
                    : <div className="grid h-full place-items-center text-slate-600">{PRESETS.find((p) => p.type === c.source_type)?.icon}</div>}
                  <div className="dark absolute left-3 top-3"><Badge className="bg-black/60 text-slate-200 ring-white/10" dot={color}>{lv.running ? lv.status : 'stopped'}</Badge></div>
                  {lv.running && lv.status === 'live' && (
                    <div className="dark absolute bottom-2 right-2 rounded bg-black/60 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                      {lv.resolution?.join('×')} · {lv.process_fps?.toFixed(1)} fps AI
                    </div>
                  )}
                </div>
                <div className="flex flex-1 flex-col gap-3 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="flex items-center gap-2 truncate font-semibold text-white">{lv.running && <LiveDot color={color} />}{c.name}</h3>
                      <p className="truncate text-xs text-slate-400">{SOURCE_LABEL[c.source_type]}{c.location ? ` · ${c.location}` : ''}</p>
                    </div>
                  </div>
                  {c.source_type !== 'browser' && <p className="truncate font-mono text-[11px] text-slate-500" title={c.source_uri}>{c.source_uri.replace(/\/\/([^:@/]+):([^@/]+)@/, '//$1:••••@')}</p>}
                  {lv.error && <p className="rounded-lg bg-red-500/10 px-2.5 py-1.5 text-xs text-red-300">{lv.error}</p>}
                  {staff && (
                    <div className="mt-auto flex flex-wrap gap-2 pt-1">
                      {lv.running
                        ? <Button size="sm" loading={busy === c.id} icon={<Square className="h-3.5 w-3.5" />} onClick={() => act(c, () => api.stopCamera(c.id), 'Camera stopped')}>Stop</Button>
                        : <Button size="sm" variant="success" loading={busy === c.id} icon={<Play className="h-3.5 w-3.5" />} onClick={() => act(c, () => api.startCamera(c.id), 'Camera started')}>Start</Button>}
                      {c.source_type === 'browser' && <Button size="sm" variant="primary" icon={<QrCode className="h-3.5 w-3.5" />} onClick={() => setPhone(c)}>Connect phone</Button>}
                      <Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setForm({ open: true, editing: c })}>Edit</Button>
                      {can('admin', 'supervisor') && <Button size="sm" variant="ghost" className="ml-auto text-red-300" onClick={() => remove(c)}><Trash2 className="h-3.5 w-3.5" /></Button>}
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <CameraForm open={form.open} editing={form.editing} onClose={() => setForm({ open: false, editing: null })}
        onSaved={(c) => { cams.refetch(true); if (c && c.source_type === 'browser' && !form.editing) setPhone(c); }} />
      <PhoneConnect cam={phone} onClose={() => setPhone(null)} />
    </>
  );
}
