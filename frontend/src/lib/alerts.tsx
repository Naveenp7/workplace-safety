import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLiveMessages } from '../hooks/useLive';
import { useToast } from '../components/ui/toast';
import type { LiveNotification, SafetyEvent } from './types';
import { eventLabel } from './format';

interface AlertsState {
  items: LiveNotification[];
  unread: number;
  markRead: () => void;
  clear: () => void;
  sound: boolean;
  setSound: (v: boolean) => void;
  desktop: NotificationPermission | 'unsupported';
  enableDesktop: () => Promise<void>;
  /** Bumps whenever an event is created/updated so pages can refresh. */
  eventsVersion: number;
  lastEvent: SafetyEvent | null;
}

const Ctx = createContext<AlertsState | null>(null);
const SOUND_KEY = 'safetyai.sound';

function beep(severity: string) {
  try {
    const AC = window.AudioContext || (window as any).webkitAudioContext;
    const ctx = new AC();
    const tones = severity === 'critical' || severity === 'high' ? [880, 660, 880] : [740];
    tones.forEach((f, i) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'sine';
      o.frequency.value = f;
      const t = ctx.currentTime + i * 0.18;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.18, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      o.connect(g).connect(ctx.destination);
      o.start(t);
      o.stop(t + 0.17);
    });
    window.setTimeout(() => ctx.close(), 1000);
  } catch {
    /* audio blocked until user interacts */
  }
}

export function AlertsProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<LiveNotification[]>([]);
  const [unread, setUnread] = useState(0);
  const [sound, setSoundState] = useState(() => localStorage.getItem(SOUND_KEY) !== '0');
  const [desktop, setDesktop] = useState<NotificationPermission | 'unsupported'>(
    typeof Notification === 'undefined' ? 'unsupported' : Notification.permission);
  const [eventsVersion, setEventsVersion] = useState(0);
  const [lastEvent, setLastEvent] = useState<SafetyEvent | null>(null);
  const toast = useToast();
  const navigate = useNavigate();
  const soundRef = useRef(sound);
  soundRef.current = sound;

  useLiveMessages((msg) => {
    if (msg.type === 'event' || msg.type === 'event_updated' || msg.type === 'events_bulk_updated') {
      setEventsVersion((v) => v + 1);
      if (msg.type === 'event') setLastEvent(msg.event);
      return;
    }
    if (msg.type !== 'notification') return;
    const n = msg as LiveNotification;
    setItems((all) => [n, ...all].slice(0, 50));
    setUnread((u) => u + 1);
    const open = () => navigate(n.event_id ? `/events?id=${n.event_id}` : '/events');
    toast.push({
      tone: 'alert',
      title: n.title || eventLabel(n.event_type),
      text: [n.worker_name || 'Unidentified worker', n.zone_name, n.camera_name].filter(Boolean).join(' · '),
      image: n.snapshot,
      onClick: open,
    }, 8000);
    if (soundRef.current) beep(n.severity);
    if (typeof Notification !== 'undefined' && Notification.permission === 'granted' && document.visibilityState !== 'visible') {
      const note = new Notification(`⚠ ${n.title || eventLabel(n.event_type)}`, {
        body: [n.message, n.worker_name && `Worker: ${n.worker_name}`, n.zone_name && `Zone: ${n.zone_name}`].filter(Boolean).join('\n'),
        icon: n.snapshot || '/favicon.svg',
        tag: `event-${n.event_id}`,
      });
      note.onclick = () => {
        window.focus();
        open();
      };
    }
  });

  const setSound = useCallback((v: boolean) => {
    setSoundState(v);
    localStorage.setItem(SOUND_KEY, v ? '1' : '0');
  }, []);

  const enableDesktop = useCallback(async () => {
    if (typeof Notification === 'undefined') return;
    setDesktop(await Notification.requestPermission());
  }, []);

  useEffect(() => {
    document.title = unread ? `(${unread}) SafetyAI` : 'SafetyAI';
  }, [unread]);

  const value = useMemo<AlertsState>(() => ({
    items, unread, sound, setSound, desktop, enableDesktop, eventsVersion, lastEvent,
    markRead: () => setUnread(0),
    clear: () => { setItems([]); setUnread(0); },
  }), [items, unread, sound, setSound, desktop, enableDesktop, eventsVersion, lastEvent]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAlerts() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useAlerts outside AlertsProvider');
  return ctx;
}
