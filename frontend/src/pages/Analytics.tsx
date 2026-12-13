import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { AlertOctagon, BarChart3, Brain, CheckCircle2, Clock, Flame, Info, Lightbulb, Printer, TrendingDown, TrendingUp } from 'lucide-react';
import { api, getToken } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { Card, CardHeader, Empty, PageHeader, Segmented, Select, Skeleton, Stat, Button } from '../components/ui';
import { ChartTooltip } from '../components/charts/ChartTooltip';
import { EVENT_COLOR, EVENT_LABEL, cn, fmtTime } from '../lib/format';
import { useChartColors } from '../lib/theme';

const DAYS = [
  { value: 1, label: '24 h' },
  { value: 7, label: '7 days' },
  { value: 30, label: '30 days' },
  { value: 90, label: '90 days' },
];
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function Heatmap({ cameraId, days }: { cameraId: number; days: number }) {
  const [kind, setKind] = useState<'presence' | 'violation'>('presence');
  const { data, loading } = useQuery(() => api.heatmap(cameraId, Math.max(1, days), kind), [cameraId, days, kind]);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [bg, setBg] = useState<string | null>(null);

  useEffect(() => {
    let url: string | null = null;
    fetch(`/api/cameras/${cameraId}/snapshot`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b) { url = URL.createObjectURL(b); setBg(url); } else setBg(null); })
      .catch(() => setBg(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [cameraId]);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !data) return;
    c.width = data.width;
    c.height = data.height;
    const ctx = c.getContext('2d')!;
    const img = ctx.createImageData(data.width, data.height);
    data.grid.forEach((row, y) => row.forEach((v, x) => {
      const i = (y * data.width + x) * 4;
      // turbo-like ramp: transparent -> blue -> yellow -> red
      const t = Math.min(1, v);
      const r = t < 0.5 ? t * 2 * 255 : 255;
      const g = t < 0.5 ? t * 2 * 200 : (1 - (t - 0.5) * 2) * 200 + 30;
      const b = t < 0.5 ? (1 - t * 2) * 255 : 0;
      img.data[i] = r; img.data[i + 1] = g; img.data[i + 2] = b;
      img.data[i + 3] = t < 0.04 ? 0 : 70 + t * 150;
    }));
    ctx.putImageData(img, 0, 0);
  }, [data]);

  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-2">
        <Segmented value={kind} onChange={setKind} options={[{ value: 'presence', label: 'Where people work' }, { value: 'violation', label: 'Where PPE is missing' }]} />
        <span className="text-xs text-slate-500">{data ? `${data.samples.toLocaleString()} samples` : ''}</span>
      </div>
      <div className="dark relative aspect-video overflow-hidden rounded-xl bg-ink-950 ring-1 ring-white/10">
        {bg && <img src={bg} className="absolute inset-0 h-full w-full object-cover opacity-60 grayscale" alt="" />}
        <canvas ref={canvas} className="absolute inset-0 h-full w-full" style={{ imageRendering: 'auto', filter: 'blur(6px)' }} />
        {(loading || !data?.samples) && (
          <div className="absolute inset-0 grid place-items-center text-sm text-slate-400">
            {loading ? 'Loading…' : 'No movement recorded yet for this camera'}
          </div>
        )}
      </div>
    </div>
  );
}

