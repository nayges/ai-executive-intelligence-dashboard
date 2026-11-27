# API

Interactive docs: `/docs` (Swagger UI) and `/redoc`; schema at `/openapi.json`. All routes are under `/api`.
In production mode send `X-API-Key` (admin or viewer). Errors are JSON `{"detail": ...}`.

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/api/health` | public | Liveness |
| GET | `/api/meta` | public | Mode, narrator, integrations, labels shown in the UI |
| GET | `/api/freshness` | viewer | Newest record age per source vs SLA |
| GET | `/api/quality/reconciliation` | viewer | Monthly KPI totals vs imported control totals |
| GET | `/api/overview` | viewer | Counts for the executive overview |
| POST | `/api/demo/seed` | demo only | Load the synthetic sample data through the normal pipeline (idempotent) |
| POST | `/api/datasets/import` | admin | Multipart `file`, `kind` (`sales_orders`/`operations_daily`/`control_totals`), optional `name`, `source_timezone` |
| GET | `/api/datasets` · `/api/datasets/{id}` | viewer | Datasets with quality summary and issue counts |
| GET | `/api/datasets/{id}/rows?status=&page=&page_size=` | viewer | Raw rows with outcome and reasons |
| GET | `/api/kpis` | viewer | Definitions + last complete month vs previous month |
| GET | `/api/kpis/{key}/series?grain=day\|week\|month&dimension=&start=&end=` (`dimension` = a dimension value, default `__all__`) | viewer | Time series |
| GET | `/api/kpis/{key}/breakdown?start=&end=` | viewer | Value per dimension member |
| POST | `/api/kpis/{key}/thresholds` | admin | Edit warn/critical thresholds (validated; formulas not editable) |
| GET | `/api/observations/{id}` | viewer | One KPI value with lineage |
| GET | `/api/drilldown?metric=&start=&end=&dimension=&page=&page_size=` | viewer | Source rows behind a KPI value |
| GET | `/api/alerts?kind=&status=&severity=&metric=&start=&end=&limit=` | viewer | Alerts (anomaly, threshold, data_gap) |
| GET | `/api/anomalies` | viewer | Anomalies with expected value, z-score and method |
| GET | `/api/anomalies/evaluation` | viewer | Precision/recall vs synthetic ground truth + threshold sweep |
| POST | `/api/alerts/{id}/acknowledge` | admin | Acknowledge or resolve, with actor |
| POST | `/api/reports` | admin | `{period_start, period_end, narrator?}`; header `Idempotency-Key` optional |
| GET | `/api/reports` · `/api/reports/{id}` · `/api/reports/{id}/markdown` | viewer | Reports |
| POST | `/api/reports/{id}/approve` | admin | `{approved_by}`; only grounded drafts |
| POST | `/api/reports/{id}/deliver` | admin | `{confirm: true}`; EXTERNAL WRITE, needs `REPORT_WEBHOOK_URL` and an approved report |
| GET | `/api/schedules/{weekly\|monthly}/preview` | viewer | Next run times (DST-aware) + dry-run content |

Brief mapping: `POST /datasets/import` → `POST /api/datasets/import`; `GET /kpis` → `GET /api/kpis`;
`GET /anomalies` → `GET /api/anomalies`; `POST /reports` → `POST /api/reports`.

Example:
```bash
curl -F kind=sales_orders -F file=@sample-data/sales_orders.csv http://127.0.0.1:8000/api/datasets/import
curl -X POST -H 'Content-Type: application/json' -H 'Idempotency-Key: oct-2026' \
     -d '{"period_start":"2026-10-01","period_end":"2026-10-31"}' http://127.0.0.1:8000/api/reports
```
