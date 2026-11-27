import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { fmtDateTime } from '../format'
import { useApp, useLoad } from '../state'
import { SummaryBody } from './ReportView'

export default function ReportDetail() {
  const { id = '' } = useParams()
  const { meta } = useApp()
  const r = useLoad(() => api.report(id), [id])
  const [who, setWho] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  if (r.loading) return <Loading />
  if (r.error) return <ErrorBox message={r.error} />
  const rep = r.data!
  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setErr('')
    try { await fn(); r.reload() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-6">
      <PageHeader title={rep.title}
        subtitle={<>Compared with {rep.content.previous_start} → {rep.content.previous_end} · generated in {rep.generation_ms.toFixed(0)} ms · {fmtDateTime(rep.created_at)}</>}
        actions={<div className="flex gap-2"><a className="btn-secondary" href={api.markdownUrl(rep.id)}>Download Markdown</a><Link className="btn-secondary" to="/reports">All reports</Link></div>} />
      <div className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm text-slate-700" data-testid="narrator-note">{rep.narrator_note}</div>
      <Section title="Summary"><SummaryBody content={rep.content} grounding={rep.grounding} /></Section>
      <Section title="Approval & delivery" subtitle="Delivery is an external write: it needs a named human approval, an explicit confirmation and a configured webhook.">
        <div className="flex flex-wrap items-center gap-3 text-sm" data-testid="approval">
          <span className="badge bg-slate-100 text-slate-700" data-testid="report-status">{rep.status}</span>
          {rep.approved_by && <span>Approved by <strong>{rep.approved_by}</strong> at {fmtDateTime(rep.approved_at)}</span>}
          {rep.status === 'draft' && <>
            <label className="sr-only" htmlFor="approver">Approver name</label>
            <input id="approver" className="input w-48 py-1" placeholder="Approver name" value={who} onChange={(e) => setWho(e.target.value)} />
            <button className="btn-primary py-1" disabled={busy || who.trim().length < 2 || !rep.grounded} onClick={() => act(() => api.approve(rep.id, who.trim()))} data-testid="approve-button">Approve</button>
          </>}
          {rep.status === 'approved' && (
            <button className="btn-secondary py-1" disabled={busy} data-testid="deliver-button"
              onClick={() => window.confirm('Send this report to the configured webhook? This is an external action.') && act(() => api.deliver(rep.id))}>Deliver…</button>)}
          {!meta?.webhook_enabled && <span className="text-xs text-slate-500">Delivery disabled: no REPORT_WEBHOOK_URL configured (default).</span>}
          {err && <span role="alert" className="text-rose-700" data-testid="approval-error">{err}</span>}
        </div>
      </Section>
    </div>
  )
}
