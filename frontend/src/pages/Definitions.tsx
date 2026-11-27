import { useState } from 'react'
import { api } from '../api'
import { ErrorBox, Loading, PageHeader, Section } from '../components/ui'
import { fmt } from '../format'
import { useLoad } from '../state'
import type { MetricDef } from '../types'

const num = (v: string) => (v.trim() === '' ? null : Number(v))

function Editor({ d, onSaved }: { d: MetricDef; onSaved: () => void }) {
  const scale = d.unit === 'percent' ? 100 : 1
  const show = (v: number | null) => (v === null ? '' : String(Math.round(v * scale * 1000) / 1000))
  const [f, setF] = useState({ warn_low: show(d.warn_low), warn_high: show(d.warn_high), crit_low: show(d.crit_low), crit_high: show(d.crit_high), anomaly_z: String(d.anomaly_z), changed_by: '' })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const save = async () => {
    setErr(''); setMsg('')
    const conv = (v: string) => { const n = num(v); return n === null ? null : n / scale }
    try {
      const r = await api.setThresholds(d.key, { warn_low: conv(f.warn_low), warn_high: conv(f.warn_high), crit_low: conv(f.crit_low), crit_high: conv(f.crit_high), anomaly_z: Number(f.anomaly_z), changed_by: f.changed_by })
      setMsg(`Saved as version ${r.version}; alerts re-evaluated.`); onSaved()
    } catch (e) { setErr((e as Error).message) }
  }
  const field = (k: keyof typeof f, label: string) => (
    <label className="text-xs text-slate-600">{label}
      <input className="input mt-1 py-1" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} inputMode="decimal" />
    </label>)
  return (
    <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-6" data-testid={`editor-${d.key}`}>
      {field('warn_low', `Warn below${scale === 100 ? ' (%)' : ''}`)}{field('crit_low', 'Critical below')}
      {field('warn_high', 'Warn above')}{field('crit_high', 'Critical above')}{field('anomaly_z', 'Anomaly |z| ≥')}{field('changed_by', 'Changed by')}
      <div className="col-span-2 flex items-center gap-3 sm:col-span-6">
        <button className="btn-primary py-1" onClick={save}>Save thresholds</button>
        {msg && <span className="text-sm text-emerald-700">{msg}</span>}
        {err && <span role="alert" className="text-sm text-rose-700">{err}</span>}
      </div>
    </div>
  )
}

export default function Definitions() {
  const k = useLoad(() => api.kpis(), [])
  const [open, setOpen] = useState<string | null>(null)
  if (k.loading) return <Loading />
  if (k.error) return <ErrorBox message={k.error} />
  return (
    <div className="space-y-6">
      <PageHeader title="KPI definitions" subtitle="The semantic layer: one definition per KPI, built only from whitelisted measures (formulas are versioned in sample-data/kpi_definitions.json and not editable through the API). Thresholds are editable." />
      {(['sales', 'operations'] as const).map((src) => (
        <Section key={src} title={src === 'sales' ? 'Sales KPIs' : 'Operations KPIs'}>
          <ul className="divide-y divide-slate-100">
            {k.data!.kpis.filter((c) => c.definition.source === src).map(({ definition: d }) => (
              <li key={d.key} className="py-3" data-testid={`def-${d.key}`}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div><span className="font-medium text-slate-900">{d.name}</span> <code className="text-xs text-slate-500">{d.key} · v{d.version}</code></div>
                  <button className="text-sm text-indigo-700 underline" onClick={() => setOpen(open === d.key ? null : d.key)}>{open === d.key ? 'Close' : 'Edit thresholds'}</button>
                </div>
                <p className="text-sm text-slate-600">{d.description}</p>
                <p className="mt-1 font-mono text-xs text-slate-700">{d.formula}</p>
                <p className="mt-1 text-xs text-slate-500">Unit {d.unit} · {d.direction.split('_').join(' ')} · by {d.dimension} · roll-up {d.rollup.split('_').join(' ')} · owner {d.owner} ·
                  thresholds {[['warn <', d.warn_low], ['crit <', d.crit_low], ['warn >', d.warn_high], ['crit >', d.crit_high]].filter(([, v]) => v !== null).map(([l, v]) => `${l} ${fmt(v as number, d.unit)}`).join(', ') || 'none'} · anomaly |z| ≥ {d.anomaly_z}</p>
                {open === d.key && <Editor d={d} onSaved={k.reload} />}
              </li>))}
          </ul>
        </Section>
      ))}
    </div>
  )
}
