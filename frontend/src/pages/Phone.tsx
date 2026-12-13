import { useEffect, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Camera, HardHat, Pause, Play, RefreshCw, SwitchCamera } from 'lucide-react';
import { getToken } from '../lib/api';
import { Button, LiveDot } from '../components/ui';

/** Phone turns into a site camera: captures with getUserMedia and pushes JPEG frames over a WebSocket. */
export default function Phone() {
  const { cameraId } = useParams();
  const [params] = useSearchParams();
  const token = params.get('t') || getToken() || '';
  const video = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState<'environment' | 'user'>('environment');
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState('Ready');
  const [fps, setFps] = useState(0);
  const [sent, setSent] = useState(0);
  const [quality, setQuality] = useState<'low' | 'high'>('low');
  const wsRef = useRef<WebSocket | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wakeRef = useRef<any>(null);

  const stop = () => {
    setRunning(false);
    wsRef.current?.close();
    wsRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    wakeRef.current?.release?.().catch(() => {});
    setStatus('Stopped');
  };

  useEffect(() => () => stop(), []);

  const start = async () => {
    if (!window.isSecureContext || !navigator.mediaDevices) {
      setStatus('The camera needs HTTPS. Open the link from the QR code (https://…).');
      return;
    }
    try {
      setStatus('Opening camera…');
      const w = quality === 'high' ? 1280 : 960;
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facing }, width: { ideal: w }, height: { ideal: Math.round((w * 9) / 16) } }, audio: false,
      });
      streamRef.current = stream;
      if (video.current) {
        video.current.srcObject = stream;
        await video.current.play();
      }
      try { wakeRef.current = await (navigator as any).wakeLock?.request('screen'); } catch { /* optional */ }
      const proto = location.protocol === 'https:' ? 'wss' : 'ws';
      const ws = new WebSocket(`${proto}://${location.host}/ws/ingest/${cameraId}?token=${encodeURIComponent(token)}`);
      ws.binaryType = 'arraybuffer';
      wsRef.current = ws;
      ws.onopen = () => { setStatus('Streaming to SafetyAI'); setRunning(true); pump(ws); };
      ws.onclose = (e) => {
        if (wsRef.current === ws) {
          setRunning(false);
          setStatus(e.code === 4401 ? 'Link expired or not allowed - scan a new QR code.' : 'Disconnected');
        }
      };
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(e.data);
          if (m.type === 'error') setStatus(m.message);
        } catch { /* ignore */ }
      };
    } catch (e) {
      setStatus(`Camera error: ${(e as Error).message}`);
    }
  };

  const pump = (ws: WebSocket) => {
    const canvas = document.createElement('canvas');
    let count = 0;
    let last = performance.now();
    let busy = false;
    const tick = () => {
      if (wsRef.current !== ws || ws.readyState !== WebSocket.OPEN) return;
      const v = video.current;
      if (v && v.videoWidth && !busy && ws.bufferedAmount < 256 * 1024) {
        busy = true;
        canvas.width = v.videoWidth;
        canvas.height = v.videoHeight;
        canvas.getContext('2d')!.drawImage(v, 0, 0);
        canvas.toBlob((b) => {
          busy = false;
          if (b && ws.readyState === WebSocket.OPEN) {
            b.arrayBuffer().then((buf) => ws.send(buf));
            count++;
            setSent((s) => s + 1);
          }
        }, 'image/jpeg', 0.72);
      }
      const now = performance.now();
      if (now - last > 1000) {
        setFps((count * 1000) / (now - last));
        count = 0;
        last = now;
      }
      window.setTimeout(tick, 1000 / 12);
    };
    tick();
  };

  return (
    <div className="dark flex min-h-full flex-col bg-black text-white">
      <div className="flex items-center gap-3 px-4 py-3">
        <div className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-onbrand"><HardHat className="h-4 w-4" /></div>
        <div className="flex-1">
          <div className="text-sm font-semibold">SafetyAI phone camera</div>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">{running && <LiveDot color="#f87171" />}{status}</div>
        </div>
        {running && <span className="font-mono text-[11px] text-slate-400">{fps.toFixed(1)} fps · {sent}</span>}
      </div>
      <div className="relative flex-1">
        <video ref={video} playsInline muted className="absolute inset-0 h-full w-full object-contain" />
        {!running && (
          <div className="absolute inset-0 grid place-items-center p-6 text-center">
            <div className="max-w-xs space-y-4">
              <Camera className="mx-auto h-10 w-10 text-slate-500" />
              <p className="text-sm text-slate-300">Mount the phone where it can see the work area, plug in the charger, then start.</p>
              <div className="flex justify-center gap-2">
                <Button size="sm" variant={quality === 'low' ? 'primary' : 'secondary'} onClick={() => setQuality('low')}>Fast (960p)</Button>
                <Button size="sm" variant={quality === 'high' ? 'primary' : 'secondary'} onClick={() => setQuality('high')}>Sharp (1280p)</Button>
              </div>
            </div>
          </div>
        )}
      </div>
      <div className="flex items-center justify-center gap-3 p-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <Button variant="secondary" size="md" icon={<SwitchCamera className="h-4 w-4" />} disabled={running}
          onClick={() => setFacing(facing === 'environment' ? 'user' : 'environment')}>{facing === 'environment' ? 'Back camera' : 'Front camera'}</Button>
        {running
          ? <Button variant="danger" className="h-12 px-8" icon={<Pause className="h-5 w-5" />} onClick={stop}>Stop</Button>
          : <Button variant="primary" className="h-12 px-8" icon={status === 'Disconnected' ? <RefreshCw className="h-5 w-5" /> : <Play className="h-5 w-5" />} onClick={start}>Start streaming</Button>}
      </div>
    </div>
  );
}
