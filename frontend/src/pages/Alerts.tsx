import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { fmt, pct, sevClass } from '../format'
import { useLoad } from '../state'
import type { Alert } from '../types'

function AlertRow({ a, onDone }: { a: Alert; onDone: () => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [who, setWho] = useState('')
  const ack = async (resolve: boolean) => {
    if (who.trim().length < 2) { setErr('Enter your name to acknowledge'); return }
    setBusy(true); setErr('')
    try { await api.acknowledge(a.id, who.trim(), resolve); onDone() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const drill = a.metric_key ? `/drilldown?metric=${a.metric_key}&start=${a.business_date}&end=${a.business_date}&dimension=${encodeURIComponent(a.dimension_value)}` : null
  return (
    <li className="border-t border-slate-100 py-3" data-testid="alert-row">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`badge ${sevClass[a.severity]}`}>{a.severity}</span>
        <span className="badge bg-slate-100 text-slate-700">{a.kind.replace('_', ' ')}</span>
        <span className="text-sm font-medium text-slate-900">{a.business_date}</span>
        <span className={`badge ${a.status === 'open' ? 'bg-indigo-100 text-indigo-800' : 'bg-slate-100 text-slate-600'}`}>{a.status}{a.acknowledged_by ? ` by ${a.acknowledged_by}` : ''}</span>
      </div>
      <p className="mt-1 text-sm text-slate-700">{a.message}</p>
      {a.kind === 'anomaly' && <p className="text-xs text-slate-500">value {fmt(a.value, a.unit)} · expected {fmt(a.expected, a.unit)} · z {a.z_score?.toFixed(1)}</p>}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {drill && <Link className="text-sm text-indigo-700 underline" to={drill}>Source rows</Link>}
        {a.status === 'open' && <>
          <label className="sr-only" htmlFor={`who-${a.id}`}>Your name</label>
          <input id={`who-${a.id}`} className="input w-40 py-1" placeholder="Your name" value={who} onChange={(e) => setWho(e.target.value)} />
          <button className="btn-secondary py-1" disabled={busy} onClick={() => ack(false)} data-testid="ack-button">Acknowledge</button>
          <button className="btn-secondary py-1" disabled={busy} onClick={() => ack(true)}>Resolve</button>
        </>}
        {err && <span role="alert" className="text-sm text-rose-700">{err}</span>}
      </div>
    </li>
  )
}

export default function Alerts() {
  const [kind, setKind] = useState('')
  const [status, setStatus] = useState('open')
  const list = useLoad(() => api.alerts({ kind, status, limit: '300' }), [kind, status])
  const ev = useLoad(() => api.evaluation(), [])
  return (
    <div className="space-y-6">
      <PageHeader title="Alerts & anomalies" subtitle="Robust z-score anomalies, static KPI thresholds and data-coverage gaps. Acknowledgements record who and when." />
      <Section title="Detection quality (synthetic ground truth)" subtitle={ev.data?.label}>
        {ev.loading ? <Loading /> : ev.error ? <ErrorBox message={ev.error} /> : ev.data && (
          <div className="grid gap-6 lg:grid-cols-2" data-testid="evaluation">
            <div className="space-y-2 text-sm">
              <div className="flex flex-wrap gap-6">
                <div><div className="text-xs uppercase text-slate-500">Precision</div><div className="text-2xl font-semibold" data-testid="precision">{pct(ev.data.precision)}</div></div>
                <div><div className="text-xs uppercase text-slate-500">Recall</div><div className="text-2xl font-semibold" data-testid="recall">{pct(ev.data.recall)}</div></div>
                <div><div className="text-xs uppercase text-slate-500">Detected / injected</div><div className="text-2xl font-semibold">{ev.data.detected_count} / {ev.data.ground_truth_count}</div></div>
              </div>
              <p className="text-xs text-slate-500">{ev.data.method}. Default |z| ≥ 4 per KPI. Missed: {ev.data.missed_list.map((m) => `${m.metric} ${m.date}`).join(', ') || 'none'}.</p>
              <p className="text-xs text-slate-500">False positives: {ev.data.false_positive_list.map((m) => `${m.metric} ${m.date} (z ${m.z.toFixed(1)})`).join(', ') || 'none'}.</p>
              <p className="text-xs text-slate-500">{ev.data.data_gap_alerts.length} data-gap days (missing warehouse reports) suppressed misleading anomalies.</p>
            </div>
            <table className="text-left text-sm" data-testid="sweep">
              <caption className="mb-1 text-left text-xs text-slate-500">Threshold sweep (not persisted)</caption>
              <thead className="text-xs uppercase text-slate-500"><tr><th>|z| ≥</th><th>Detected</th><th>True pos.</th><th>Precision</th><th>Recall</th></tr></thead>
              <tbody>{ev.data.threshold_sweep.map((r) => (
                <tr key={r.z_threshold} className={`border-t border-slate-100 ${r.z_threshold === 4 ? 'font-semibold' : ''}`}>
                  <td className="py-1">{r.z_threshold}</td><td>{r.detected}</td><td>{r.true_positives}</td><td>{pct(r.precision)}</td><td>{pct(r.recall)}</td></tr>))}</tbody>
            </table>
          </div>
        )}
      </Section>
      <Section title="Alert inbox" subtitle={list.data ? `${list.data.total} matching` : ''}
        actions={<div className="flex gap-2">
          <label className="sr-only" htmlFor="kind">Kind</label>
          <select id="kind" className="input w-auto" value={kind} onChange={(e) => setKind(e.target.value)} data-testid="kind-filter">
            <option value="">All kinds</option><option value="anomaly">Anomalies</option><option value="threshold">Thresholds</option><option value="data_gap">Data gaps</option>
          </select>
          <label className="sr-only" htmlFor="status">Status</label>
          <select id="status" className="input w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any status</option><option value="open">Open</option><option value="acknowledged">Acknowledged</option><option value="resolved">Resolved</option>
          </select>
        </div>}>
        {list.loading ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : !list.data?.items.length ? <EmptyState title="No alerts match" /> : (
          <ul>{list.data.items.map((a) => <AlertRow key={a.id} a={a} onDone={list.reload} />)}</ul>
        )}
      </Section>
    </div>
  )
}
