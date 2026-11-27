import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { EmptyState, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmt, fmtDateTime, pct } from '../format'
import { useLoad } from '../state'

function ImportForm({ onDone }: { onDone: (id: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    if (!(form.get('file') as File)?.name) { setErr('Choose a CSV file'); return }
    setBusy(true); setErr(''); setMsg('')
    try {
      const r = await api.importCsv(form)
      const q = r.dataset
      setMsg(r.created ? `Imported ${q.row_count.toLocaleString()} rows: ${q.accepted_count.toLocaleString()} accepted, ${q.warning_count} with warnings, ${q.rejected_count} rejected.` : 'Identical file was already imported — nothing changed (idempotent).')
      onDone(q.id)
    } catch (ex) { setErr((ex as Error).message) } finally { setBusy(false) }
  }
  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-5" data-testid="import-form">
      <label className="text-sm sm:col-span-2">CSV file<input name="file" type="file" accept=".csv,text/csv" className="input mt-1" data-testid="file-input" /></label>
      <label className="text-sm">Kind
        <select name="kind" className="input mt-1" defaultValue="sales_orders" data-testid="kind-select">
          <option value="sales_orders">Sales orders</option><option value="operations_daily">Operations daily</option><option value="control_totals">Control totals</option>
        </select></label>
      <label className="text-sm">Source timezone (for timestamps without offset)<input name="source_timezone" className="input mt-1" defaultValue="America/Toronto" /></label>
      <label className="text-sm">Name (optional)<input name="name" className="input mt-1" maxLength={120} /></label>
      <div className="flex flex-wrap items-center gap-3 sm:col-span-5">
        <button className="btn-primary" disabled={busy} data-testid="import-button">{busy ? <><Spinner /> Validating…</> : 'Import CSV'}</button>
        {msg && <span className="text-sm text-emerald-700" data-testid="import-result">{msg}</span>}
        {err && <span role="alert" className="text-sm text-rose-700" data-testid="import-error">{err}</span>}
      </div>
      <p className="text-xs text-slate-500 sm:col-span-5">Rows are untrusted input: each is validated and stored verbatim for audit; rejected rows never reach KPIs. Max 10 MB. Required columns are listed in sample-data/README.md.</p>
    </form>
  )
}

function DatasetQuality({ id }: { id: string }) {
  const ds = useLoad(() => api.dataset(id), [id])
  const [status, setStatus] = useState('rejected')
  const [page, setPage] = useState(1)
  const rows = useLoad(() => api.rows(id, status, page), [id, status, page])
  if (ds.loading) return <Loading />
  if (ds.error) return <ErrorBox message={ds.error} />
  const d = ds.data!
  const q = d.quality_report
  return (
    <Section title={`Quality report — ${d.name}`} subtitle={`${d.filename} · sha256 ${d.sha256.slice(0, 12)}… · imported ${fmtDateTime(d.imported_at)} · processed in ${d.processing_ms.toFixed(0)} ms`}>
      <div className="grid gap-4 sm:grid-cols-4" data-testid="quality-summary">
        {[['Rows', q.rows], ['Accepted', q.accepted], ['Warnings', q.warnings], ['Rejected', q.rejected]].map(([l, v]) => (
          <div key={l as string} className="rounded-lg bg-slate-50 p-3"><div className="text-xs uppercase text-slate-500">{l}</div><div className="text-xl font-semibold">{(v as number).toLocaleString()}</div></div>))}
      </div>
      <p className="mt-2 text-sm text-slate-600">Validity rate {pct(q.validity_rate)}{q.timestamp_formats ? ` · timestamp formats: ${Object.entries(q.timestamp_formats).map(([k, v]) => `${v.toLocaleString()} ${k}`).join(', ')}` : ''}</p>
      <div className="mt-4 grid gap-6 lg:grid-cols-2">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm" data-testid="issues-table">
            <caption className="mb-1 text-left text-xs font-semibold uppercase text-slate-500">Issues</caption>
            <thead className="text-xs uppercase text-slate-500"><tr><th>Rule</th><th>Outcome</th><th>Rows</th><th>Examples</th></tr></thead>
            <tbody>{q.issues.length === 0 ? <tr><td colSpan={4} className="py-2 text-slate-500">No issues</td></tr> : q.issues.map((i) => (
              <tr key={i.code} className="border-t border-slate-100 align-top">
                <td className="py-1.5"><div className="font-medium">{i.code}</div><div className="text-xs text-slate-500">{i.description}</div></td>
                <td><span className={`badge ${i.severity === 'reject' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}`}>{i.severity}</span></td>
                <td>{i.count}</td><td className="text-xs">rows {i.sample_rows.join(', ')}</td></tr>))}</tbody>
          </table>
        </div>
        <div>
          <table className="w-full text-left text-sm">
            <caption className="mb-1 text-left text-xs font-semibold uppercase text-slate-500">Column completeness</caption>
            <tbody>{Object.entries(q.columns).map(([c, v]) => (
              <tr key={c} className="border-t border-slate-100"><td className="py-1 font-mono text-xs">{c}</td><td className="w-1/2"><div className="h-2 rounded bg-slate-100"><div className="h-2 rounded bg-indigo-500" style={{ width: `${v.completeness * 100}%` }} /></div></td><td className="text-right text-xs">{pct(v.completeness)} ({v.missing} missing)</td></tr>))}</tbody>
          </table>
          {q.missing_dates && <p className="mt-3 text-sm" data-testid="missing-dates"><strong>Missing warehouse days:</strong> {q.missing_dates.length ? q.missing_dates.map((m) => `${m.warehouse} ${m.date}`).join(', ') : 'none'}</p>}
        </div>
      </div>
      <div className="mt-6">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold">Source rows</h3>
          <label className="sr-only" htmlFor="row-status">Status</label>
          <select id="row-status" className="input w-auto py-1" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }} data-testid="row-status">
            <option value="rejected">Rejected</option><option value="warning">Warnings</option><option value="accepted">Accepted</option><option value="">All</option>
          </select>
          {rows.data && <span className="text-xs text-slate-500">{rows.data.total.toLocaleString()} rows</span>}
        </div>
        {rows.loading ? <Loading /> : rows.error ? <ErrorBox message={rows.error} /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[800px] text-left text-xs" data-testid="rows-table">
              <thead className="uppercase text-slate-500"><tr><th className="py-1">Row</th><th>Raw values (untrusted, shown as text)</th><th>Issues</th></tr></thead>
              <tbody>{rows.data!.rows.map((r) => (
                <tr key={r.id} className="border-t border-slate-100 align-top">
                  <td className="py-1.5">#{r.row_number}</td>
                  <td className="font-mono">{Object.entries(r.raw).map(([k, v]) => `${k}=${v === '' ? '∅' : v}`).join(' · ')}</td>
                  <td>{r.issues.map((i) => <span key={i.code + i.column} className={`badge mr-1 ${i.severity === 'reject' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}`}>{i.code}</span>)}</td>
                </tr>))}</tbody>
            </table>
            <div className="mt-2 flex gap-2 text-sm"><button className="btn-secondary py-1" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <button className="btn-secondary py-1" disabled={(rows.data?.total ?? 0) <= page * 25} onClick={() => setPage(page + 1)}>Next</button></div>
          </div>)}
      </div>
    </Section>
  )
}

