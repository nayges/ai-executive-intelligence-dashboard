# AI Executive Intelligence Dashboard

Business intelligence and decision support for a leadership team: CSV ingestion with data-quality checks, a
semantic KPI layer, sales and operations dashboards, robust anomaly detection, threshold alerts, **grounded**
executive summaries whose every number is traceable to a computed fact, scheduled-report previews, and
drill-down from any KPI value to the source rows behind it. FastAPI + PostgreSQL + React/Recharts.

> **Demo mode runs without any paid API key.** Executive summaries are written by a *deterministic template
> narrator* (no AI model). An optional OpenAI-compatible narrator exists, but its output must pass the same
> grounding checker or the template is used instead; the UI and every report state which narrator was used.
> All data is **synthetic** and describes a **fictional** company ("Harbor & Pine Outfitters").
> Report delivery (webhook) is an external write and is **disabled by default**.

![Executive overview](screenshots/01-executive-overview.png)

## Contents
[Problem](#problem) · [Solution](#solution) · [Features](#features) · [Architecture](#architecture) ·
[Setup](#setup) · [Demo](#demo) · [API](#api) · [Data provenance](#data-provenance) · [Tests](#tests) ·
[Metrics](#measured-metrics) · [Security](#security) · [Limitations](#limitations) · [Roadmap](#roadmap)

## Problem
Executive dashboards are usually a wall of charts nobody trusts: KPI definitions differ between teams, CSV
exports arrive with duplicates and missing values, a "drop" turns out to be a warehouse that did not report,
and AI-written summaries quote numbers that appear nowhere in the data. Leaders cannot click from a number to
the rows that produced it.

## Solution
1. **Ingestion** treats every CSV row as untrusted: file-level checks (size, encoding, headers), row-level rules
   (types, ranges, safe-pattern dimension values, timestamps with explicit or assumed time zones, duplicates) and a
   per-file quality report. Re-uploading the same file is a no-op (SHA-256); report generation honours `Idempotency-Key`.
2. **Semantic KPI layer**: 10 versioned metric definitions (formula text, unit, direction, thresholds) mapped to
   whitelisted SQL measures — the API can edit thresholds but never formulas.
3. **KPI engine** computes daily observations per company and per dimension with set-based upserts; observation
   ids stay stable as new data arrives, so links from alerts and reports never break.
4. **Anomaly detection**: robust z-score vs the same weekday over the previous 6 weeks, with a MAD-based scale;
   plus static thresholds and *data-gap* alerts that suppress anomalies on days with incomplete coverage.
5. **Grounded summaries**: a fact book is built from observations; the narrator writes sentences that cite fact
   ids; a checker rejects any sentence whose numbers or dates do not appear in a cited fact.
6. **Human in the loop**: reports must be approved, and delivery needs approval + `confirm=true` + a configured
   webhook. Schedule previews are dry runs.

## Features
| Brief requirement | Implementation |
|---|---|
| CSV ingestion | `POST /api/datasets/import` (multipart) + `python -m app.cli import <file> --kind ...`; kinds `sales_orders`, `operations_daily`, `control_totals`; 10 MB limit |
| Data quality checks | Row rules (types, ranges, safe dimension patterns, timestamps, duplicates) + file rules; accepted / warning / rejected per row with reasons; quality report per dataset; raw rows browsable with outcome |
| KPI semantic definitions | `sample-data/kpi_definitions.json` → `metric_definitions` table (formula, unit, direction, grain, thresholds, version); Definitions page |
| Sales and operations dashboards | Overview, Sales and Operations pages (Recharts): KPI cards vs previous calendar month, day/week/month series, breakdown by region/channel/category/warehouse |
| Trend and anomaly detection | Robust z-score (weekday-seasonal median, MAD scale, |z| ≥ 4 default); evaluation vs injected ground truth with a threshold sweep |
| Grounded executive summaries | Fact book + template narrator + grounding checker; optional LLM narrator validated by the same checker with template fallback |
| Alert thresholds | warn_high / warn_low per KPI, editable via API/UI with validation; alerts re-evaluated; acknowledge / resolve with actor |
| Scheduled report preview | `GET /api/schedules/{weekly|monthly}/preview`: next run times (DST-aware, in the reporting time zone; Mondays 08:00 or the 1st at 08:00) + dry-run content; nothing is sent |
| Drill-down to source rows | Any observation / chart point / report citation → `GET /api/drilldown` → paginated source rows with dataset and line number |
| Data model | Dataset, MetricDefinition, Observation, Alert, Report, SourceReference (+ SalesFact, OpsFact, ControlTotal); Alembic migration; FK + unique + check constraints |
| Metrics | KPI reconciliation accuracy, anomaly precision/recall, report generation time, data freshness — see [BENCHMARKS.md](BENCHMARKS.md) |

## Architecture
```mermaid
flowchart LR
  CSV[/CSV upload or CLI<br/>untrusted/] --> V[Validation<br/>file + row rules]
  V -->|accepted / warning rows| F[(Facts + SourceReference)]
  V -->|rejected rows + reasons| Q[Quality report]
  F --> K[KPI engine<br/>semantic definitions]
  K --> O[(Observations)]
  O --> A[Anomaly + threshold +<br/>data-gap detection]
  A --> AL[(Alerts)]
  O --> FB[Fact book]
  AL --> FB
  FB --> N{Narrator}
  N -->|default| T[Template narrator]
  N -.->|optional, needs key| L[OpenAI-compatible LLM]
  T --> G[Grounding checker]
  L --> G
  G --> R[(Report)]
  R -->|human approval + confirm| W[[Webhook, off by default]]
  O --> UI[React dashboard]
  AL --> UI
  R --> UI
  UI -->|drill-down| F
```
Details, trust boundaries and failure paths: [ARCHITECTURE.md](ARCHITECTURE.md).

**Stack:** Python 3.12/3.13, FastAPI 0.115, SQLAlchemy 2.0, Alembic 1.14, PostgreSQL 17, React 19, TypeScript 5.8,
Tailwind 4, Recharts 2.15, Vite 6, Playwright 1.65, pytest 8. Exact pins: `backend/requirements*.txt`,
`frontend/package-lock.json`, `tests/e2e/package-lock.json`.
**n8n (optional in the brief) is not implemented**: no n8n workflow JSON is shipped because none was built and
validated. The delivery webhook accepts any HTTPS endpoint (an n8n Webhook node would work) but this was only
tested against a mocked transport.

## Setup
Prerequisites: Python 3.12+, Node 22+, PostgreSQL 15+ (or Docker).

### Linux / macOS
```bash
git clone https://github.com/nayges/ai-executive-intelligence-dashboard.git
cd ai-executive-intelligence-dashboard
cp .env.example .env                        # edit DATABASE_URL / passwords
createdb execdash                           # or: psql -c "CREATE DATABASE execdash"
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/execdash
python -m app.cli seed                      # migrations + synthetic data through the normal pipeline (≈5 s)
python -m app.cli reconcile                 # exits 1 if any KPI misses its control total
uvicorn app.main:app --host 127.0.0.1 --port 8000
# second terminal
cd frontend && npm ci && API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev    # http://localhost:5320
```

### Windows (PowerShell)
```powershell
git clone https://github.com/nayges/ai-executive-intelligence-dashboard.git
cd ai-executive-intelligence-dashboard
Copy-Item .env.example .env
cd backend
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@localhost:5432/execdash"
python -m app.cli seed
uvicorn app.main:app --host 127.0.0.1 --port 8000
# second terminal
cd frontend; npm ci; $env:API_PROXY_TARGET = "http://127.0.0.1:8000"; npm run dev
```

### Docker Compose
```bash
cp .env.example .env    # set POSTGRES_PASSWORD
docker compose up --build
docker compose exec backend python -m app.cli seed
# UI http://127.0.0.1:8080 · API docs http://127.0.0.1:8000/docs
```
> The compose file was written but **not executed** in the build environment (no Docker available there). The
> commands it wraps were run and tested directly.

### Configuration
All settings are environment variables documented in `.env.example`: `APP_MODE` (`demo`|`production`),
`DATABASE_URL`, `REPORTING_TIMEZONE`, freshness SLAs, `ADMIN_API_KEY`, `VIEWER_API_KEY`, `OPENAI_API_KEY`
(optional), `REPORT_WEBHOOK_URL` (optional, external write).

## Demo
Open the UI and click **Load synthetic demo data** (or run `python -m app.cli seed`). This imports 12 months
(2025-11-01 → 2026-10-31) of synthetic data: 50,190 order rows, 1,107 warehouse-day rows and 84 control totals,
with deliberately injected defects and anomalies. Five-minute script: [docs/DEMO.md](docs/DEMO.md).

| Screen | |
|---|---|
| Operations: injected on-time anomaly | ![](screenshots/03-operations-on-time-anomaly.png) |
| Drill-down to source rows | ![](screenshots/04-drilldown-source-rows.png) |
| Grounded report with citations | ![](screenshots/06-grounded-report-citations.png) |
| Alerts + detection quality | ![](screenshots/05-alerts-detection-quality.png) |
| Data quality report | ![](screenshots/08-data-quality-report.png) |
| KPI reconciliation | ![](screenshots/09-kpi-reconciliation.png) |
| Scheduled report preview | ![](screenshots/07-scheduled-report-preview.png) |
| Dark / mobile | ![](screenshots/11-overview-dark.png) ![](screenshots/12-mobile-overview.png) |

Screenshots were captured by `tests/e2e/screenshots.spec.ts` from the running app (empty DB, then seeded via the UI).

## API
OpenAPI at `/docs` and `/redoc`; full list in [docs/API.md](docs/API.md). Brief routes are under `/api`:

| Method & path | Purpose |
|---|---|
| `POST /api/datasets/import` | Upload a CSV: validate, load facts, recompute KPIs and alerts (idempotent) |
| `GET /api/kpis` | KPI definitions with last complete month vs previous month |
| `GET /api/kpis/{key}/series` · `/breakdown` | Time series and dimension breakdown |
| `GET /api/drilldown` | Source rows behind a KPI value |
| `GET /api/anomalies` · `/api/anomalies/evaluation` | Detected anomalies; precision/recall vs synthetic ground truth |
| `POST /api/reports` | Generate a grounded executive summary (`Idempotency-Key` supported) |
| `POST /api/reports/{id}/approve` · `/deliver` | Human approval; delivery (external write, off by default) |
| `GET /api/schedules/{cadence}/preview` | DST-aware next run times + dry-run content |

## Data provenance
- Generated by `backend/scripts/generate_sample_data.py` (seed 2026, fully deterministic; CI regenerates the
  files and byte-compares them with the committed ones).
- Fictional retailer "Harbor & Pine Outfitters": 4 regions, 3 channels, 4 categories, 3 warehouses (TOR-1, MTL-1, VAN-1).
- Weekly + annual seasonality, mixed timestamp formats (naive local time and explicit offsets), under 1% deliberately defective rows.
- `sample-data/injected_anomalies.json`: 13 ground-truth anomalies (8 events; every KPI an event moves is listed).
- `sample-data/data_defects.json`: every injected defect by order id / row, so the quality report can be checked.
- `sample-data/control_totals.csv`: monthly totals computed independently from the raw CSV by the generator.
- No real customer, employee or business data is used.

## Tests
| Suite | Command | Result (local run, 2026-11-27) |
|---|---|---|
| Backend unit + API + security + migrations + CLI + seeded scenario (pytest, PostgreSQL 17) | `python -m pytest --cov=backend/app` (repo root, `TEST_DATABASE_URL` set) | **47 passed**, coverage **95%** of `backend/app` |
| Frontend lint + type-check + build | `cd frontend && npm run lint && npm run build` | passed |
| End-to-end (Playwright, Chromium) | `cd tests/e2e && npm ci && npx playwright test dashboard.spec.ts` | **8 passed** |

Covered explicitly: reconciliation against control totals (84/84 cells), an independent recomputation from the
raw CSV, timezone tests (business date across a month boundary, DST-aware schedule times), summary grounding
(tampered numbers and unknown citations are rejected; hallucinating LLM output falls back to the template).

## Measured metrics
From `backend/scripts/benchmark.py` on one machine (details, method and limitations in [BENCHMARKS.md](BENCHMARKS.md)):

| Metric | Result |
|---|---|
| KPI reconciliation accuracy | 84 / 84 month×KPI cells = **100%** |
| Anomaly precision / recall (|z| ≥ 4, n = 13 ground-truth points) | **61.5% / 61.5%** (8 TP, 5 FP, 5 FN) |
| Report generation time (n = 30) | p50 **22.9 ms**, p95 **24.9 ms** |
| Sales import pipeline (50,190 rows, 3 runs) | ≈ **10,234 rows/s** |
| Data freshness | **stale** by design: synthetic data ends 2026-10-31 (≈626 h lag vs 36 h SLA at measurement) |

## Security
Details in [SECURITY.md](SECURITY.md): localhost-bound unauthenticated demo; role API keys (admin / viewer) in
production, fail-closed; CSV content treated as untrusted (strict parsing, safe-pattern dimension values, no formulas
executed, values never interpolated into SQL); whitelisted KPI measures; LLM output validated by the grounding
checker; webhook delivery requires approval + confirm and uses timeouts and bounded retries; idempotency;
rate limiting; body-size limit; security headers + CSP; structured logs with an allow-list of fields; gitleaks in CI.

## Limitations
- The default narrator is a template, not AI. The LLM narrator and webhook were tested with mocked HTTP only;
  no API key or real webhook was used.
- Anomaly detection is univariate per KPI at company level; it misses events masked by weekly noise (2 of 8 events
  missed at |z| ≥ 4) and flags days in the late-October seasonal upswing as anomalies (the weekday-median baseline lags a rising trend). Ground truth is synthetic and small (13 points).
- Grounding checks numbers and dates, not the meaning of words: a sentence with correct numbers but a wrong
  causal claim would pass. The template narrator avoids causal claims; an LLM might not.
- Recomputation is synchronous per import (≈5 s for 50k rows); no job queue, no incremental streaming ingestion.
- One reporting time zone per deployment; currency is a single unit (no FX).
- Static API keys (no OIDC/SSO); in-memory rate limiting per process.
- Docker Compose not executed in the build environment. n8n is not implemented.

## Roadmap
Background jobs for large imports · seasonal-trend decomposition (STL) and multivariate detectors · alert
routing with on-call rules · OIDC + row-level permissions per region · connectors (warehouse, Shopify) ·
validated n8n delivery workflow · per-KPI forecast bands.

## Portfolio notes
Description, topics, resume bullets and how AI assistance was used: [docs/PORTFOLIO.md](docs/PORTFOLIO.md).
Interview guide: [docs/INTERVIEW.md](docs/INTERVIEW.md). Case study (fictional): [CASE_STUDY.md](CASE_STUDY.md).

## License
MIT — see [LICENSE](LICENSE).
