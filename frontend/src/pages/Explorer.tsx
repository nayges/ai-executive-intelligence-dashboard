import { useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { ALL, dimLabel, fmt, fmtAxis } from '../format'
import { useLoad } from '../state'
import type { SeriesPoint } from '../types'

function periodEnd(start: string, grain: string): string {
  const d = new Date(`${start}T00:00:00Z`)
  if (grain === 'week') d.setUTCDate(d.getUTCDate() + 6)
  if (grain === 'month') { d.setUTCMonth(d.getUTCMonth() + 1); d.setUTCDate(0) }
  return d.toISOString().slice(0, 10)
}

export default function Explorer({ source }: { source: 'sales' | 'operations' }) {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const kpis = useLoad(() => api.kpis(), [])
  const defs = useMemo(() => (kpis.data?.kpis ?? []).filter((k) => k.definition.source === source).map((k) => k.definition), [kpis.data, source])
  const metric = params.get('metric') && defs.some((d) => d.key === params.get('metric')) ? params.get('metric')! : defs[0]?.key
  const [grain, setGrain] = useState('day')
  const [dimension, setDimension] = useState(ALL)
  const series = useLoad(() => (metric ? api.series(metric, grain, dimension) : Promise.resolve(null)), [metric, grain, dimension])
  const start = kpis.data?.period_start ?? ''
  const end = kpis.data?.period_end ?? ''
  const bd = useLoad(() => (metric && start ? api.breakdown(metric, start, end) : Promise.resolve(null)), [metric, start, end])

  if (kpis.loading) return <Loading />
  if (kpis.error) return <ErrorBox message={kpis.error} />
  if (!defs.length || !metric) return <EmptyState title="No KPI definitions" />
  const def = defs.find((d) => d.key === metric)!
  const alertDates = new Map([...(series.data?.alerts ?? [])].sort((a, b) => (a.kind === 'anomaly' ? 1 : 0) - (b.kind === 'anomaly' ? 1 : 0)).map((a) => [a.date, a]))
  const data = (series.data?.points ?? []).map((p) => ({ ...p, alert: alertDates.get(p.period) }))
  const drill = (p: SeriesPoint, dim = dimension) =>
    navigate(`/drilldown?metric=${metric}&start=${p.period}&end=${periodEnd(p.period, grain)}&dimension=${encodeURIComponent(dim)}`)
  const title = source === 'sales' ? 'Sales dashboard' : 'Operations dashboard'

  return (
    <div className="space-y-6">
      <PageHeader title={title} subtitle={`Click any point or bar to see the exact source rows behind it. Business dates use ${'America/Toronto'}.`} />
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="KPI">
        {defs.map((d) => (
          <button key={d.key} role="tab" aria-selected={d.key === metric} data-testid={`metric-${d.key}`}
            className={`rounded-full border px-3 py-1.5 text-sm ${d.key === metric ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'}`}
            onClick={() => setParams({ metric: d.key })}>{d.name}</button>
        ))}
      </div>
      <Section title={`${def.name} — ${dimLabel(dimension)}`} subtitle={def.formula}
        actions={
          <div className="flex flex-wrap gap-2">
            <label className="sr-only" htmlFor="grain">Grain</label>
            <select id="grain" className="input w-auto" value={grain} onChange={(e) => setGrain(e.target.value)} data-testid="grain">
              <option value="day">Daily</option><option value="week">Weekly</option><option value="month">Monthly</option>
            </select>
            <label className="sr-only" htmlFor="dimension">{def.dimension}</label>
            <select id="dimension" className="input w-auto" value={dimension} onChange={(e) => setDimension(e.target.value)} data-testid="dimension">
              <option value={ALL}>Company total</option>
              {(series.data?.dimension_values ?? []).map((v) => <option key={v} value={v}>{def.dimension}: {v}</option>)}
            </select>
          </div>}>
        {series.loading ? <Loading /> : series.error ? <ErrorBox message={series.error} /> : data.length === 0 ? <EmptyState title="No observations" /> : (
          <>
            <div className="h-80" data-testid="trend-chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data} margin={{ left: 8, right: 16, top: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="period" tick={{ fontSize: 11 }} minTickGap={24} />
                  <YAxis tickFormatter={(v) => fmtAxis(v, def.unit)} tick={{ fontSize: 11 }} width={56} domain={['auto', 'auto']} />
                  <Tooltip formatter={(v: number) => fmt(v, def.unit)} labelFormatter={(l, pl) => {
                    const a = pl?.[0]?.payload?.alert
                    return `${l}${a ? ` — ${a.kind} (${a.severity})` : ''}`
                  }} />
                  <Line dataKey="value" stroke="#4f46e5" strokeWidth={1.5} isAnimationActive={false}
                    dot={(props: { cx?: number; cy?: number; payload?: (typeof data)[number]; index?: number }) => {
                      const a = props.payload?.alert
                      if (!a || props.cx === undefined || props.cy === undefined) return <g key={props.index} />
                      return <circle key={props.index} cx={props.cx} cy={props.cy} r={6} fill={a.kind === 'anomaly' ? '#e11d48' : '#f59e0b'} stroke="#fff" strokeWidth={1.5} data-testid="anomaly-dot" />
                    }}
                    activeDot={{ r: 6, cursor: 'pointer', onClick: (_e: unknown, payload: unknown) => drill((payload as { payload: SeriesPoint }).payload) }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-500">
              <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-rose-600" />anomaly (robust z-score)</span>
              <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded-full bg-amber-500" />threshold breach</span>
              <span>{data.length} {grain === 'day' ? 'days' : grain === 'week' ? 'weeks' : 'months'} · {data.reduce((a, p) => a + p.source_row_count, 0).toLocaleString()} source rows</span>
            </div>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm" data-testid="series-table">
                <caption className="sr-only">Latest values</caption>
                <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1">Period</th><th>Value</th><th>Rows</th><th /></tr></thead>
                <tbody>
                  {data.slice(-6).reverse().map((p) => (
                    <tr key={p.period} className="border-t border-slate-100">
                      <td className="py-1.5">{p.period}{p.alert && <span className="badge ml-2 bg-rose-100 text-rose-800">{p.alert.kind}</span>}</td>
                      <td>{fmt(p.value, def.unit)}</td><td>{p.source_row_count.toLocaleString()}</td>
                      <td className="text-right"><button className="text-indigo-700 underline" onClick={() => drill(p)}>Source rows</button></td>
                    </tr>))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Section>
      <Section title={`${def.name} by ${def.dimension}`} subtitle={start ? `${start} → ${end} (last complete month)` : ''}>
        {bd.loading ? <Loading /> : bd.error ? <ErrorBox message={bd.error} /> : !bd.data?.items.length ? <EmptyState title="No breakdown" /> : (
          <div className="h-64" data-testid="breakdown-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bd.data.items} margin={{ left: 8, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="dimension_value" tick={{ fontSize: 12 }} />
                <YAxis tickFormatter={(v) => fmtAxis(v, def.unit)} tick={{ fontSize: 11 }} width={56} />
                <Tooltip formatter={(v: number) => fmt(v, def.unit)} />
                <Bar dataKey="value" fill="#6366f1" isAnimationActive={false} cursor="pointer"
                  onClick={(d: { dimension_value?: string; payload?: { dimension_value: string } }) => navigate(`/drilldown?metric=${metric}&start=${start}&end=${end}&dimension=${encodeURIComponent(d.dimension_value ?? d.payload?.dimension_value ?? ALL)}`)} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Section>
      <Section title="Definition (semantic layer)">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs uppercase text-slate-500">Description</dt><dd>{def.description}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Owner</dt><dd>{def.owner}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Roll-up</dt><dd>{def.rollup === 'daily_average' ? 'average of daily values (stock)' : 'ratio of sums (flow)'}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Thresholds</dt><dd>{[['warn ≥', def.warn_high], ['critical ≥', def.crit_high], ['warn ≤', def.warn_low], ['critical ≤', def.crit_low]].filter(([, v]) => v !== null).map(([l, v]) => `${l} ${fmt(v as number, def.unit)}`).join(' · ') || 'none'} · anomaly |z| ≥ {def.anomaly_z}</dd></div>
        </dl>
      </Section>
    </div>
  )
}
