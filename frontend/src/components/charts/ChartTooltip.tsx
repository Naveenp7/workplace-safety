export function ChartTooltip({ active, payload, label, unit = '' }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-white/10 bg-ink-800/95 px-3 py-2 text-xs shadow-xl backdrop-blur">
      {label !== undefined && <div className="mb-1 font-medium text-slate-300">{payload[0]?.payload?.label ?? label}</div>}
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2 text-slate-200">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color || p.payload?.fill }} />
          <span className="text-slate-400">{p.name}</span>
          <span className="num ml-auto font-semibold">{p.value ?? '—'}{p.value != null ? unit : ''}</span>
        </div>
      ))}
    </div>
  );
}
