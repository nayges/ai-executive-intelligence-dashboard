# Architecture

## Components
```mermaid
flowchart TB
  subgraph Browser["Browser (React 19 + Recharts)"]
    P1[Overview / Sales / Operations]
    P2[Alerts · Definitions · Data]
    P3[Reports · Drill-down]
  end
  subgraph API["FastAPI (backend/app)"]
    SEC[Security middleware<br/>API key roles · rate limit · body limit · headers]
    R1[routers/datasets]
    R2[routers/kpis]
    R3[routers/alerts]
    R4[routers/reports]
    R5[routers/system]
    ING[services/ingestion]
    SEM[services/semantic]
    KPI[services/kpi_engine]
    ANO[services/anomalies]
    REC[services/reconciliation]
    NAR[services/narrative]
    RPT[services/reports]
  end
  DB[(PostgreSQL 17<br/>Alembic migrations)]
  LLM[[OpenAI-compatible API<br/>optional]]
  HOOK[[Report webhook<br/>optional, off]]
  CLI[app.cli: migrate · seed · import · reconcile]

  Browser -->|/api JSON| SEC --> R1 & R2 & R3 & R4 & R5
  R1 --> ING --> DB
  ING --> KPI
  KPI --> SEM
  KPI --> DB
  KPI --> ANO --> DB
  R2 --> SEM
  R5 --> REC --> DB
  R4 --> RPT --> NAR
  NAR -.->|timeout, retries, validated| LLM
  RPT -.->|approval + confirm| HOOK
  CLI --> ING & REC
```

## Pipeline
1. **Ingestion** (`services/ingestion.py`): file checks (size ≤ 10 MB, ≤ 200k rows, UTF-8, required headers,
   kind), then row rules. Each row gets an outcome (`accepted`, `warning`, `rejected`) plus reason codes. Accepted
   and warning rows become facts (`sales_facts`, `ops_facts`) linked to a `source_references` row (dataset + line
   number + raw values). Timestamps: ISO with offset or `Z` are converted; naive timestamps are interpreted in the
   reporting time zone (or `--tz`), and the business date is the local date in `REPORTING_TIMEZONE`.
2. **Idempotency**: a file whose SHA-256 was already imported returns the existing dataset (`created: false`);
   `POST /api/reports` replays the earlier report for a repeated `Idempotency-Key`. Order ids already loaded from another file are rejected as duplicates.
3. **KPI engine** (`services/kpi_engine.py`): for each metric definition, `services/semantic.py` returns a
   whitelisted SQL measure (numerator/denominator). Daily observations for the company and every dimension value
   are upserted in one statement per metric (`ON CONFLICT (metric_id, business_date, dimension_value) DO UPDATE`; `__all__` = company total), keeping ids
   stable. Rollups to week/month use ratio-of-sums for ratios and the average of daily values for stocks (backlog).
4. **Detection** (`services/anomalies.py`):
   - expected = median of the same weekday over the previous 6 weeks (≥ 4 points required);
   - scale = max(1.4826 × median |residual| over the previous 56 days (≥ 28), 1% of expected, unit floor);
   - z = (value − expected) / scale; anomaly when |z| ≥ 4 (configurable);
   - threshold alerts from `warn_high` / `warn_low`;
   - `data_gap` alerts when a warehouse is missing for a day; operations anomalies on that day are suppressed.
   Alerts upsert on a fingerprint; a resolved alert reopens if its condition returns.
5. **Reconciliation** (`services/reconciliation.py`): monthly KPI totals vs imported control totals
   (revenue ± half a cent, counts exact); `python -m app.cli reconcile` exits 1 on any mismatch (CI gate).
6. **Narrative** (`services/narrative.py`): a fact book (fact id → value, unit, period, observation ids) is built
   for the period and its comparison period (previous calendar month for a calendar month, otherwise the
   preceding window of equal length). The narrator returns sentences with fact citations; the grounding checker
   extracts every number and date from each sentence and requires each to match a formatted value of a cited
   fact. Ungrounded output is rejected.
7. **Reports** (`services/reports.py`): persisted with narrator, grounding result, facts and citations;
   status `draft → approved → delivered`. Schedule preview computes the next run times in the reporting zone.

## Data model
| Table | Purpose | Key constraints |
|---|---|---|
| `datasets` | One imported file | unique `sha256`; kind check; counts ≥ 0 |
| `source_references` | One raw CSV line | FK dataset (cascade); unique (dataset, line) ; outcome check |
| `sales_facts`, `ops_facts` | Typed facts | unique order id / (date, warehouse); FK source reference; value checks |
| `control_totals` | Independent monthly totals | unique (month, metric) |
| `metric_definitions` | Semantic layer | unique key; unit / direction checks; version |
| `observations` | KPI value per day × dimension value | unique (metric, business_date, dimension_value); FK metric; numerator/denominator kept |
| `alerts` | anomaly / threshold / data_gap | unique fingerprint; kind, severity, status checks |
| `reports` | Grounded summary | status check; JSON facts + citations; approval actor + time |
Datasets and reports use UUID ids; high-volume tables use BIGINT identity ids. Every table carries a UTC
timestamp (`created_at`, `imported_at` or `computed_at`; definitions also `updated_at`). Schema is created by Alembic only; a test
asserts that models and migrations do not drift.

## Trust boundaries
| Boundary | Threat | Control |
|---|---|---|
| Browser / API client → API | unauthorised changes | demo bound to 127.0.0.1; production requires `X-API-Key` (admin or viewer, constant-time compare), viewer is read-only, fails closed without an admin key |
| Uploaded CSV → database | malformed or hostile content, huge files, CSV/formula payloads | size/row limits, strict typed parsing, safe-pattern dimension values, values bound as parameters, raw text shown escaped by React, never executed |
| Semantic layer → SQL | SQL injection through metric definitions | formulas are not editable through the API; measures come from a whitelist in code |
| Fact book → LLM | prompt injection via data values | only numeric facts and fixed labels are sent; dimension values match a safe pattern |
| LLM → report | hallucinated numbers, invalid shape | JSON shape validation + grounding checker; failures fall back to the template and are recorded |
| Report → webhook | unintended external write | off by default; needs approved report + `confirm=true` + configured URL; timeout + bounded retries; `Idempotency-Key` header sent to the receiver |

## Failure paths
| Failure | Behaviour |
|---|---|
| Wrong headers / encoding / empty or oversized file | 422 / 413 with a readable message; no dataset stored |
| Bad rows | stored as `rejected` with reasons, visible in the Data page; import succeeds for the rest |
| Re-upload same file | returns the existing dataset with `created: false`; no double counting |
| Warehouse missing for a day | `data_gap` alert; anomalies on that day suppressed |
| Not enough history | no anomaly scoring (avoids early false positives) |
| Control total mismatch | reconciliation shows the cell as mismatched; CLI exits 1 |
| LLM key missing / timeout / 5xx / ungrounded output | template narrator used; report records the reason |
| Webhook unset / not approved / ungrounded / no confirm | 409 / 400 explaining which gate failed |
| Webhook error | 5xx and network errors retried (3 attempts, timeout each), 4xx not retried; then 409 with the reason; report stays `approved` |
| Database error | API returns 503 `Database error` (no internals leaked); UI shows error states. `/api/health` is a liveness check only and does not probe the database |
