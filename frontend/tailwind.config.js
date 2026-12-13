/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      colors: {
        ink: {
          950: '#06080d',
          900: '#0a0e16',
          850: '#0e131d',
          800: '#121926',
          750: '#172031',
          700: '#1d283c',
          600: '#2a3852',
          500: '#3b4c6b',
        },
        brand: { DEFAULT: '#facc15', soft: '#fde68a', deep: '#ca8a04' },
        ok: '#34d399',
        warn: '#fb923c',
        bad: '#f87171',
        info: '#38bdf8',
        ident: '#a78bfa',
      },
      boxShadow: {
        card: '0 1px 0 0 rgba(255,255,255,0.03) inset, 0 8px 24px -12px rgba(0,0,0,0.6)',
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
