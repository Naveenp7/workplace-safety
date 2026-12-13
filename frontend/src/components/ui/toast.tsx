import { createContext, useCallback, useContext, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import { cn } from '../../lib/format';

type Tone = 'success' | 'error' | 'info' | 'alert';
interface Toast {
  id: number;
  tone: Tone;
  title: string;
  text?: ReactNode;
  image?: string | null;
  onClick?: () => void;
}

interface ToastApi {
  push: (t: Omit<Toast, 'id'>, ms?: number) => void;
  success: (title: string, text?: ReactNode) => void;
  error: (title: string, text?: ReactNode) => void;
}

const Ctx = createContext<ToastApi | null>(null);
let nextId = 1;

const ICON = {
  success: <CheckCircle2 className="h-5 w-5 text-ok" />,
  error: <XCircle className="h-5 w-5 text-bad" />,
  info: <Info className="h-5 w-5 text-info" />,
  alert: <AlertTriangle className="h-5 w-5 text-bad" />,
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const remove = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const push = useCallback((t: Omit<Toast, 'id'>, ms = 5000) => {
    const id = nextId++;
    setToasts((all) => [...all.slice(-4), { ...t, id }]);
    window.setTimeout(() => remove(id), ms);
  }, [remove]);
  const api: ToastApi = {
    push,
    success: (title, text) => push({ tone: 'success', title, text }, 3500),
    error: (title, text) => push({ tone: 'error', title, text }, 6000),
  };
  return (
    <Ctx.Provider value={api}>
      {children}
      {createPortal(
        <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
          {toasts.map((t) => (
            <div
              key={t.id}
              onClick={() => { t.onClick?.(); remove(t.id); }}
              className={cn('pointer-events-auto flex gap-3 overflow-hidden rounded-xl border bg-ink-800/95 p-3 shadow-2xl backdrop-blur animate-slide-in',
                t.onClick && 'cursor-pointer hover:bg-ink-750',
                t.tone === 'alert' ? 'border-red-400/40' : 'border-white/10')}
            >
              {t.image ? <img src={t.image} className="h-14 w-14 shrink-0 rounded-lg object-cover" alt="" /> : <div className="mt-0.5">{ICON[t.tone]}</div>}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-white">{t.title}</p>
                {t.text && <div className="mt-0.5 text-xs leading-relaxed text-slate-400">{t.text}</div>}
              </div>
              <button className="self-start text-slate-500 hover:text-white" onClick={(e) => { e.stopPropagation(); remove(t.id); }}>
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
        </div>,
        document.body,
      )}
    </Ctx.Provider>
  );
}

export function useToast() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useToast outside ToastProvider');
  return ctx;
}
