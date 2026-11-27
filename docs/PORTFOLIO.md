# Portfolio material

## Repository description
Executive BI dashboard with traceable numbers: CSV quality checks, semantic KPIs, robust anomaly detection, grounded summaries with citations, drill-down to source rows. FastAPI · React · PostgreSQL.

## Topics
`business-intelligence` `decision-support` `kpi-dashboard` `anomaly-detection` `data-quality` `grounded-generation` `fastapi` `react` `typescript` `postgresql` `recharts` `playwright`

## Portfolio description
AI Executive Intelligence Dashboard ingests sales and operations CSVs, grades every row, computes 10 semantically
defined KPIs and lets an executive click from any number to the exact source rows behind it. Anomalies are
detected with a weekday-aware robust z-score, missing warehouse reports are flagged as data gaps rather than
drops, and KPIs reconcile 84/84 against independent control totals. Executive summaries cite fact ids and pass a
grounding checker before a named person can approve them; delivery is an opt-in external write. The demo uses 12
months of synthetic data for a fictional retailer and a deterministic template narrator (no AI key needed).

## LinkedIn project blurb
Built (with AI-assisted development) an executive BI dashboard where every number is traceable: CSV data-quality
checks, a semantic KPI layer, anomaly detection measured against injected ground truth, and summaries that can
only state numbers they cite. FastAPI, PostgreSQL, React/Recharts; 47 backend tests and 8 Playwright end-to-end
tests. All demo data is synthetic.

## Resume bullets (truthful to what is implemented)
- Built a FastAPI + PostgreSQL + React/Recharts BI dashboard that ingests ~50k-row CSVs at ≈10k rows/s with row-level validation, SHA-256 idempotency and lineage from every KPI value to its source rows.
- Implemented a semantic KPI layer and reconciliation against independent control totals (84/84 month×KPI cells), plus a weekday-aware robust z-score detector evaluated against injected ground truth (61.5% precision / 61.5% recall at the default threshold, with a documented threshold sweep).
- Designed grounded executive summaries (fact book, citation-checked narrator, LLM fallback, human approval before any external delivery), covered by 47 pytest tests (95% coverage) and 8 Playwright end-to-end tests in GitHub Actions.

## AI-assisted development
This repository was produced with an AI coding assistant working from a written brief supplied by the owner. The
assistant generated code, tests and documentation; it also ran the test suites, the benchmark script and the
screenshot capture in its build environment and recorded only the results it observed. The owner is responsible for
reviewing the code, understanding the design decisions (see INTERVIEW.md) and running the demo before presenting it.
Nothing in this repository should be read as the owner having independently hand-written every line.
