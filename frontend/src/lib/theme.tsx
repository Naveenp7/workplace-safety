import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';

export type Theme = 'light' | 'dark';
const KEY = 'safetyai.theme';

function initial(): Theme {
  try {
    return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

interface ThemeCtx {
  theme: Theme;
  setTheme: (t: Theme) => void;
  toggle: () => void;
}

const Ctx = createContext<ThemeCtx>({ theme: 'light', setTheme: () => {}, toggle: () => {} });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(initial);
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    document.querySelector('meta[name=theme-color]')?.setAttribute('content', theme === 'dark' ? '#0a0e16' : '#f3f5f9');
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      /* private mode */
    }
  }, [theme]);
  const toggle = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), []);
  return <Ctx.Provider value={{ theme, setTheme, toggle }}>{children}</Ctx.Provider>;
}

export const useTheme = () => useContext(Ctx);

/** Colours for SVG charts (Recharts props cannot read CSS variables). */
export function useChartColors() {
  const dark = useTheme().theme === 'dark';
  return {
    grid: dark ? 'rgba(255,255,255,0.05)' : 'rgba(15,23,42,0.07)',
    axis: dark ? '#64748b' : '#64748b',
    label: dark ? '#94a3b8' : '#475569',
    cursor: dark ? 'rgba(255,255,255,0.03)' : 'rgba(15,23,42,0.04)',
    empty: dark ? 'rgba(255,255,255,0.035)' : 'rgba(15,23,42,0.05)',
  };
}
