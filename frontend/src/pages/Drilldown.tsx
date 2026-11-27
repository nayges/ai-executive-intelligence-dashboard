import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { ALL, dimLabel, fmt } from '../format'
import { useLoad } from '../state'

const SALES = ['order_id', 'order_ts_utc', 'business_date', 'region', 'channel', 'category', 'units', 'unit_price', 'discount_pct', 'net_amount', 'returned']
const OPS = ['business_date', 'warehouse', 'shipments', 'on_time_shipments', 'backlog_orders', 'support_tickets', 'tickets_resolved', 'avg_resolution_hours']

export default function Drilldown() {
  const [params, setParams] = useSearchParams()
  const metric = params.get('metric') ?? ''
  const start = params.get('start') ?? ''
  const end = params.get('end') ?? ''
  const dimension = params.get('dimension') ?? ALL
  const page = Number(params.get('page') ?? '1')
  const d = useLoad(() => (metric && start && end ? api.drilldown({ metric, start, end, dimension, page }) : Promise.reject(new Error('Missing metric/start/end in the link'))), [metric, start, end, dimension, page])
  if (d.loading) return <Loading />
  if (d.error) return <ErrorBox message={d.error} />
  const x = d.data!
  const cols = x.metric.source === 'sales' ? SALES : OPS
  const pages = Math.max(1, Math.ceil(x.source_row_total / x.page_size))
  const go = (p: number) => { const n = new URLSearchParams(params); n.set('page', String(p)); setParams(n) }
  return (
    <div className="space-y-6">
      <PageHeader title={`Drill-down: ${x.metric.name}`}
        subtitle={<>{x.start === x.end ? x.start : `${x.start} → ${x.end}`} · {dimLabel(x.dimension)} · value <strong data-testid="drill-value">{x.value_text}</strong> computed from <strong>{x.source_row_total.toLocaleString()}</strong> source rows</>}
        actions={<Link to={x.metric.source === 'sales' ? `/sales?metric=${x.metric.key}` : `/operations?metric=${x.metric.key}`} className="btn-secondary">Back to chart</Link>} />
      <Section title="Formula" subtitle={x.metric.formula}>
        <p className="text-sm text-slate-600">{x.note}</p>
        {x.observations.length > 1 && <p className="mt-2 text-xs text-slate-500">{x.observations.length} daily observations in range; {x.metric.rollup === 'daily_average' ? 'value is their average' : 'value is the ratio of summed numerators and denominators'}.</p>}
      </Section>
      <Section title="Source rows" subtitle="Validated rows as stored at import (CSV row number and dataset shown for audit)">
        {x.rows.length === 0 ? <EmptyState title="No source rows in this range" /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-xs" data-testid="drill-rows">
              <thead className="uppercase text-slate-500"><tr><th className="py-1">Dataset / row</th>{cols.map((c) => <th key={c}>{c}</th>)}<th>Status</th></tr></thead>
              <tbody>
                {x.rows.map((r, i) => (
                  <tr key={i} className="border-t border-slate-100">
                    <td className="py-1.5"><Link className="text-indigo-700 underline" to={`/data/${r.dataset_id}`}>{String(r.dataset_name).slice(0, 22)}</Link> #{String(r.row_number)}</td>
                    {cols.map((c) => <td key={c}>{c === 'net_amount' || c === 'unit_price' ? fmt(r[c] as number, 'currency') : String(r[c] ?? '—')}</td>)}
                    <td><span className={`badge ${r.status === 'warning' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{String(r.status)}</span>
                      {(r.issues as { code: string }[]).map((iss) => <span key={iss.code} className="ml-1 text-amber-700">{iss.code}</span>)}</td>
                  </tr>))}
              </tbody>
            </table>
          </div>
        )}
        <div className="mt-3 flex items-center gap-3 text-sm">
          <button className="btn-secondary" disabled={page <= 1} onClick={() => go(page - 1)}>Previous</button>
          <span>Page {page} of {pages}</span>
          <button className="btn-secondary" disabled={page >= pages} onClick={() => go(page + 1)}>Next</button>
        </div>
      </Section>
    </div>
  )
}
