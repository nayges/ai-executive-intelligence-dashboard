import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Fact, Grounding, Report } from '../types'

function drillLink(f: Fact) {
  const d = f.drilldown
  return d ? `/drilldown?metric=${d.metric_key}&start=${d.start}&end=${d.end}&dimension=${encodeURIComponent(d.dimension)}` : null
}

export function SummaryBody({ content, grounding }: { content: Report['content']; grounding: Grounding }) {
  const [active, setActive] = useState<string | null>(null)
  const facts = new Map(content.facts.map((f) => [f.id, f]))
  const sections: [string, Report['content']['sentences']][] = []
  for (const s of content.sentences) {
    const last = sections[sections.length - 1]
    if (last && last[0] === s.section) last[1].push(s); else sections.push([s.section, [s]])
  }
  const fact = active ? facts.get(active) : null
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2" data-testid="summary-body">
        {sections.map(([title, ss]) => (
          <div key={title}>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h3>
            <ul className="mt-1 space-y-1.5">
              {ss.map((s, i) => (
                <li key={i} className="text-sm leading-relaxed text-slate-800">
                  {s.text}{' '}
                  {s.citations.map((c) => (
                    <button key={c} onClick={() => setActive(c)} data-testid="citation"
                      className={`ml-0.5 rounded px-1 align-super text-[10px] font-semibold ${active === c ? 'bg-indigo-600 text-white' : 'bg-indigo-50 text-indigo-700 hover:bg-indigo-100'}`}>{c}</button>))}
                </li>))}
            </ul>
          </div>))}
      </div>
      <aside className="space-y-4">
        <div className={`rounded-lg border p-3 text-sm ${grounding.grounded ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-rose-200 bg-rose-50 text-rose-900'}`} data-testid="grounding">
          <strong>Grounding check {grounding.grounded ? 'passed' : 'FAILED'}</strong>
          <div className="text-xs">{grounding.numbers_checked} numbers in {grounding.sentences_checked} sentences checked. Rule: {grounding.rule}.</div>
          {grounding.unsupported.length > 0 && <div className="text-xs">Unsupported: {grounding.unsupported.map((u) => u.token).join(', ')}</div>}
        </div>
        <div className="rounded-lg border border-slate-200 p-3 text-sm" data-testid="fact-panel">
          {fact ? (
            <>
              <div className="text-xs uppercase text-slate-500">{fact.id} · {fact.kind.replace('_', ' ')}</div>
              <div className="font-medium">{fact.label}</div>
              <div className="text-lg font-semibold">{fact.text}</div>
              {drillLink(fact) ? <Link className="text-indigo-700 underline" to={drillLink(fact)!} data-testid="fact-drill">Show source rows →</Link> : <div className="text-xs text-slate-500">Derived count (no row-level drill-down).</div>}
            </>
          ) : <p className="text-slate-500">Click a citation (F1, F2…) to see the computed fact and drill down to its source rows.</p>}
        </div>
      </aside>
    </div>
  )
}
