import { useEffect, useMemo, useRef, useState } from 'react';
import { Aperture, Camera, ImagePlus, Pencil, Plus, ScanFace, Search, Trash2, UserRound, Users, X } from 'lucide-react';
import { api, authUrl } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Select, Skeleton, Textarea } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import type { Worker } from '../lib/types';
import { cn } from '../lib/format';

function WebcamCapture({ onCapture }: { onCapture: (b: Blob) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState('');
  const [flash, setFlash] = useState(false);
  useEffect(() => {
    let stream: MediaStream | null = null;
    navigator.mediaDevices?.getUserMedia({ video: { width: 1280, height: 720, facingMode: 'user' } })
      .then((s) => { stream = s; if (video.current) video.current.srcObject = s; })
      .catch((e) => setError(e.message || 'Camera not available'));
    return () => stream?.getTracks().forEach((t) => t.stop());
  }, []);
  const snap = () => {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    const c = document.createElement('canvas');
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext('2d')!.drawImage(v, 0, 0);
    c.toBlob((b) => b && onCapture(b), 'image/jpeg', 0.92);
    setFlash(true);
    window.setTimeout(() => setFlash(false), 150);
  };
  if (error) return <p className="rounded-lg bg-red-500/10 p-3 text-sm text-red-300">{error}. Webcam capture needs the page on localhost or HTTPS.</p>;
  return (
    <div className="space-y-2">
      <div className="dark relative overflow-hidden rounded-xl bg-black">
        <video ref={video} autoPlay playsInline muted className="w-full -scale-x-100" />
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <div className="h-[62%] w-[34%] rounded-[50%] border-2 border-dashed border-white/50" />
        </div>
        {flash && <div className="absolute inset-0 bg-white/70" />}
      </div>
      <Button variant="primary" className="w-full" icon={<Aperture className="h-4 w-4" />} onClick={snap}>Capture photo</Button>
      <p className="text-xs text-slate-500">Take 3-5 photos: looking straight, slightly left, slightly right, with and without helmet.</p>
    </div>
  );
}

function WorkerForm({ open, onClose, editing, onSaved }: { open: boolean; onClose: () => void; editing: Worker | null; onSaved: () => void }) {
  const toast = useToast();
  const [data, setData] = useState({ name: '', employee_code: '', department: '', phone: '', email: '', notes: '' });
  const [images, setImages] = useState<Blob[]>([]);
  const [mode, setMode] = useState<'upload' | 'webcam'>('upload');
  const [busy, setBusy] = useState(false);
  const previews = useMemo(() => images.map((b) => URL.createObjectURL(b)), [images]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  useEffect(() => {
    if (!open) return;
    setImages([]);
    setMode('upload');
    setData(editing ? { name: editing.name, employee_code: editing.employee_code, department: editing.department, phone: editing.phone, email: editing.email, notes: editing.notes }
      : { name: '', employee_code: '', department: '', phone: '', email: '', notes: '' });
  }, [open, editing]);

  const save = async () => {
    if (!data.name.trim()) return toast.error('Name is required');
    setBusy(true);
    try {
      if (editing) {
        await api.updateWorker(editing.id, data);
        if (images.length) {
          const r = await api.addFaces(editing.id, images);
          report(r.faces_added, r.errors);
        } else toast.success('Worker updated');
      } else {
        const r = await api.createWorker(data, images);
        report(r.faces_added, r.errors, true);
      }
      onSaved();
      onClose();
    } catch (e) {
      toast.error('Could not save', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const report = (added: number, errors: string[], created = false) => {
    if (errors.length) toast.error(`${added} face${added === 1 ? '' : 's'} enrolled, ${errors.length} rejected`, errors.join(' · '));
    else toast.success(created ? 'Worker added' : 'Faces added', `${added} face photo${added === 1 ? '' : 's'} enrolled`);
  };

  return (
    <Modal open={open} onClose={onClose} size="lg" title={editing ? `Edit ${editing.name}` : 'Add worker'}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={save}>Save</Button></>}>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="space-y-3">
          <Field label="Full name"><Input value={data.name} onChange={(e) => setData({ ...data, name: e.target.value })} autoFocus /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Employee ID"><Input value={data.employee_code} onChange={(e) => setData({ ...data, employee_code: e.target.value })} /></Field>
            <Field label="Department / crew"><Input value={data.department} onChange={(e) => setData({ ...data, department: e.target.value })} /></Field>
          </div>
          <Field label="Phone" hint="Included in supervisor alerts so they can call the worker."><Input value={data.phone} onChange={(e) => setData({ ...data, phone: e.target.value })} placeholder="+91 98xxxxxxx" /></Field>
          <Field label="Email"><Input type="email" value={data.email} onChange={(e) => setData({ ...data, email: e.target.value })} /></Field>
          <Field label="Notes"><Textarea value={data.notes} onChange={(e) => setData({ ...data, notes: e.target.value })} /></Field>
        </div>
        <div>
          <span className="label">Face photos {editing ? '(add more)' : ''}</span>
          <div className="mb-3 flex gap-2">
            <Button size="sm" variant={mode === 'upload' ? 'primary' : 'secondary'} icon={<ImagePlus className="h-3.5 w-3.5" />} onClick={() => setMode('upload')}>Upload</Button>
            <Button size="sm" variant={mode === 'webcam' ? 'primary' : 'secondary'} icon={<Camera className="h-3.5 w-3.5" />} onClick={() => setMode('webcam')}>Use webcam</Button>
          </div>
          {mode === 'upload' ? (
            <label className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-white/15 bg-white/[0.02] px-4 py-8 text-center hover:border-brand/50">
              <ImagePlus className="h-6 w-6 text-slate-400" />
              <span className="text-sm text-slate-300">Choose clear, front-facing photos</span>
              <span className="text-xs text-slate-500">One face per photo works best · JPG/PNG</span>
              <input type="file" accept="image/*" multiple className="hidden" onChange={(e) => setImages([...images, ...Array.from(e.target.files ?? [])])} />
            </label>
          ) : <WebcamCapture onCapture={(b) => setImages((i) => [...i, b])} />}
          {images.length > 0 && (
            <div className="mt-3 grid grid-cols-5 gap-2">
              {previews.map((u, i) => (
                <div key={u} className="group relative aspect-square overflow-hidden rounded-lg ring-1 ring-white/10">
                  <img src={u} className="h-full w-full object-cover" alt="" />
                  <button onClick={() => setImages(images.filter((_, j) => j !== i))} className="absolute right-1 top-1 hidden rounded bg-black/70 p-0.5 text-snow group-hover:block"><X className="h-3 w-3" /></button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}

function FromCamera({ worker, onClose, onDone }: { worker: Worker | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const cams = useQuery(() => api.cameras(), [], { enabled: !!worker });
  const [cam, setCam] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const running = (cams.data ?? []).filter((c) => c.live.running);
  useEffect(() => { if (running.length && !cam) setCam(running[0].id); }, [running, cam]);
  const capture = async () => {
    if (!worker || !cam) return;
    setBusy(true);
    try {
      const r = await api.addFaceFromCamera(worker.id, cam);
      if (r.faces_added) toast.success('Face captured from camera');
      else toast.error('No face captured', r.errors.join(' · '));
      onDone();
    } catch (e) {
      toast.error('Capture failed', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={!!worker} onClose={onClose} title={`Capture ${worker?.name}'s face from a camera`} size="lg"
      footer={<><Button variant="ghost" onClick={onClose}>Close</Button><Button variant="primary" loading={busy} disabled={!cam} icon={<ScanFace className="h-4 w-4" />} onClick={capture}>Capture now</Button></>}>
      {running.length === 0 ? <p className="text-sm text-slate-400">Start a camera first.</p> : (
        <div className="space-y-3">
          <Select value={cam ?? ''} onChange={(e) => setCam(Number(e.target.value))}>{running.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
          {cam && <img src={authUrl(`/cameras/${cam}/snapshot?_=${Date.now()}`)} className="w-full rounded-xl" alt="" />}
          <p className="text-xs text-slate-500">Ask the worker to look at the camera alone in the frame, then press Capture. Repeat 2-3 times from slightly different angles.</p>
        </div>
      )}
    </Modal>
  );
}

export default function Workers() {
  const { can } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();
  const list = useQuery(() => api.workers(), []);
  const status = useQuery(() => api.faceStatus(), []);
  const [form, setForm] = useState<{ open: boolean; editing: Worker | null }>({ open: false, editing: null });
  const [fromCam, setFromCam] = useState<Worker | null>(null);
  const [q, setQ] = useState('');
  const staff = can('admin', 'supervisor');
  const refresh = () => { list.refetch(true); status.refetch(true); };

  const filtered = (list.data ?? []).filter((w) => `${w.name} ${w.employee_code} ${w.department}`.toLowerCase().includes(q.toLowerCase()));

  const removeWorker = async (w: Worker) => {
    if (!(await confirm({ title: `Delete ${w.name}?`, text: 'Their face data is deleted. Past events keep the name.', danger: true, confirmLabel: 'Delete' }))) return;
    await api.deleteWorker(w.id);
    toast.success('Worker deleted');
    refresh();
  };
  const removeFace = async (id: number) => {
    await api.deleteFace(id);
    refresh();
  };

  return (
    <>
      <PageHeader title="Workers & face recognition"
        subtitle={status.data ? (status.data.available ? `${status.data.embeddings} face samples enrolled · recognised workers are named in alerts` : `Face engine unavailable: ${status.data.error}`) : ' '}
        actions={<>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            <Input className="w-56 pl-9" placeholder="Search workers" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {staff && <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setForm({ open: true, editing: null })}>Add worker</Button>}
        </>} />

      {list.loading && !list.data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-44" />)}</div>
      ) : filtered.length === 0 ? (
        <Card><Empty icon={<Users className="h-5 w-5" />} title={q ? 'No match' : 'No workers enrolled'}
          text="Enrol workers with a few face photos so every alert says exactly who it is."
          action={staff && !q && <Button variant="primary" onClick={() => setForm({ open: true, editing: null })}>Add first worker</Button>} /></Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {filtered.map((w) => (
            <Card key={w.id} className="flex flex-col p-4">
              <div className="flex items-start gap-3">
                <div className="h-14 w-14 shrink-0 overflow-hidden rounded-xl bg-white/[0.05] ring-1 ring-white/10">
                  {w.faces[0] ? <img src={authUrl(`/workers/faces/${w.faces[0].id}/image`)} className="h-full w-full object-cover" alt="" />
                    : <UserRound className="m-auto mt-3.5 h-7 w-7 text-slate-500" />}
                </div>
                <div className="min-w-0 flex-1">
                  <h3 className="truncate font-semibold text-white">{w.name}</h3>
                  <p className="truncate text-xs text-slate-400">{[w.employee_code, w.department].filter(Boolean).join(' · ') || 'No details'}</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <Badge className={w.faces.length >= 3 ? 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/30' : w.faces.length ? 'bg-amber-500/15 text-amber-300 ring-amber-400/30' : 'bg-red-500/15 text-red-300 ring-red-400/30'}>
                      {w.faces.length} face{w.faces.length === 1 ? '' : 's'}
                    </Badge>
                    {w.violations > 0 && <Badge className="bg-orange-500/15 text-orange-300 ring-orange-400/30">{w.violations} PPE violation{w.violations === 1 ? '' : 's'}</Badge>}
                  </div>
                </div>
              </div>
              {w.faces.length > 1 && (
                <div className="mt-3 flex gap-1.5 overflow-x-auto">
                  {w.faces.map((f) => (
                    <div key={f.id} className="group relative h-10 w-10 shrink-0 overflow-hidden rounded-md ring-1 ring-white/10">
                      <img src={authUrl(`/workers/faces/${f.id}/image`)} className="h-full w-full object-cover" alt="" />
                      {staff && <button onClick={() => removeFace(f.id)} className="absolute inset-0 hidden place-items-center bg-black/70 text-red-200 group-hover:grid"><Trash2 className="h-3.5 w-3.5" /></button>}
                    </div>
                  ))}
                </div>
              )}
              {w.faces.length < 3 && <p className="mt-2 text-xs text-amber-300/80">Add {3 - w.faces.length} more photo{3 - w.faces.length === 1 ? '' : 's'} for reliable recognition.</p>}
              {staff && (
                <div className={cn('mt-auto flex gap-2 pt-3')}>
                  <Button size="sm" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setForm({ open: true, editing: w })}>Edit / add photos</Button>
                  <Button size="sm" variant="ghost" icon={<ScanFace className="h-3.5 w-3.5" />} onClick={() => setFromCam(w)}>From camera</Button>
                  <Button size="sm" variant="ghost" className="ml-auto text-red-300" onClick={() => removeWorker(w)}><Trash2 className="h-3.5 w-3.5" /></Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      <WorkerForm open={form.open} editing={form.editing} onClose={() => setForm({ open: false, editing: null })} onSaved={refresh} />
      <FromCamera worker={fromCam} onClose={() => setFromCam(null)} onDone={refresh} />
    </>
  );
}
