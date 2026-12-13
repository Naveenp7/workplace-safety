import { useEffect, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertTriangle, ArrowRight, Camera, CheckCircle2, HardHat, MonitorPlay, ShieldAlert, Users } from 'lucide-react';
import { api } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useLiveMeta } from '../hooks/useLive';
import { useAlerts } from '../lib/alerts';
import { useAuth } from '../lib/auth';
import { Button, Card, CardHeader, Empty, LiveDot, PageHeader, Skeleton, Stat } from '../components/ui';
import { EventRow } from '../components/EventRow';
import { LiveView } from '../components/live/LiveView';
import { EVENT_COLOR, eventLabel, fmtTime } from '../lib/format';
import { ChartTooltip } from '../components/charts/ChartTooltip';
import { useChartColors } from '../lib/theme';

export default function Dashboard() {
  const cc = useChartColors();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { eventsVersion } = useAlerts();
  const events = useQuery(() => api.events({ limit: 8 }), []);
  const summary = useQuery(() => api.eventSummary(), []);
  const overview = useQuery(() => api.overview(7), [], { interval: 60000 });
  const compliance = useQuery(() => api.compliance(24), [], { interval: 60000 });
  const cameras = useQuery(() => api.cameras(), [], { interval: 10000 });

  useEffect(() => {
    if (eventsVersion) {
      events.refetch(true);
      summary.refetch(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventsVersion]);

  const liveCams = (cameras.data ?? []).filter((c) => c.live.running);
  const metas = useLiveMeta(liveCams.map((c) => c.id), 700);
  const now = useMemo(() => {
    let workers = 0, compliant = 0, violations = 0;
    Object.values(metas).forEach((m) => {
      workers += m.counts.workers ?? 0;
      compliant += m.counts.compliant ?? 0;
      violations += m.counts.violations ?? 0;
    });
    return { workers, compliant, violations };
  }, [metas]);

  const s = summary.data;
  const ov = overview.data;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const typeData = Object.entries(s?.today_by_type ?? {}).map(([k, v]) => ({ name: eventLabel(k), key: k, value: v }));

  return (
    <>
      <PageHeader
        title={`${greeting}, ${user?.full_name?.split(' ')[0] || user?.username}`}
        subtitle={<>Site overview · {fmtTime(new Date().toISOString(), 'EEEE, dd MMMM yyyy')}</>}
        actions={<Button variant="primary" icon={<MonitorPlay className="h-4 w-4" />} onClick={() => navigate('/live')}>Open live view</Button>}
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="Workers on camera" value={now.workers} icon={<Users className="h-4 w-4" />} tone="info"
          sub={liveCams.length ? `${liveCams.length} of ${cameras.data?.length ?? 0} cameras live` : 'No camera running'} />
        <Stat label="In full PPE now" value={now.workers ? `${Math.round((now.compliant / now.workers) * 100)}%` : '—'}
          icon={<HardHat className="h-4 w-4" />} tone={now.violations ? 'warn' : 'ok'}
          sub={now.workers ? `${now.compliant} compliant · ${now.violations} not` : 'Waiting for workers'} />
        <Stat label="Open events" value={s?.open ?? '—'} icon={<AlertTriangle className="h-4 w-4" />} tone={s?.critical_open ? 'bad' : 'brand'}
          sub={s ? `${s.critical_open} high / critical · ${s.today} today` : ' '} />
        <Stat label="7-day PPE compliance" value={ov?.compliance_rate != null ? `${ov.compliance_rate}%` : '—'}
          icon={<CheckCircle2 className="h-4 w-4" />} tone={ov?.compliance_rate == null ? 'default' : ov.compliance_rate >= 90 ? 'ok' : 'warn'}
          sub={ov ? `${ov.total_events} events this week${ov.change_pct != null ? ` (${ov.change_pct > 0 ? '+' : ''}${ov.change_pct}%)` : ''}` : ' '} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Live cameras" subtitle="Annotated in real time" icon={<Camera className="h-4 w-4" />}
            action={<Link to="/live" className="flex items-center gap-1 text-xs font-medium text-brand-fg hover:underline">Full screen <ArrowRight className="h-3 w-3" /></Link>} />
          <div className="p-4">
            {cameras.loading && !cameras.data ? <Skeleton className="aspect-video w-full" /> : liveCams.length === 0 ? (
              <Empty icon={<Camera className="h-5 w-5" />} title="No camera is running"
                text="Add a laptop webcam, a phone (IP Webcam / DroidCam or the phone browser) or a CCTV RTSP stream."
                action={<Button variant="primary" onClick={() => navigate('/cameras')}>Set up cameras</Button>} />
            ) : (
              <div className={liveCams.length === 1 ? '' : 'grid gap-3 sm:grid-cols-2'}>
                {liveCams.slice(0, 4).map((c) => (
                  <div key={c.id} className="group relative overflow-hidden rounded-xl ring-1 ring-white/10">
                    <LiveView cameraId={c.id} className="aspect-video" />
                    <div className="dark pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/70 to-transparent px-3 py-2">
                      <span className="flex items-center gap-2 text-xs font-semibold text-white"><LiveDot color="#f87171" />{c.name}</span>
                      {metas[c.id] && (
                        <span className="text-[11px] text-slate-200">
                          {metas[c.id].counts.workers ?? 0} workers · <span className={metas[c.id].counts.violations ? 'text-orange-300' : 'text-emerald-300'}>{metas[c.id].counts.violations ?? 0} without PPE</span>
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card className="flex flex-col">
          <CardHeader title="Recent safety events" subtitle="Newest first, updates live" icon={<ShieldAlert className="h-4 w-4" />}
            action={<Link to="/events" className="flex items-center gap-1 text-xs font-medium text-brand-fg hover:underline">All <ArrowRight className="h-3 w-3" /></Link>} />
          <div className="flex-1 divide-y divide-white/[0.04]">
            {events.loading && !events.data && Array.from({ length: 5 }).map((_, i) => <div key={i} className="p-4"><Skeleton className="h-10" /></div>)}
            {events.data?.items.length === 0 && (
              <Empty icon={<CheckCircle2 className="h-5 w-5" />} title="No events yet" text="Violations, falls and zone breaches will appear here the moment they happen." />
            )}
            {events.data?.items.map((ev) => <EventRow key={ev.id} ev={ev} compact onClick={() => navigate(`/events?id=${ev.id}`)} />)}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="PPE compliance - last 24 hours" subtitle="Share of worker time on camera with all required PPE" />
          <div className="h-64 px-2 pb-3 pt-4">
            {compliance.data && compliance.data.length > 0 ? (
              <ResponsiveContainer>
                <AreaChart data={compliance.data.map((d: any) => ({ ...d, label: fmtTime(d.t, 'HH:mm') }))}>
                  <defs>
                    <linearGradient id="gc" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#34d399" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#34d399" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke={cc.grid} vertical={false} />
                  <XAxis dataKey="label" stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} minTickGap={24} />
                  <YAxis domain={[0, 100]} stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} unit="%" width={44} />
                  <Tooltip content={<ChartTooltip unit="%" />} />
                  <Area type="monotone" dataKey="compliance" name="Compliance" stroke="#34d399" strokeWidth={2} fill="url(#gc)" connectNulls />
                </AreaChart>
              </ResponsiveContainer>
            ) : <Empty icon={<HardHat className="h-5 w-5" />} title="No compliance data yet" text="It builds up minute by minute while cameras watch workers." />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Today by type" subtitle={`${s?.today ?? 0} events today`} />
          <div className="h-64 px-2 pb-3 pt-4">
            {typeData.length ? (
              <ResponsiveContainer>
                <BarChart data={typeData} layout="vertical" margin={{ left: 10, right: 16 }}>
                  <XAxis type="number" hide allowDecimals={false} />
                  <YAxis type="category" dataKey="name" width={120} stroke={cc.label} fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: cc.cursor }} />
                  <Bar dataKey="value" name="Events" radius={[0, 6, 6, 0]} barSize={18}
                    shape={(p: any) => <rect x={p.x} y={p.y} width={p.width} height={p.height} rx={5} fill={EVENT_COLOR[p.payload.key] ?? '#94a3b8'} />} />
                </BarChart>
              </ResponsiveContainer>
            ) : <Empty icon={<CheckCircle2 className="h-5 w-5" />} title="Clean day so far" />}
          </div>
        </Card>
      </div>
    </>
  );
}
