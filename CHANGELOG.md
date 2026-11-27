# Changelog

## 0.1.0 — 2026-11-27
First public version.
- CSV ingestion (sales orders, operations daily, control totals) with row/file validation, quality report,
  SHA-256 idempotency and source-row lineage.
- Semantic KPI layer (10 definitions), KPI engine with stable observation ids, week/month rollups.
- Robust z-score anomaly detection, threshold alerts, data-gap alerts, acknowledgement; evaluation vs injected
  ground truth with threshold sweep.
- Grounded executive summaries (fact book, template narrator, grounding checker, optional LLM narrator with
  fallback), approval and opt-in webhook delivery, DST-aware schedule preview.
- Reconciliation against control totals (API, UI, CLI gate).
- React dashboard: Overview, Sales, Operations, Drill-down, Alerts, Definitions, Data, Reports; dark mode; mobile.
- pytest (47), Playwright (8), GitHub Actions CI, benchmark script.
