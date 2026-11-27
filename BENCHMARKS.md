# Benchmarks and measured metrics

All numbers below come from `backend/scripts/benchmark.py` (raw output: [`docs/benchmark-results.json`](docs/benchmark-results.json),
generated 2026-11-27 00:39 America/Toronto) and from the test suites. Nothing here is estimated or extrapolated.

**Environment:** one Linux x86_64 VM, Python 3.13.5, PostgreSQL 17 on the same host, synthetic data only.
API latencies are measured in-process with FastAPI's `TestClient` (no network hop, no TLS, no browser), so they
are a lower bound for a real deployment. Percentiles use the nearest-rank method.

Reproduce:
```bash
createdb execdash_bench    # the script wipes this database and refuses names without "bench"
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/execdash_bench backend/.venv/bin/python backend/scripts/benchmark.py
```

## 1. KPI reconciliation accuracy
| Method | Sample | Result |
|---|---|---|
| Monthly KPI totals computed by the app vs `control_totals.csv` (computed by the generator from the valid orders it created, before defects were injected — no app code involved). Tolerance: net revenue ± $0.005, counts exact | 84 cells (12 months × 7 additive KPIs) | **84 / 84 matched (100%)** |

A second test (`test_independent_recomputation_from_raw_csv_matches`) recomputes monthly totals directly from the
raw CSV in the test code (all 12 months of net revenue, without app code) and compares with the engine. **Limitation:** both checks share the definition of which
rows are valid; they prove the arithmetic and pipeline, not that the definitions are the right business choice.

## 2. Anomaly detection precision / recall
Method: company-level daily series; a detection counts as a true positive when (metric, date) matches the
synthetic ground truth in `sample-data/injected_anomalies.json`; ±0 days tolerance. Default |z| ≥ 4.

| Threshold | Detected | Precision | Recall |
|---|---|---|---|
| \|z\| ≥ 3.0 | 37 | 32.4% | 92.3% |
| \|z\| ≥ 3.5 | 25 | 48.0% | 92.3% |
| **\|z\| ≥ 4.0 (default)** | **13** | **61.5%** (8/13) | **61.5%** (8/13) |
| \|z\| ≥ 4.5 | 10 | 80.0% | 61.5% |
| \|z\| ≥ 5.0 | 8 | 100% | 61.5% |
| \|z\| ≥ 6.0 | 8 | 100% | 61.5% |
(The sweep is served live by `GET /api/anomalies/evaluation` and shown on the Alerts page.)

Missed at |z| ≥ 4: net_revenue and units_sold on 2026-01-20 (bulk partner orders: average order value was
caught, the totals were within weekday noise); orders, units_sold and net_revenue on 2026-03-17 (outage on a
Tuesday was not deep enough vs noise). False positives: orders 2026-05-24; net_revenue 2026-10-23; orders and
units_sold 2026-10-25; orders 2026-10-29 — the last four fall in the generator's seasonal upswing from mid-October toward the November peak, which a
weekday-median baseline lags behind.

Three `data_gap` alerts (VAN-1 on 2026-02-09 and 02-10, MTL-1 on 2026-06-30) suppressed what would otherwise have
been false operations anomalies.

**Limitations:** 13 ground-truth points from 8 events is a tiny sample (one point ≈ 7.7 percentage points). The
data and the detector were built by the same author, so these numbers are optimistic for real data. The default
threshold was chosen from the sweep on this same data (no hold-out set).

## 3. Report generation time
| Method | Sample | p50 | p95 | max |
|---|---|---|---|---|
| `build_report` for October 2026 (fact book + template narrator + grounding check), timed with `perf_counter` | 30 runs | **22.9 ms** | **24.9 ms** | 27.0 ms |
| `POST /api/reports` incl. persistence (in-process HTTP) | 10 runs | 33.4 ms | 78.8 ms | — |
The LLM narrator was not benchmarked (no API key used); its latency would dominate.

## 4. Ingestion
| Method | Sample | Result |
|---|---|---|
| Full seed (3 files through the normal pipeline incl. KPI recompute + detection) | 3 runs | 5,318 / 5,118 / 5,646 ms |
| Sales import pipeline (50,190 rows) | 3 runs | 4,904 / 4,763 / 5,273 ms ≈ **10,234 rows/s** (median run) |

## 5. Data freshness
| Source | SLA | Newest record | Lag at measurement | Status |
|---|---|---|---|---|
| sales | 36 h | 2026-10-31 23:54 (America/Toronto) | 625.8 h | **stale** |
| operations | 48 h | 2026-11-01 00:00 (America/Toronto; end of 2026-10-31) | 625.7 h | **stale** |
Stale is the correct answer: the synthetic year ends 2026-10-31. The UI shows this banner rather than hiding it.

## 6. API latency (in-process, seeded database)
| Endpoint | n | p50 ms | p95 ms |
|---|---|---|---|
| `GET /api/overview` | 40 | 39.5 | 49.8 |
| `GET /api/kpis` | 40 | 65.3 | 106.4 |
| `GET /api/kpis/net_revenue/series?grain=day` | 40 | 11.8 | 22.1 |
| `GET /api/kpis/net_revenue/series?grain=month` | 40 | 8.2 | 9.7 |
| `GET /api/drilldown` (1 month, page 1) | 40 | 8.1 | 9.3 |
| `GET /api/anomalies` | 40 | 3.5 | 4.3 |
| `GET /api/quality/reconciliation` | 40 | 41.1 | 74.4 |

## 7. Data quality (seeded scenario)
| File | Rows | Accepted | Warnings | Rejected |
|---|---|---|---|---|
| sales_orders.csv | 50,190 | 49,848 | 239 | 103 |
| operations_daily.csv | 1,107 | 1,072 | 20 | 15 |
`test_quality_report_finds_every_injected_defect` asserts that every defect listed in `data_defects.json` is flagged
with the expected rule.

## 8. Test results (2026-11-27)
- `python -m pytest --cov=backend/app`: **47 passed**, coverage **95%** (1,835 statements, 90 missed).
- `npx playwright test dashboard.spec.ts`: **8 passed** (Chromium, ≈32 s).
- `npm run lint && npm run build`: passed.
