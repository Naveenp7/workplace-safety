import { useState } from 'react';
import { Navigate } from 'react-router-dom';
import { HardHat, Lock, ShieldCheck, User, Eye, Users, Bell } from 'lucide-react';
import { useAuth } from '../lib/auth';
import { Button, Input } from '../components/ui';

export default function Login() {
  const { user, login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError((err as Error).message || 'Sign in failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative flex min-h-full items-center justify-center overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{ backgroundImage: 'repeating-linear-gradient(-45deg, #facc15 0 18px, transparent 18px 36px)', maskImage: 'radial-gradient(ellipse at center, black 0%, transparent 70%)' }} />
      <div className="relative grid w-full max-w-4xl overflow-hidden rounded-3xl border border-white/10 bg-ink-850/90 shadow-2xl backdrop-blur md:grid-cols-2">
        <div className="hidden flex-col justify-between bg-gradient-to-br from-ink-800 to-ink-950 p-10 md:flex">
          <div className="flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-xl bg-brand text-onbrand shadow-glow"><HardHat className="h-6 w-6" strokeWidth={2.4} /></div>
            <div>
              <div className="text-lg font-bold text-white">SafetyAI</div>
              <div className="text-xs uppercase tracking-[0.16em] text-slate-500">Workplace safety intelligence</div>
            </div>
          </div>
          <div className="space-y-5">
            <h2 className="text-2xl font-semibold leading-snug text-white">Every worker in PPE.<br />Every risk spotted early.</h2>
            {[
              [<ShieldCheck key="a" className="h-4 w-4" />, 'Helmet & vest checks on every person, every frame'],
              [<Eye key="b" className="h-4 w-4" />, 'Falls, restricted zones and blocked walkways'],
              [<Users key="c" className="h-4 w-4" />, 'Face recognition puts a name on every alert'],
              [<Bell key="d" className="h-4 w-4" />, 'Supervisors alerted instantly on the dashboard or WhatsApp'],
            ].map(([icon, text], i) => (
              <div key={i} className="flex items-center gap-3 text-sm text-slate-300">
                <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand/10 text-brand-fg">{icon}</span>{text}
              </div>
            ))}
          </div>
          <p className="text-xs text-slate-500">Runs fully on your own computer - no cloud, no subscription.</p>
        </div>
        <form onSubmit={submit} className="flex flex-col justify-center gap-5 p-8 sm:p-10">
          <div className="md:hidden">
            <div className="mb-6 flex items-center gap-3">
              <div className="grid h-10 w-10 place-items-center rounded-xl bg-brand text-onbrand"><HardHat className="h-5 w-5" /></div>
              <span className="text-lg font-bold text-white">SafetyAI</span>
            </div>
          </div>
          <div>
            <h1 className="text-xl font-semibold text-white">Sign in</h1>
            <p className="mt-1 text-sm text-slate-400">Use your SafetyAI account.</p>
          </div>
          <label className="block">
            <span className="label">Username</span>
            <div className="relative">
              <User className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <Input className="pl-9" autoFocus autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required />
            </div>
          </label>
          <label className="block">
            <span className="label">Password</span>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <Input className="pl-9" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
          </label>
          {error && <div className="rounded-lg border border-red-400/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">{error}</div>}
          <Button type="submit" variant="primary" loading={busy} className="h-10">Sign in</Button>
          <p className="text-xs text-slate-500">First start: sign in with <span className="kbd">admin</span> / <span className="kbd">admin123</span>. You will then choose your own password.</p>
        </form>
      </div>
    </div>
  );
}
