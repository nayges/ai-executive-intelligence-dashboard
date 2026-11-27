import type { AlertList, Breakdown, DatasetDetail, Dataset, Drilldown, Evaluation, Freshness, KpiList, Meta, MetricDef, Overview, Reconciliation, Report, ReportSummary, SchedulePreview, Series, SourceRow, Alert } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

const apiKey = () => sessionStorage.getItem('execdash_api_key') ?? ''

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (!(init.body instanceof FormData) && init.body) headers['Content-Type'] = 'application/json'
  if (apiKey()) headers['X-API-Key'] = apiKey()
  let res: Response
  try {
    res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } })
  } catch {
    throw new ApiError(0, 'Cannot reach the API server. Is the backend running?')
  }
  if (!res.ok) {
    let body: { detail?: string; errors?: { loc: string[]; msg: string }[] } = {}
    try { body = await res.json() } catch { /* non-JSON error */ }
    const detail = body.errors?.length ? `${body.detail}: ${body.errors.map((e) => `${e.loc.slice(1).join('.')} ${e.msg}`).join('; ')}` : body.detail
    throw new ApiError(res.status, detail ?? `Request failed (${res.status})`)
  }
  const ct = res.headers.get('content-type') ?? ''
  return (ct.includes('application/json') ? res.json() : res.text()) as Promise<T>
}

const post = <T>(path: string, body: unknown, headers: Record<string, string> = {}) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body), headers })
const qs = (p: Record<string, string | number | undefined | null>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => [k, String(v)])).toString()

export const api = {
  meta: () => request<Meta>('/api/meta'),
  overview: () => request<Overview>('/api/overview'),
  seed: () => post<unknown>('/api/demo/seed', {}),
  kpis: () => request<KpiList>('/api/kpis'),
  series: (key: string, grain: string, dimension: string) => request<Series>(`/api/kpis/${key}/series?${qs({ grain, dimension })}`),
  breakdown: (key: string, start: string, end: string) => request<Breakdown>(`/api/kpis/${key}/breakdown?${qs({ start, end })}`),
  setThresholds: (key: string, body: unknown) => post<MetricDef>(`/api/kpis/${key}/thresholds`, body),
  drilldown: (p: { metric: string; start: string; end: string; dimension?: string; page?: number }) => request<Drilldown>(`/api/drilldown?${qs(p)}`),
  alerts: (p: Record<string, string>) => request<AlertList>(`/api/alerts?${qs(p)}`),
  acknowledge: (id: number, acknowledged_by: string, resolve = false) => post<Alert>(`/api/alerts/${id}/acknowledge`, { acknowledged_by, resolve }),
  evaluation: () => request<Evaluation>('/api/anomalies/evaluation'),
  datasets: () => request<Dataset[]>('/api/datasets'),
  dataset: (id: string) => request<DatasetDetail>(`/api/datasets/${id}`),
  rows: (id: string, status: string, page: number) => request<{ total: number; rows: SourceRow[] }>(`/api/datasets/${id}/rows?${qs({ status, page, page_size: 25 })}`),
  importCsv: (form: FormData) => request<{ dataset: DatasetDetail; created: boolean; pipeline: Record<string, unknown> }>('/api/datasets/import', { method: 'POST', body: form }),
  freshness: () => request<Freshness[]>('/api/freshness'),
  reconciliation: () => request<Reconciliation>('/api/quality/reconciliation'),
  reports: () => request<ReportSummary[]>('/api/reports'),
  report: (id: string) => request<Report>(`/api/reports/${id}`),
  createReport: (body: unknown, key: string) => post<Report>('/api/reports', body, { 'Idempotency-Key': key }),
  approve: (id: string, approved_by: string) => post<Report>(`/api/reports/${id}/approve`, { approved_by }),
  deliver: (id: string) => post<Report>(`/api/reports/${id}/deliver`, { confirm: true }),
  schedule: (cadence: string) => request<SchedulePreview>(`/api/schedules/${cadence}/preview`),
  markdownUrl: (id: string) => `/api/reports/${id}/markdown`,
}
