import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useApp } from '../state'

const NAV = [
  { to: '/', label: 'Executive overview', id: 'overview', end: true, icon: 'M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z' },
  { to: '/sales', label: 'Sales', id: 'sales', icon: 'M4 20V10h3v10H4zm6 0V4h3v16h-3zm6 0v-7h3v7h-3z' },
  { to: '/operations', label: 'Operations', id: 'operations', icon: 'M3 7h11v8H3V7zm11 3h4l3 3v2h-7v-5zM6 18a2 2 0 100-4 2 2 0 000 4zm11 0a2 2 0 100-4 2 2 0 000 4z' },
  { to: '/alerts', label: 'Alerts & anomalies', id: 'alerts', icon: 'M12 2l10 18H2L12 2zm-1 7v5h2V9h-2zm0 7v2h2v-2h-2z' },
  { to: '/reports', label: 'Executive reports', id: 'reports', icon: 'M6 2h9l5 5v15H6V2zm8 1.5V8h4.5L14 3.5zM8 12h8v2H8v-2zm0 4h8v2H8v-2z' },
  { to: '/data', label: 'Data & quality', id: 'data', icon: 'M12 3C7 3 3 4.8 3 7v10c0 2.2 4 4 9 4s9-1.8 9-4V7c0-2.2-4-4-9-4zm0 2c4.4 0 7 1.4 7 2s-2.6 2-7 2-7-1.4-7-2 2.6-2 7-2z' },
  { to: '/definitions', label: 'KPI definitions', id: 'definitions', icon: 'M4 4h16v4H4V4zm0 6h10v4H4v-4zm0 6h16v4H4v-4z' },
]

export function ThemeToggle() {
  const { theme, setTheme } = useApp()
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <button type="button" data-testid="theme-toggle" aria-label={`Switch to ${next} mode`} aria-pressed={theme === 'dark'}
      onClick={() => setTheme(next)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
      {theme === 'dark' ? 'Light' : 'Dark'}
    </button>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { meta } = useApp()
  return (
    <div className="flex h-full flex-col gap-5 bg-slate-900 py-5 text-slate-200">
      <div className="flex items-center gap-2 px-5 font-semibold text-white">
        <img src="/favicon.svg" alt="" className="h-7 w-7" />
        <span className="leading-tight">Executive<br />Intelligence</span>
      </div>
      <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 px-2">
        {NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} onClick={onNavigate} data-testid={`nav-${n.id}`}
            className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${isActive ? 'bg-indigo-600 font-medium text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}`}>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden><path d={n.icon} /></svg>{n.label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-1 px-5 text-xs text-slate-400">
        <div>Mode: <span data-testid="mode-label" className="font-medium text-slate-200">{meta?.mode ?? '…'}</span></div>
        <div>Narrator: {meta ? (meta.llm_enabled ? 'LLM available (validated)' : 'template (no AI model)') : '…'}</div>
        <div>Report delivery: {meta ? (meta.webhook_enabled ? 'webhook configured' : 'disabled') : '…'}</div>
        <div>Timezone: {meta?.reporting_timezone ?? '…'}</div>
      </div>
    </div>
  )
}

function ApiKeyBar() {
  const [key, setKey] = useState(sessionStorage.getItem('execdash_api_key') ?? '')
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 border-b border-slate-200 bg-slate-100 px-4 py-2 text-sm">
      <label htmlFor="api-key">API key (production mode; kept for this browser session only)</label>
      <input id="api-key" type="password" autoComplete="off" className="input w-64" value={key} onChange={(e) => setKey(e.target.value)} />
      <button className="btn-secondary px-3 py-1" onClick={() => { sessionStorage.setItem('execdash_api_key', key); window.location.reload() }}>Save</button>
    </div>
  )
}

export function Layout({ children }: { children: ReactNode }) {
  const { meta, metaError } = useApp()
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  return (
    <div className="flex min-h-screen text-slate-800">
      <aside className="hidden w-60 shrink-0 bg-slate-900 lg:block"><div className="sticky top-0 h-screen overflow-y-auto"><Sidebar /></div></aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button className="absolute inset-0 bg-slate-900/60" aria-label="Close menu" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85%] shadow-xl"><Sidebar onNavigate={() => setOpen(false)} /></div>
        </div>
      )}
      <div className="min-w-0 flex-1 overflow-x-clip">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-slate-700 hover:bg-slate-100 lg:hidden" aria-label="Open menu" data-testid="menu-button" onClick={() => setOpen(true)}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor" aria-hidden><path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z" /></svg>
          </button>
          <span className="truncate font-semibold text-slate-900 lg:hidden">Executive Intelligence</span>
          <div className="ml-auto flex items-center gap-2">
            {meta && <span className={`badge ${meta.mode === 'demo' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{meta.mode === 'demo' ? 'Demo mode' : 'Production mode'}</span>}
            <ThemeToggle />
          </div>
        </header>
        {meta?.mode === 'demo' && (
          <div data-testid="demo-banner" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs text-amber-900 sm:text-sm">
            <strong>Demonstration mode</strong> — all data is <strong>synthetic</strong> (Harbor &amp; Pine Outfitters is fictional). Summaries are written by a
            <strong> deterministic template narrator</strong> (no AI model); external delivery is disabled.
          </div>
        )}
        {meta?.mode === 'production' && <ApiKeyBar />}
        {metaError && <div role="alert" className="bg-rose-50 px-4 py-2 text-center text-sm text-rose-800">API unavailable: {metaError}</div>}
        <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        <footer className="border-t border-slate-200 px-4 py-6 text-center text-xs text-slate-500">
          Every number is computed from imported source rows · click any chart point to drill down · formulas on the KPI definitions page
        </footer>
      </div>
    </div>
  )
}