export default function Data() {
  const { id } = useParams()
  const navigate = useNavigate()
  const list = useLoad(() => api.datasets(), [])
  const rec = useLoad(() => api.reconciliation(), [])
  const [onlyMismatch, setOnlyMismatch] = useState(false)
  const selected = id ?? list.data?.find((d) => d.kind === 'sales_orders')?.id ?? list.data?.[0]?.id
  return (
    <div className="space-y-6">
      <PageHeader title="Data & quality" subtitle="CSV ingestion, validation, lineage and reconciliation against finance control totals." />
      <Section title="Import a CSV"><ImportForm onDone={(newId) => { list.reload(); rec.reload(); navigate(`/data/${newId}`) }} /></Section>
      <Section title="Imported datasets">
        {list.loading ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : !list.data?.length ? <EmptyState title="Nothing imported yet" /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm" data-testid="datasets-table">
              <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1">Name</th><th>Kind</th><th>Rows</th><th>Rejected</th><th>Business dates</th><th>Imported</th></tr></thead>
              <tbody>{list.data.map((d) => (
                <tr key={d.id} className={`border-t border-slate-100 ${d.id === selected ? 'bg-indigo-50' : ''}`}>
                  <td className="py-1.5"><Link className="text-indigo-700 underline" to={`/data/${d.id}`}>{d.name}</Link></td><td>{d.kind}</td>
                  <td>{d.row_count.toLocaleString()}</td><td>{d.rejected_count}</td><td>{d.min_business_date} → {d.max_business_date}</td><td>{fmtDateTime(d.imported_at)}</td></tr>))}</tbody>
            </table>
          </div>)}
      </Section>
      {selected && <DatasetQuality id={selected} />}
      <Section title="KPI reconciliation" subtitle={rec.data?.available ? `${rec.data.method}. Tolerance: ${rec.data.tolerance}.` : undefined}
        actions={<label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyMismatch} onChange={(e) => setOnlyMismatch(e.target.checked)} /> Mismatches only</label>}>
        {rec.loading ? <Loading /> : rec.error ? <ErrorBox message={rec.error} /> : !rec.data?.available ? <EmptyState title="No control totals imported">{rec.data?.detail}</EmptyState> : (
          <>
            <p className="mb-2 text-sm" data-testid="recon-summary"><strong>{rec.data.matched}/{rec.data.cells}</strong> month × metric cells match ({pct(rec.data.accuracy)}) against “{rec.data.control_dataset_name}”.</p>
            <div className="max-h-96 overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 bg-white text-xs uppercase text-slate-500"><tr><th className="py-1">Month</th><th>Metric</th><th>Control</th><th>KPI engine</th><th>Diff</th><th /></tr></thead>
                <tbody>{rec.data.rows.filter((r) => !onlyMismatch || !r.matched).map((r) => (
                  <tr key={r.month + r.metric_key} className="border-t border-slate-100">
                    <td className="py-1">{r.month}</td><td>{r.metric_key}</td><td>{fmt(r.control_value, r.unit === 'currency' ? 'currency' : 'count')}</td>
                    <td>{fmt(r.engine_value, r.unit === 'currency' ? 'currency' : 'count')}</td><td>{r.difference === null ? '—' : r.difference.toFixed(2)}</td>
                    <td>{r.matched ? <span className="badge bg-emerald-100 text-emerald-800">match</span> : <span className="badge bg-rose-100 text-rose-800">mismatch</span>}</td></tr>))}</tbody>
              </table>
            </div>
          </>)}
      </Section>
    </div>
  )
}