function RiskMatrix({ matrix }: { matrix: number[][] }) {
  const cc = useChartColors();
  const max = Math.max(1, ...matrix.flat());
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[640px]">
        <div className="ml-10 grid grid-cols-24 gap-[3px] text-[9px] text-slate-500" style={{ gridTemplateColumns: 'repeat(24, minmax(0, 1fr))' }}>
          {Array.from({ length: 24 }).map((_, h) => <div key={h} className="text-center">{h % 3 === 0 ? `${h}` : ''}</div>)}
        </div>
        {matrix.map((row, d) => (
          <div key={d} className="mt-[3px] flex items-center gap-2">
            <div className="w-8 text-right text-[11px] text-slate-500">{WEEKDAYS[d]}</div>
            <div className="grid flex-1 gap-[3px]" style={{ gridTemplateColumns: 'repeat(24, minmax(0, 1fr))' }}>
              {row.map((v, h) => (
                <div key={h} title={`${WEEKDAYS[d]} ${h}:00 - risk ${v}`} className="aspect-square rounded-[3px]"
                  style={{ background: v ? `rgba(248,113,113,${0.15 + (v / max) * 0.85})` : cc.empty }} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const INSIGHT_STYLE: Record<string, { icon: JSX.Element; cls: string }> = {
  good: { icon: <CheckCircle2 className="h-4 w-4" />, cls: 'text-emerald-300 bg-emerald-500/10' },
  info: { icon: <Info className="h-4 w-4" />, cls: 'text-sky-300 bg-sky-500/10' },
  warning: { icon: <Lightbulb className="h-4 w-4" />, cls: 'text-amber-300 bg-amber-500/10' },
  critical: { icon: <AlertOctagon className="h-4 w-4" />, cls: 'text-red-300 bg-red-500/10' },
};

export default function Analytics() {
  const cc = useChartColors();
  const [days, setDays] = useState(7);
  const report = useQuery(() => api.report(days), [days], { interval: 120000 });
  const compliance = useQuery(() => api.compliance(days * 24), [days]);
  const risk = useQuery(() => api.risk(Math.max(28, days)), [days]);
  const cams = useQuery(() => api.cameras(), []);
  const [heatCam, setHeatCam] = useState<number | null>(null);
  useEffect(() => {
    if (!heatCam && cams.data?.length) setHeatCam(cams.data[0].id);
  }, [cams.data, heatCam]);

  const ov = report.data?.overview;
  const rk = risk.data;
  const forecastData = useMemo(() => {
    if (!rk) return [];
    const hist = rk.history.slice(-14).map((h: any) => ({ label: fmtTime(h.date, 'dd MMM'), actual: h.count }));
    const fc = rk.forecast.map((f: any) => ({ label: fmtTime(f.date, 'dd MMM'), expected: f.expected, range: [f.low, f.high] }));
    return [...hist, ...fc];
  }, [rk]);

  const typeKeys = Object.keys(EVENT_LABEL).filter((k) => k !== 'test');

  return (
    <>
      <PageHeader
        title="Analytics & insights"
        subtitle={report.data ? `Report generated ${fmtTime(report.data.generated_at ?? new Date().toISOString())}` : 'Trends, hotspots and predictions'}
        actions={<>
          <Segmented value={days} onChange={setDays} options={DAYS} />
          <Button className="no-print" icon={<Printer className="h-4 w-4" />} onClick={() => window.print()}>Print report</Button>
        </>}
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="Safety events" value={ov?.total_events ?? '—'} icon={<BarChart3 className="h-4 w-4" />} tone="brand"
          sub={ov?.change_pct != null ? <span className={cn('inline-flex items-center gap-1', ov.change_pct > 0 ? 'text-red-300' : 'text-emerald-300')}>
            {ov.change_pct > 0 ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}{Math.abs(ov.change_pct)}% vs previous period</span> : 'No previous period to compare'} />
        <Stat label="PPE compliance" value={ov?.compliance_rate != null ? `${ov.compliance_rate}%` : '—'} icon={<CheckCircle2 className="h-4 w-4" />}
          tone={ov?.compliance_rate == null ? 'default' : ov.compliance_rate >= 90 ? 'ok' : 'warn'} sub="Of worker time on camera" />
        <Stat label="Avg. time to acknowledge" value={ov?.avg_ack_minutes != null ? `${ov.avg_ack_minutes} min` : '—'} icon={<Clock className="h-4 w-4" />} tone="info"
          sub={ov?.avg_resolve_minutes != null ? `${ov.avg_resolve_minutes} min to resolve` : 'Acknowledge events to measure'} />
        <Stat label="Next 7 days (forecast)" value={rk ? Math.round(rk.forecast.reduce((a: number, f: any) => a + f.expected, 0)) : '—'}
          icon={<Brain className="h-4 w-4" />} tone="bad" sub="Expected incidents if nothing changes" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Events per day" subtitle="Stacked by type" />
          <div className="h-72 px-2 pb-3 pt-4">
            {ov?.daily?.some((d: any) => d.total) ? (
              <ResponsiveContainer>
                <BarChart data={ov.daily.map((d: any) => ({ ...d, label: fmtTime(d.date, 'dd MMM') }))}>
                  <CartesianGrid stroke={cc.grid} vertical={false} />
                  <XAxis dataKey="label" stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} minTickGap={16} />
                  <YAxis stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} width={32} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: cc.cursor }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {typeKeys.map((k, i) => (
                    <Bar key={k} dataKey={k} stackId="a" name={EVENT_LABEL[k]} fill={EVENT_COLOR[k]} radius={i === typeKeys.length - 1 ? [4, 4, 0, 0] : 0} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            ) : <Empty icon={<BarChart3 className="h-5 w-5" />} title="No events in this period" />}
          </div>
        </Card>
        <Card>
          <CardHeader title="AI insights" subtitle="What the data says and what to do" icon={<Lightbulb className="h-4 w-4" />} />
          <div className="space-y-2 p-4">
            {report.loading && !report.data && <Skeleton className="h-40" />}
            {report.data?.insights.map((ins: any, i: number) => {
              const st = INSIGHT_STYLE[ins.level] ?? INSIGHT_STYLE.info;
              return (
                <div key={i} className="flex gap-3 rounded-lg border border-white/[0.05] bg-white/[0.02] p-3">
                  <span className={cn('grid h-7 w-7 shrink-0 place-items-center rounded-md', st.cls)}>{st.icon}</span>
                  <p className="text-sm leading-relaxed text-slate-300">{ins.text}</p>
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="PPE compliance trend" subtitle="Helmet and vest gaps over time" />
          <div className="h-72 px-2 pb-3 pt-4">
            {compliance.data?.length ? (
              <ResponsiveContainer>
                <AreaChart data={compliance.data.map((d: any) => ({ ...d, label: fmtTime(d.t, days <= 1 ? 'HH:mm' : 'dd MMM HH:mm') }))}>
                  <defs>
                    <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#34d399" stopOpacity={0.3} /><stop offset="100%" stopColor="#34d399" stopOpacity={0} /></linearGradient>
                  </defs>
                  <CartesianGrid stroke={cc.grid} vertical={false} />
                  <XAxis dataKey="label" stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} minTickGap={30} />
                  <YAxis domain={[0, 100]} unit="%" stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} width={44} />
                  <Tooltip content={<ChartTooltip unit="%" />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area dataKey="compliance" name="Full PPE" stroke="#34d399" fill="url(#g1)" strokeWidth={2} connectNulls />
                  <Area dataKey="helmet_missing_pct" name="No helmet" stroke="#fb923c" fill="transparent" strokeWidth={1.5} connectNulls />
                  <Area dataKey="vest_missing_pct" name="No vest" stroke="#f87171" fill="transparent" strokeWidth={1.5} connectNulls />
                </AreaChart>
              </ResponsiveContainer>
            ) : <Empty icon={<CheckCircle2 className="h-5 w-5" />} title="No compliance data yet" />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Incident forecast" subtitle="Last 14 days and the next 7 (with expected range)" icon={<Brain className="h-4 w-4" />} />
          <div className="h-72 px-2 pb-3 pt-4">
            {forecastData.length ? (
              <ResponsiveContainer>
                <ComposedChart data={forecastData}>
                  <CartesianGrid stroke={cc.grid} vertical={false} />
                  <XAxis dataKey="label" stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} minTickGap={16} />
                  <YAxis stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} width={32} />
                  <Tooltip content={<ChartTooltip />} />
                  <Area dataKey="range" name="Expected range" stroke="none" fill="#a78bfa" fillOpacity={0.15} />
                  <Bar dataKey="actual" name="Actual" fill="#38bdf8" radius={[4, 4, 0, 0]} barSize={14} />
                  <Line dataKey="expected" name="Forecast" stroke="#a78bfa" strokeWidth={2} strokeDasharray="5 4" dot={{ r: 3 }} />
                </ComposedChart>
              </ResponsiveContainer>
            ) : <Skeleton className="h-full" />}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader title="Movement & violation heatmap" subtitle="Where workers spend time and where PPE goes missing" icon={<Flame className="h-4 w-4" />}
            action={cams.data && cams.data.length > 1 ? (
              <Select className="w-44" value={heatCam ?? ''} onChange={(e) => setHeatCam(Number(e.target.value))}>
                {cams.data.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            ) : undefined} />
          <div className="p-4">{heatCam ? <Heatmap cameraId={heatCam} days={days} /> : <Empty icon={<Flame className="h-5 w-5" />} title="Add a camera first" />}</div>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader title="Risk by day & hour" subtitle={`Severity-weighted, last ${Math.max(28, days)} days`} />
          <div className="p-4">
            {rk ? <RiskMatrix matrix={rk.matrix} /> : <Skeleton className="h-48" />}
            {rk?.peak_hours?.length > 0 && (
              <p className="mt-3 text-xs text-slate-400">Peak hours: {rk.peak_hours.map((h: number) => `${String(h).padStart(2, '0')}:00`).join(', ')}</p>
            )}
          </div>
          <div className="grid grid-cols-2 gap-4 border-t border-white/[0.05] p-4">
            <RankList title="Riskiest zones" items={rk?.zone_risk ?? []} k="score" />
            <RankList title="Repeat offenders" items={ov?.top_workers ?? []} k="count" />
          </div>
        </Card>
      </div>
    </>
  );
}

function RankList({ title, items, k }: { title: string; items: { name: string; [key: string]: any }[]; k: string }) {
  const max = Math.max(1, ...items.map((i) => i[k]));
  return (
    <div>
      <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</h4>
      {items.length === 0 ? <p className="text-xs text-slate-500">No data</p> : (
        <div className="space-y-2">
          {items.slice(0, 5).map((i) => (
            <div key={i.name}>
              <div className="flex justify-between text-xs"><span className="truncate text-slate-300">{i.name}</span><span className="num text-slate-400">{i[k]}</span></div>
              <div className="mt-1 h-1 rounded-full bg-white/[0.05]"><div className="h-full rounded-full bg-gradient-to-r from-amber-400 to-red-400" style={{ width: `${(i[k] / max) * 100}%` }} /></div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
