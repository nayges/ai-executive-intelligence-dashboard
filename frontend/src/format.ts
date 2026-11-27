import type { Unit } from './types'

export function fmt(v: number | null | undefined, unit: Unit | string | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'n/a'
  if (unit === 'currency') return Math.abs(v) >= 1000 ? `$${Math.round(v).toLocaleString('en-US')}` : `$${v.toFixed(2)}`
  if (unit === 'percent') return `${(v * 100).toFixed(1)}%`
  if (unit === 'hours') return `${v.toFixed(1)} h`
  return Math.round(v).toLocaleString('en-US')
}
export const fmtAxis = (v: number, unit: Unit) =>
  unit === 'currency' ? (v >= 1000 ? `$${Math.round(v / 1000)}k` : `$${v}`) : unit === 'percent' ? `${(v * 100).toFixed(0)}%` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(Math.round(v * 10) / 10)
export const fmtDateTime = (iso: string | null) => (iso ? new Date(iso).toLocaleString('en-CA', { timeZone: 'America/Toronto', dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const pct = (v: number | null | undefined) => (v === null || v === undefined ? 'n/a' : `${(v * 100).toFixed(1)}%`)
export const ALL = '__all__'
export const dimLabel = (d: string) => (d === ALL ? 'Company total' : d)
export function changeTone(change: number | null, direction: string) {
  if (change === null || Math.abs(change) < 1e-9 || direction === 'neutral') return 'text-slate-500'
  const good = direction === 'higher_is_better' ? change > 0 : change < 0
  return good ? 'text-emerald-700' : 'text-rose-700'
}
export const sevClass: Record<string, string> = {
  critical: 'bg-rose-100 text-rose-800', warning: 'bg-amber-100 text-amber-800', info: 'bg-sky-100 text-sky-800',
  ok: 'bg-emerald-100 text-emerald-800', no_data: 'bg-slate-100 text-slate-600',
}
