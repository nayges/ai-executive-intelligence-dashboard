"""Reproducible benchmark. Refuses to run unless DATABASE_URL points at a database whose name contains 'bench'
(it wipes that database). Writes docs/benchmark-results.json.

    DATABASE_URL=postgresql+psycopg://.../execdash_bench python scripts/benchmark.py
"""
from __future__ import annotations

import json
import logging
import platform
import statistics
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.cli import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402


def pctl(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, round(p / 100 * len(xs) + 0.5) - 1))  # nearest rank
    return round(xs[k], 1)


def wipe() -> None:
    with db.get_engine().begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    migrate()


def main() -> None:
    st = get_settings()
    if "bench" not in st.database_url.rsplit("/", 1)[-1]:
        sys.exit("refusing: DATABASE_URL database name must contain 'bench'")
    logging.getLogger("dashboard").setLevel(logging.WARNING)
    from app.services import anomalies, reconciliation, reports
    from app.services.freshness import freshness
    from app.services.seed import seed
    results: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
                     "machine": platform.machine(), "note": "Single machine, local PostgreSQL 17; synthetic data."}
    seed_ms, sales_ms = [], []
    for _ in range(3):
        wipe()
        with db.session_factory()() as s:
            t = time.perf_counter()
            out = seed(s, st)
            seed_ms.append((time.perf_counter() - t) * 1000)
            sales_ms.append(out["datasets"][0]["total_ms"])
    results["ingestion"] = {"runs": 3, "seed_total_ms": [round(x) for x in seed_ms],
                            "sales_import_pipeline_ms": sales_ms, "sales_rows": out["datasets"][0]["rows"],
                            "rows_per_second_sales": round(out["datasets"][0]["rows"] / (statistics.median(sales_ms) / 1000))}
    with db.session_factory()() as s:
        gen = []
        for _ in range(30):
            gen.append(reports.compose(s, st, date(2026, 10, 1), date(2026, 10, 31), "template")["generation_ms"])
        results["report_generation_ms"] = {"n": 30, "period": "2026-10 (calendar month)", "p50": pctl(gen, 50),
                                           "p95": pctl(gen, 95), "max": round(max(gen), 1)}
        rec = reconciliation.reconcile(s)
        results["kpi_reconciliation"] = {"cells": rec["cells"], "matched": rec["matched"], "accuracy": rec["accuracy"],
                                         "tolerance": rec["tolerance"]}
        ev = anomalies.evaluation(s, ROOT / "sample-data")
        results["anomaly_detection"] = {k: ev[k] for k in ("ground_truth_count", "detected_count", "true_positives",
                                                           "false_positives", "false_negatives", "precision", "recall",
                                                           "threshold_sweep", "missed_list", "false_positive_list")}
        results["freshness_at_benchmark_time"] = freshness(s, st)
    from app.main import create_app
    endpoints = {
        "GET /api/overview": "/api/overview", "GET /api/kpis": "/api/kpis",
        "GET /api/kpis/net_revenue/series?grain=day": "/api/kpis/net_revenue/series?grain=day",
        "GET /api/kpis/net_revenue/series?grain=month": "/api/kpis/net_revenue/series?grain=month",
        "GET /api/drilldown (1 month, page 1)": "/api/drilldown?metric=net_revenue&start=2026-10-01&end=2026-10-31",
        "GET /api/anomalies": "/api/anomalies", "GET /api/quality/reconciliation": "/api/quality/reconciliation",
    }
    api = {}
    with TestClient(create_app()) as c:
        for name, url in endpoints.items():
            c.get(url)
            xs = []
            for _ in range(40):
                t = time.perf_counter()
                assert c.get(url).status_code == 200
                xs.append((time.perf_counter() - t) * 1000)
            api[name] = {"n": 40, "p50": pctl(xs, 50), "p95": pctl(xs, 95)}
        xs = []
        for i in range(10):
            t = time.perf_counter()
            r = c.post("/api/reports", json={"period_start": "2026-09-01", "period_end": "2026-09-30"},
                       headers={"Idempotency-Key": f"bench-{i}"})
            assert r.status_code == 201
            xs.append((time.perf_counter() - t) * 1000)
        api["POST /api/reports (persisted)"] = {"n": 10, "p50": pctl(xs, 50), "p95": pctl(xs, 95)}
    results["api_latency_ms"] = api
    out_path = ROOT / "docs" / "benchmark-results.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, default=str) + "\n")
    print(json.dumps({k: v for k, v in results.items() if k not in ("anomaly_detection",)}, indent=2, default=str))


if __name__ == "__main__":
    main()
