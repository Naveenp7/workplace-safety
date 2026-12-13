import { useEffect, useRef, useState } from 'react';
import { CameraOff, Loader2 } from 'lucide-react';
import { live } from '../../lib/live';
import type { FrameMeta, LiveWorker } from '../../lib/types';
import { WORKER_STATUS, cn } from '../../lib/format';

export interface OverlayOptions {
  boxes: boolean;
  skeleton: boolean;
  zones: boolean;
  labels: boolean;
}

export const DEFAULT_OVERLAY: OverlayOptions = { boxes: true, skeleton: false, zones: true, labels: true };

const SKELETON: [number, number][] = [
  [5, 7], [7, 9], [6, 8], [8, 10], [5, 6], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [0, 5], [0, 6],
];

function workerColor(w: LiveWorker) {
  if (w.fallen) return '#e879f9';
  if (!w.enforced && w.status !== 'verifying') return '#64748b';
  return WORKER_STATUS[w.status]?.color ?? '#94a3b8';
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function drawTag(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, bg: string, s: number, fg = '#0a0e16') {
  ctx.font = `600 ${Math.round(12 * s)}px Inter, sans-serif`;
  const pad = 5 * s;
  const w = ctx.measureText(text).width + pad * 2;
  const h = 18 * s;
  const ty = Math.max(0, y - h);
  roundRect(ctx, x, ty, w, h, 4 * s);
  ctx.fillStyle = bg;
  ctx.fill();
  ctx.fillStyle = fg;
  ctx.fillText(text, x + pad, ty + 13 * s);
  return w;
}

export function drawOverlay(ctx: CanvasRenderingContext2D, meta: FrameMeta, opts: OverlayOptions, sx: number, sy: number) {
  const s = Math.max(0.7, Math.min(1.6, (ctx.canvas.width / 960)));
  if (opts.zones) {
    for (const z of meta.zones) {
      if (z.points.length < 3) continue;
      ctx.beginPath();
      z.points.forEach((p, i) => {
        const x = p.x * ctx.canvas.width;
        const y = p.y * ctx.canvas.height;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.closePath();
      ctx.fillStyle = `${z.color}22`;
      ctx.fill();
      ctx.setLineDash([6 * s, 5 * s]);
      ctx.lineWidth = 1.5 * s;
      ctx.strokeStyle = `${z.color}cc`;
      ctx.stroke();
      ctx.setLineDash([]);
      if (opts.labels) {
        const p = z.points[0];
        drawTag(ctx, z.name, p.x * ctx.canvas.width + 4, p.y * ctx.canvas.height + 20 * s, `${z.color}dd`, s * 0.9);
      }
    }
  }
  for (const o of meta.obstacles) {
    const [x1, y1, x2, y2] = o.bbox;
    ctx.strokeStyle = '#facc15';
    ctx.lineWidth = 2 * s;
    ctx.setLineDash([4 * s, 3 * s]);
    ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
    ctx.setLineDash([]);
    if (opts.labels) drawTag(ctx, `${o.label} · ${o.seconds.toFixed(0)}s`, x1 * sx, y1 * sy, '#facc15', s * 0.9);
  }
  for (const w of meta.workers) {
    const color = workerColor(w);
    const [x1, y1, x2, y2] = w.bbox;
    const X = x1 * sx;
    const Y = y1 * sy;
    const W = (x2 - x1) * sx;
    const H = (y2 - y1) * sy;
    if (opts.skeleton && w.keypoints) {
      ctx.strokeStyle = `${color}cc`;
      ctx.lineWidth = 2 * s;
      for (const [a, b] of SKELETON) {
        const pa = w.keypoints[a];
        const pb = w.keypoints[b];
        if (!pa || !pb || pa[2] < 0.35 || pb[2] < 0.35) continue;
        ctx.beginPath();
        ctx.moveTo(pa[0] * sx, pa[1] * sy);
        ctx.lineTo(pb[0] * sx, pb[1] * sy);
        ctx.stroke();
      }
      ctx.fillStyle = color;
      for (const p of w.keypoints) {
        if (p[2] < 0.35) continue;
        ctx.beginPath();
        ctx.arc(p[0] * sx, p[1] * sy, 2.5 * s, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    if (opts.boxes) {
      // corner brackets look cleaner than full rectangles on busy scenes
      const c = Math.min(W, H) * 0.22;
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.5 * s;
      ctx.beginPath();
      ctx.moveTo(X, Y + c); ctx.lineTo(X, Y); ctx.lineTo(X + c, Y);
      ctx.moveTo(X + W - c, Y); ctx.lineTo(X + W, Y); ctx.lineTo(X + W, Y + c);
      ctx.moveTo(X + W, Y + H - c); ctx.lineTo(X + W, Y + H); ctx.lineTo(X + W - c, Y + H);
      ctx.moveTo(X + c, Y + H); ctx.lineTo(X, Y + H); ctx.lineTo(X, Y + H - c);
      ctx.stroke();
      ctx.lineWidth = 1 * s;
      ctx.strokeStyle = `${color}55`;
      ctx.strokeRect(X, Y, W, H);
      for (const item of ['helmet', 'vest'] as const) {
        const st = w[item];
        if (st?.bbox && st.worn) {
          const [a, b, c2, d] = st.bbox;
          ctx.strokeStyle = '#34d399aa';
          ctx.lineWidth = 1.5 * s;
          ctx.strokeRect(a * sx, b * sy, (c2 - a) * sx, (d - b) * sy);
        }
      }
      if (w.face_bbox) {
        const [a, b, c2, d] = w.face_bbox;
        ctx.strokeStyle = '#a78bfa';
        ctx.lineWidth = 1.5 * s;
        ctx.strokeRect(a * sx, b * sy, (c2 - a) * sx, (d - b) * sy);
      }
    }
    if (opts.labels) {
      const st = w.fallen ? 'FALL' : (WORKER_STATUS[w.status]?.label ?? w.status);
      const name = w.name || `#${w.id}`;
      const off = drawTag(ctx, name, X, Y - 2, w.name ? '#a78bfa' : '#cbd5e1', s);
      drawTag(ctx, st, X + off + 3 * s, Y - 2, color, s);
    }
  }
}

interface Props {
  cameraId: number;
  overlay?: OverlayOptions;
  className?: string;
  onMeta?: (m: FrameMeta) => void;
  fit?: 'contain' | 'cover';
  showStats?: boolean;
}

/** Renders the live annotated stream of one camera on a canvas (decoding happens off React state). */
export function LiveView({ cameraId, overlay = DEFAULT_OVERLAY, className, onMeta, fit = 'contain', showStats = true }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const overlayRef = useRef(overlay);
  overlayRef.current = overlay;
  const metaCb = useRef(onMeta);
  metaCb.current = onMeta;
  const [state, setState] = useState<'waiting' | 'live' | 'stale'>('waiting');
  const [stats, setStats] = useState<{ fps: number; latency: number; notice?: string } | null>(null);
  const lastFrame = useRef(0);

  useEffect(() => {
    setState('waiting');
    let raf = 0;
    let pending: { meta: FrameMeta; image: ImageBitmap | null } | null = null;
    const off = live.subscribe(cameraId, (f) => {
      if (pending?.image) pending.image.close();
      pending = f;
      if (!raf) raf = requestAnimationFrame(paint);
    });
    function paint() {
      raf = 0;
      const f = pending;
      pending = null;
      const canvas = canvasRef.current;
      if (!f || !canvas) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      if (f.image) {
        if (canvas.width !== f.image.width || canvas.height !== f.image.height) {
          canvas.width = f.image.width;
          canvas.height = f.image.height;
        }
        ctx.drawImage(f.image, 0, 0);
        f.image.close();
        const sx = canvas.width / (f.meta.frame_w || canvas.width);
        const sy = canvas.height / (f.meta.frame_h || canvas.height);
        drawOverlay(ctx, f.meta, overlayRef.current, sx, sy);
      }
      lastFrame.current = Date.now();
      metaCb.current?.(f.meta);
      setState('live');
    }
    const statTimer = window.setInterval(() => {
      if (lastFrame.current && Date.now() - lastFrame.current > 4000) setState('stale');
    }, 1000);
    return () => {
      off();
      cancelAnimationFrame(raf);
      window.clearInterval(statTimer);
    };
  }, [cameraId]);

  return (
    <div className={cn('dark relative overflow-hidden bg-black', className)}>
      <canvas
        ref={canvasRef}
        className={cn('h-full w-full', fit === 'cover' ? 'object-cover' : 'object-contain', state === 'waiting' && 'opacity-0')}
      />
      {showStats && <StatsProbe cameraId={cameraId} onStats={setStats} />}
      {state !== 'live' && (
        <div className="absolute inset-0 grid place-items-center">
          <div className="flex flex-col items-center gap-2 text-center text-xs text-slate-400">
            {state === 'waiting' ? <Loader2 className="h-6 w-6 animate-spin text-slate-500" /> : <CameraOff className="h-6 w-6 text-slate-500" />}
            <span>{state === 'waiting' ? 'Connecting to camera…' : 'No video - camera stopped or reconnecting'}</span>
          </div>
        </div>
      )}
      {showStats && stats && state === 'live' && (
        <div className="pointer-events-none absolute bottom-2 right-2 rounded-md bg-black/60 px-2 py-1 font-mono text-[10px] text-slate-300 backdrop-blur">
          {stats.fps.toFixed(1)} fps · {Math.round(stats.latency)} ms
        </div>
      )}
      {stats?.notice && state === 'live' && (
        <div className="pointer-events-none absolute left-2 top-2 rounded-md bg-amber-500/90 px-2 py-1 text-[11px] font-medium text-onbrand">{stats.notice}</div>
      )}
    </div>
  );
}

function StatsProbe({ cameraId, onStats }: { cameraId: number; onStats: (s: { fps: number; latency: number; notice?: string }) => void }) {
  useEffect(() => {
    let last: FrameMeta | null = null;
    const off = live.subscribe(cameraId, ({ meta }) => { last = meta; }, false);
    const t = window.setInterval(() => {
      if (last) onStats({ fps: last.fps, latency: last.latency_ms, notice: last.notice });
    }, 1000);
    return () => {
      off();
      window.clearInterval(t);
    };
  }, [cameraId, onStats]);
  return null;
}
