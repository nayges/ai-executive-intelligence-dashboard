import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Line, LineChart, ResponsiveContainer, Tooltip } from 'recharts'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { changeTone, fmt, fmtDateTime, pct, sevClass } from '../format'
import { useApp, useLoad } from '../state'
import type { KpiCard } from '../types'

function Card({ k }: { k: KpiCard }) {
  const d = k.definition
  const page = d.source === 'sales' ? '/sales' : '/operations'
  return (
    <Link to={`${page}?metric=${d.key}`} className="card block min-w-0 p-4 hover:ring-2 hover:ring-indigo-300" data-testid={`kpi-${d.key}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{d.name}</div>
        {k.status !== 'ok' && <span className={`badge ${sevClass[k.status] ?? ''}`}>{k.status === 'no_data' ? 'no data' : k.status}</span>}
      </div>
      <div className="mt-1 text-2xl font-semibold text-slate-900" data-testid={`kpi-value-${d.key}`}>{k.value_text ?? 'n/a'}</div>
      <div className={`text-xs ${changeTone(k.change, d.direction)}`}>
        {k.change_text ? `${k.change_text} vs previous month (${k.previous_text})` : 'no comparison period'}
      </div>
      <div className="mt-2 h-10">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={k.sparkline}>
            <Tooltip formatter={(v: number) => fmt(v, d.unit)} labelFormatter={(l) => String(l).slice(0, 7)} />
            <Line dataKey="value" stroke="#4f46e5" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Link>
  )
}

export default function Overview() {
  const { meta } = useApp()
  const ov = useLoad(() => api.overview(), [])
  const kpis = useLoad(() => api.kpis(), [])
  const [seeding, setSeeding] = useState(false)
  const [seedError, setSeedError] = useState('')
  if (ov.loading || kpis.loading) return <Loading />
  if (ov.error || kpis.error) return <ErrorBox message={ov.error || kpis.error} />
  const o = ov.data!
  const k = kpis.data!
  const seed = async () => {
    setSeeding(true); setSeedError('')
    try { await api.seed(); ov.reload(); kpis.reload() } catch (e) { setSeedError((e as Error).message) } finally { setSeeding(false) }
  }
  if (o.datasets === 0) {
    return (
      <EmptyState title="No data imported yet" action={meta?.mode === 'demo' && (
        <div className="space-y-2">
          <button className="btn-primary" onClick={seed} disabled={seeding} data-testid="seed-button">{seeding ? <><Spinner /> Importing 51k synthetic rows…</> : 'Load synthetic demo data'}</button>
          <ErrorBox message={seedError} />
        </div>)}>
        Upload a sales or operations CSV on the <Link className="text-indigo-700 underline" to="/data">Data &amp; quality</Link> page,
        or load the 12-month synthetic demo data set (imported through the same validation pipeline).
      </EmptyState>
    )
  }
  const openAlerts = Object.values(o.open_alerts).reduce((a, b) => a + b, 0)
  return (
    <div className="space-y-6">
      <PageHeader title="Executive overview"
        subtitle={k.period_start ? <>Last complete month <strong>{k.period_start} → {k.period_end}</strong> vs the previous month · Harbor &amp; Pine Outfitters (fictional, synthetic data)</> : 'No complete month yet'} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {k.kpis.map((c) => <Card key={c.definition.key} k={c} />)}
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Section title="Latest executive summary" subtitle="Grounded: every number cites a computed fact">
          {o.latest_report ? (
            <div className="space-y-3" data-testid="latest-report">
              <p className="text-sm text-slate-800">{o.latest_report.headline}</p>
              <div className="flex flex-wrap gap-2 text-xs">
                <span className={`badge ${o.latest_report.grounded ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{o.latest_report.grounded ? 'grounding check passed' : 'grounding failed'}</span>
                <span className="badge bg-slate-100 text-slate-700">{o.latest_report.status}</span>
              </div>
              <Link className="text-sm font-medium text-indigo-700 underline" to={`/reports/${o.latest_report.id}`}>Open report with citations →</Link>
            </div>
          ) : <p className="text-sm text-slate-500">No report generated yet. <Link className="text-indigo-700 underline" to="/reports">Generate one</Link>.</p>}
        </Section>
        <Section title="Alerts" subtitle="Open anomaly, threshold and data-gap alerts">
          <div className="flex flex-wrap gap-2" data-testid="open-alerts">
            <span className="text-3xl font-semibold text-slate-900">{openAlerts}</span>
            {Object.entries(o.open_alerts).map(([sev, n]) => <span key={sev} className={`badge self-center ${sevClass[sev]}`}>{n} {sev}</span>)}
          </div>
          <Link className="mt-3 inline-block text-sm font-medium text-indigo-700 underline" to="/alerts">Review alerts →</Link>
        </Section>
        <Section title="Data trust" subtitle="Freshness vs SLA, validation and reconciliation">
          <ul className="space-y-2 text-sm" data-testid="freshness">
            {o.freshness.map((f) => (
              <li key={f.source} className="flex flex-wrap items-center justify-between gap-2">
                <span className="capitalize">{f.source}</span>
                <span className={`badge ${f.status === 'fresh' ? 'bg-emerald-100 text-emerald-800' : f.status === 'stale' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-600'}`}>
                  {f.status === 'no_data' ? 'no data' : `${f.status}: newest record ${f.lag_hours !== null ? Math.round(f.lag_hours / 24) : '?'} days old (SLA ${f.sla_hours} h)`}
                </span>
              </li>
            ))}
            <li className="flex justify-between"><span>Rows rejected at import</span><span>{o.rows_rejected.toLocaleString()} of {o.rows_total.toLocaleString()}</span></li>
            <li className="flex justify-between"><span>KPI reconciliation</span>
              <span data-testid="recon-accuracy">{o.reconciliation.available ? `${o.reconciliation.matched}/${o.reconciliation.cells} cells (${pct(o.reconciliation.accuracy)})` : 'no control totals'}</span></li>
          </ul>
          <p className="mt-3 text-xs text-slate-500">The synthetic data ends on 2026-10-31, so freshness is honestly reported as stale. Last import: {fmtDateTime(o.freshness[0]?.last_import ?? null)}.</p>
        </Section>
      </div>
    </div>
  )
}
