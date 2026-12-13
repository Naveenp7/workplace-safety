import type { FrameMeta } from './types';

export interface LiveFrame {
  meta: FrameMeta;
  image: ImageBitmap | null;
}

type FrameListener = (f: LiveFrame) => void;
type MessageListener = (msg: any) => void;
type StatusListener = (s: ConnStatus) => void;
export type ConnStatus = 'connecting' | 'open' | 'closed';

/** Single multiplexed WebSocket for live video frames + alerts. */
class LiveConnection {
  private ws: WebSocket | null = null;
  private token: string | null = null;
  private retry = 0;
  private timer: number | null = null;
  private frameListeners = new Map<number, Set<{ fn: FrameListener; video: boolean }>>();
  private messageListeners = new Set<MessageListener>();
  private statusListeners = new Set<StatusListener>();
  status: ConnStatus = 'closed';

  connect(token: string) {
    if (this.token === token && this.ws && this.ws.readyState <= 1) return;
    this.token = token;
    this.open();
  }

  disconnect() {
    this.token = null;
    if (this.timer) window.clearTimeout(this.timer);
    this.ws?.close();
    this.ws = null;
    this.setStatus('closed');
  }

  private setStatus(s: ConnStatus) {
    this.status = s;
    this.statusListeners.forEach((l) => l(s));
  }

  private open() {
    if (!this.token) return;
    this.ws?.close();
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${location.host}/ws/live?token=${encodeURIComponent(this.token)}`);
    ws.binaryType = 'arraybuffer';
    this.ws = ws;
    this.setStatus('connecting');
    ws.onopen = () => {
      this.retry = 0;
      this.setStatus('open');
      this.sendSubscription();
    };
    ws.onclose = (ev) => {
      if (this.ws !== ws) return;
      this.setStatus('closed');
      if (ev.code === 4401 || !this.token) return;
      const delay = Math.min(1000 * 2 ** this.retry++, 10000);
      this.timer = window.setTimeout(() => this.open(), delay);
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data === 'string') {
        try {
          const msg = JSON.parse(ev.data);
          this.messageListeners.forEach((l) => l(msg));
        } catch {
          /* ignore */
        }
        return;
      }
      this.handleFrame(ev.data as ArrayBuffer);
    };
  }

  private async handleFrame(buf: ArrayBuffer) {
    const view = new DataView(buf);
    const n = view.getUint32(0);
    const meta: FrameMeta = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n)));
    const listeners = this.frameListeners.get(meta.camera_id);
    if (!listeners || listeners.size === 0) return;
    let image: ImageBitmap | null = null;
    if (buf.byteLength > 4 + n) {
      try {
        image = await createImageBitmap(new Blob([new Uint8Array(buf, 4 + n)], { type: 'image/jpeg' }));
      } catch {
        image = null;
      }
    }
    listeners.forEach((l) => l.fn({ meta, image }));
  }

  private sendSubscription() {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const cameras = [...this.frameListeners.entries()].filter(([, s]) => s.size > 0).map(([id]) => id);
    const video = [...this.frameListeners.values()].some((s) => [...s].some((l) => l.video));
    this.ws.send(JSON.stringify({ type: 'subscribe', cameras, video }));
  }

  subscribe(cameraId: number, fn: FrameListener, video = true): () => void {
    const entry = { fn, video };
    if (!this.frameListeners.has(cameraId)) this.frameListeners.set(cameraId, new Set());
    this.frameListeners.get(cameraId)!.add(entry);
    this.sendSubscription();
    return () => {
      this.frameListeners.get(cameraId)?.delete(entry);
      this.sendSubscription();
    };
  }

  onMessage(fn: MessageListener): () => void {
    this.messageListeners.add(fn);
    return () => this.messageListeners.delete(fn);
  }

  onStatus(fn: StatusListener): () => void {
    this.statusListeners.add(fn);
    fn(this.status);
    return () => this.statusListeners.delete(fn);
  }
}

export const live = new LiveConnection();
