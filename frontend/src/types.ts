export interface Meta {
  app_name: string; mode: 'demo' | 'production'; reporting_timezone: string; narrator: string
  llm_enabled: boolean; webhook_enabled: boolean; auth: string; data_label: string
}
export type Unit = 'currency' | 'count' | 'percent' | 'hours'
export interface MetricDef {
  id: number; key: string; name: string; description: string; formula: string; source: 'sales' | 'operations'
  numerator: string; denominator: string | null; unit: Unit; direction: string; dimension: string; rollup: string; owner: string
  warn_low: number | null; warn_high: number | null; crit_low: number | null; crit_high: number | null; anomaly_z: number
  version: number; updated_at: string
}
export interface KpiCard {
  definition: MetricDef; period_start: string | null; period_end: string | null; value: number | null; previous: number | null
  change: number | null; change_text: string | null; value_text: string | null; previous_text?: string; status: string
  sparkline: { period: string; value: number | null }[]
}
export interface KpiList { period_start: string | null; period_end: string | null; kpis: KpiCard[] }
export interface SeriesPoint { period: string; value: number | null; observation_id: number | null; source_row_count: number; days: number }
export interface Series {
  metric: MetricDef; grain: string; dimension: string; dimension_values: string[]; points: SeriesPoint[]
  alerts: { id: number; date: string; kind: string; severity: string; z_score: number | null; status: string }[]
}
export interface Breakdown { metric_key: string; dimension: string; unit: Unit; items: { dimension_value: string; value: number | null; source_row_count: number }[] }
export interface Freshness { source: string; kind: string; status: 'fresh' | 'stale' | 'no_data'; sla_hours: number; datasets: number; newest_record: string | null; last_import: string | null; lag_hours: number | null }
export interface Overview {
  datasets: number; rows_rejected: number; rows_total: number; open_alerts: Record<string, number>; freshness: Freshness[]
  reconciliation: { available: boolean; cells?: number; matched?: number; accuracy?: number | null }
  latest_report: { id: string; title: string; grounded: boolean; status: string; headline: string | null; created_at: string } | null
}
export interface Alert {
  id: number; kind: 'anomaly' | 'threshold' | 'data_gap'; severity: string; status: string; source: string
  metric_key: string | null; metric_name: string | null; unit: Unit | null; observation_id: number | null; business_date: string
  dimension_value: string; direction: string; value: number; expected: number | null; threshold: number | null; z_score: number | null
  method: string; message: string; acknowledged_by: string | null; acknowledged_at: string | null; created_at: string
}
export interface AlertList { total: number; open_by_kind: Record<string, number>; items: Alert[] }
export interface Evaluation {
  label: string; method: string; ground_truth_count: number; detected_count: number; true_positives: number
  false_positives: number; false_negatives: number; precision: number | null; recall: number | null
  threshold_sweep: { z_threshold: number; detected: number; true_positives: number; precision: number | null; recall: number | null }[]
  data_gap_alerts: { date: string; message: string }[]
  false_positive_list: { metric: string; date: string; z: number }[]; missed_list: { metric: string; date: string }[]
  matched_list: { metric: string; date: string; z: number }[]
}
export interface Dataset {
  id: string; name: string; kind: string; filename: string; sha256: string; size_bytes: number; source_timezone: string; status: string
  row_count: number; accepted_count: number; warning_count: number; rejected_count: number; min_business_date: string | null
  max_business_date: string | null; max_record_ts: string | null; processing_ms: number; imported_at: string
}
export interface QualityIssue { code: string; severity: string; description: string; count: number; sample_rows: number[] }
export interface DatasetDetail extends Dataset {
  quality_report: { rows: number; accepted: number; warnings: number; rejected: number; validity_rate: number
    columns: Record<string, { missing: number; completeness: number }>; issues: QualityIssue[]
    missing_dates?: { warehouse: string; date: string }[]; timestamp_formats?: Record<string, number> }
}
export interface SourceRow { id: number; row_number: number; status: string; raw: Record<string, string>; issues: { code: string; column: string | null; severity: string }[] }
export interface Reconciliation {
  available: boolean; detail?: string; cells?: number; matched?: number; accuracy?: number | null; tolerance?: string; method?: string
  control_dataset_name?: string
  rows: { month: string; metric_key: string; control_value: number; engine_value: number | null; difference: number | null; matched: boolean; unit: string }[]
}
export interface Fact { id: string; kind: string; label: string; text: string; value: number | null; metric_key?: string; drilldown?: { metric_key: string; start: string; end: string; dimension: string } }
export interface Sentence { section: string; text: string; citations: string[] }
export interface ReportSummary {
  id: string; title: string; period_start: string; period_end: string; narrator: string; narrator_note: string; status: string
  grounded: boolean; generation_ms: number; approved_by: string | null; approved_at: string | null; delivered_at: string | null; created_at: string
}
export interface Grounding { grounded: boolean; sentences_checked: number; numbers_checked: number; unsupported: { sentence: number; token: string }[]; rule: string }
export interface Report extends ReportSummary {
  content: { period_label: string; period_start: string; period_end: string; previous_start: string; previous_end: string; sentences: Sentence[]; facts: Fact[] }
  grounding: Grounding; markdown: string
}
export interface SchedulePreview {
  cadence: string; label: string; when: string; covers: string; timezone: string
  next_runs: { run_at_local: string; run_at_utc: string; period_start: string; period_end: string }[]
  preview_note: string; delivery: { enabled: boolean; detail: string }
  preview: { period_start: string; period_end: string; content: Report['content']; grounding: Grounding; generation_ms: number; narrator_note: string } | null
}
export interface Drilldown {
  metric: MetricDef; start: string; end: string; dimension: string; value: number | null; value_text: string
  observations: { id: number; date: string; value: number | null; source_row_count: number }[]
  source_row_total: number; page: number; page_size: number; rows: Record<string, unknown>[]; note: string
}
