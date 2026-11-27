import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDateTime } from '../format'
import { useApp, useLoad } from '../state'
import { SummaryBody } from './ReportView'

export default function Reports() {
  const { meta } = useApp()
  const navigate = useNavigate()
  const list = useLoad(() => api.reports(), [])
  const [cadence, setCadence] = useState('weekly')
  const sched = useLoad(() => api.schedule(cadence), [cadence])
  const [f, setF] = useState({ period_start: '2026-10-01', period_end: '2026-10-31', narrator: 'template', title: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const generate = async () => {
    setBusy(true); setErr('')
    try {
      const r = await api.createReport({ ...f, title: f.title || null }, crypto.randomUUID())
      navigate(`/reports/${r.id}`)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Executive reports" subtitle="Grounded summaries: numbers come only from computed facts, each sentence cites its facts, and a checker verifies every number." />
      <Section title="Generate a summary">
        <div className="grid gap-3 sm:grid-cols-5" data-testid="report-form">
          <label className="text-sm">From<input type="date" className="input mt-1" value={f.period_start} onChange={(e) => setF({ ...f, period_start: e.target.value })} data-testid="period-start" /></label>
          <label className="text-sm">To<input type="date" className="input mt-1" value={f.period_end} onChange={(e) => setF({ ...f, period_end: e.target.value })} data-testid="period-end" /></label>
          <label className="text-sm">Narrator
            <select className="input mt-1" value={f.narrator} onChange={(e) => setF({ ...f, narrator: e.target.value })}>
              <option value="template">Deterministic template (no AI)</option>
              <option value="llm" disabled={!meta?.llm_enabled}>LLM (validated){meta?.llm_enabled ? '' : ' — not configured'}</option>
            </select></label>
          <label className="text-sm sm:col-span-2">Title (optional)<input className="input mt-1" maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <div className="flex items-center gap-3 sm:col-span-5">
            <button className="btn-primary" onClick={generate} disabled={busy} data-testid="generate-button">{busy ? <><Spinner /> Generating…</> : 'Generate report'}</button>
            {err && <span role="alert" className="text-sm text-rose-700" data-testid="report-error">{err}</span>}
          </div>
        </div>
      </Section>
      <Section title="Reports">
        {list.loading ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : !list.data?.length ? <EmptyState title="No reports yet" /> : (
          <ul className="divide-y divide-slate-100" data-testid="reports-list">
            {list.data.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <Link className="font-medium text-indigo-700 underline" to={`/reports/${r.id}`}>{r.title}</Link>
                <span className="flex flex-wrap gap-2 text-xs">
                  <span className={`badge ${r.grounded ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{r.grounded ? 'grounded' : 'ungrounded'}</span>
                  <span className="badge bg-slate-100 text-slate-700">{r.status}</span>
                  <span className="badge bg-slate-100 text-slate-700">{r.narrator}</span>
                  <span className="text-slate-500">{r.generation_ms.toFixed(0)} ms · {fmtDateTime(r.created_at)}</span>
                </span>
              </li>))}
          </ul>)}
      </Section>
      <Section title="Scheduled report preview" subtitle="Dry run: what each schedule would send. Nothing is sent."
        actions={<div className="flex gap-1" role="tablist">{['weekly', 'monthly'].map((c) => (
          <button key={c} role="tab" aria-selected={cadence === c} onClick={() => setCadence(c)} data-testid={`cadence-${c}`}
            className={`rounded-full border px-3 py-1 text-sm capitalize ${cadence === c ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300'}`}>{c}</button>))}</div>}>
        {sched.loading ? <Loading /> : sched.error ? <ErrorBox message={sched.error} /> : sched.data && (
          <div className="space-y-4" data-testid="schedule-preview">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="text-sm">
                <p><strong>{sched.data.label}</strong> — {sched.data.when} ({sched.data.timezone}), covers the {sched.data.covers}.</p>
                <p className={`mt-1 text-xs ${sched.data.delivery.enabled ? 'text-emerald-700' : 'text-amber-700'}`} data-testid="delivery-status">{sched.data.delivery.detail}</p>
              </div>
              <table className="text-left text-xs">
                <caption className="mb-1 text-left font-semibold uppercase text-slate-500">Next runs (DST-aware)</caption>
                <thead className="text-slate-500"><tr><th>Local</th><th>UTC</th><th>Period</th></tr></thead>
                <tbody>{sched.data.next_runs.map((r) => (
                  <tr key={r.run_at_utc} className="border-t border-slate-100"><td className="py-1">{r.run_at_local.slice(0, 16).replace('T', ' ')} {r.run_at_local.slice(19)}</td><td>{r.run_at_utc.slice(0, 16).replace('T', ' ')}</td><td>{r.period_start} → {r.period_end}</td></tr>))}</tbody>
              </table>
            </div>
            <p className="text-xs text-slate-500">{sched.data.preview_note}</p>
            {sched.data.preview ? (
              <div className="rounded-lg border border-dashed border-slate-300 p-4">
                <div className="mb-2 text-xs uppercase text-slate-500">Preview · {sched.data.preview.period_start} → {sched.data.preview.period_end} · {sched.data.preview.generation_ms.toFixed(0)} ms</div>
                <SummaryBody content={sched.data.preview.content} grounding={sched.data.preview.grounding} />
              </div>) : <EmptyState title="No data to preview" />}
          </div>)}
      </Section>
    </div>
  )
}
