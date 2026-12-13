import { useEffect, useRef, useState } from 'react';
import { live, type ConnStatus } from '../lib/live';
import type { FrameMeta } from '../lib/types';

/** Latest metadata per camera, throttled for React rendering (video drawing bypasses React). */
export function useLiveMeta(cameraIds: number[], throttleMs = 500) {
  const [metas, setMetas] = useState<Record<number, FrameMeta>>({});
  const pending = useRef<Record<number, FrameMeta>>({});
  const key = cameraIds.join(',');

  useEffect(() => {
    const offs = cameraIds.map((id) => live.subscribe(id, ({ meta }) => {
      pending.current[id] = meta;
    }, false));
    const t = window.setInterval(() => {
      if (Object.keys(pending.current).length) {
        const next = pending.current;
        pending.current = {};
        setMetas((m) => ({ ...m, ...next }));
      }
    }, throttleMs);
    return () => {
      offs.forEach((o) => o());
      window.clearInterval(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, throttleMs]);

  return metas;
}

export function useLiveMessages(handler: (msg: any) => void) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => live.onMessage((m) => ref.current(m)), []);
}

export function useConnStatus() {
  const [s, setS] = useState<ConnStatus>(live.status);
  useEffect(() => live.onStatus(setS), []);
  return s;
}
