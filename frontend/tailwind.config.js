/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      colors: {
        // Surfaces and text are CSS variables (see index.css) so the whole UI switches theme with one class.
        ink: {950: 'rgb(var(--ink-950) / <alpha-value>)', 900: 'rgb(var(--ink-900) / <alpha-value>)', 850: 'rgb(var(--ink-850) / <alpha-value>)', 800: 'rgb(var(--ink-800) / <alpha-value>)', 750: 'rgb(var(--ink-750) / <alpha-value>)', 700: 'rgb(var(--ink-700) / <alpha-value>)', 600: 'rgb(var(--ink-600) / <alpha-value>)', 500: 'rgb(var(--ink-500) / <alpha-value>)'},
        slate: {100: 'rgb(var(--slate-100) / <alpha-value>)', 200: 'rgb(var(--slate-200) / <alpha-value>)', 300: 'rgb(var(--slate-300) / <alpha-value>)', 400: 'rgb(var(--slate-400) / <alpha-value>)', 500: 'rgb(var(--slate-500) / <alpha-value>)', 600: 'rgb(var(--slate-600) / <alpha-value>)'},
        white: 'rgb(var(--fg) / <alpha-value>)',  // 'white' = foreground: white on dark, near-black on light
        snow: '#ffffff',  // always white (text over video, toggle knobs)
        onbrand: '#0a0e16',  // text on yellow brand surfaces
        brand: { DEFAULT: '#facc15', soft: '#fde68a', deep: '#ca8a04', fg: 'rgb(var(--brand-fg) / <alpha-value>)' },
        ok: 'rgb(var(--ok) / <alpha-value>)',
        warn: 'rgb(var(--warn) / <alpha-value>)',
        bad: 'rgb(var(--bad) / <alpha-value>)',
        info: 'rgb(var(--info) / <alpha-value>)',
        ident: 'rgb(var(--ident) / <alpha-value>)',
        red: {300: 'rgb(var(--red-300) / <alpha-value>)'},
        emerald: {300: 'rgb(var(--emerald-300) / <alpha-value>)'},
        orange: {300: 'rgb(var(--orange-300) / <alpha-value>)'},
        amber: {200: 'rgb(var(--amber-200) / <alpha-value>)', 300: 'rgb(var(--amber-300) / <alpha-value>)'},
        sky: {300: 'rgb(var(--sky-300) / <alpha-value>)'},
        fuchsia: {300: 'rgb(var(--fuchsia-300) / <alpha-value>)'},
        violet: {300: 'rgb(var(--violet-300) / <alpha-value>)'},
      },
      boxShadow: {
        card: 'var(--shadow-card)',
        glow: '0 0 0 1px rgba(250,204,21,0.35), 0 0 24px -4px rgba(250,204,21,0.35)',
      },
      keyframes: {
        'fade-in': { from: { opacity: 0, transform: 'translateY(4px)' }, to: { opacity: 1, transform: 'none' } },
        'slide-in': { from: { opacity: 0, transform: 'translateX(16px)' }, to: { opacity: 1, transform: 'none' } },
        pulseRing: { '0%': { boxShadow: '0 0 0 0 rgba(248,113,113,0.55)' }, '100%': { boxShadow: '0 0 0 10px rgba(248,113,113,0)' } },
      },
      animation: {
        'fade-in': 'fade-in 180ms ease-out',
        'slide-in': 'slide-in 220ms cubic-bezier(0.2, 0.8, 0.2, 1)',
        'pulse-ring': 'pulseRing 1.4s ease-out infinite',
      },
    },
  },
  plugins: [],
};
