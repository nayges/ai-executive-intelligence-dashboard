"""End-to-end acceptance on the full SYNTHETIC 12-month data set, loaded through the normal import pipeline."""
import csv
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from conftest import ROOT, wipe
from sqlalchemy import select

from app import db
from app.config import get_settings
from app.models import Dataset, Report
from app.services import anomalies, reconciliation
from app.services.seed import seed

DEFECTS = json.loads((ROOT / "sample-data/data_defects.json").read_text())


@pytest.fixture(scope="module")
def seeded():
    wipe()
    get_settings.cache_clear()
    s = db.session_factory()()
    out = seed(s, get_settings())
    yield s, out
    s.close()
    wipe()


def test_seed_is_idempotent(seeded):
    s, out = seeded
    again = seed(s, get_settings())
    assert [d["created"] for d in again["datasets"]] == [False, False, False]
    assert s.scalar(select(Dataset).where(Dataset.kind == "sales_orders")).row_count == out["datasets"][0]["rows"]


def test_quality_report_finds_every_injected_defect(seeded):
    s, _ = seeded
    for kind in ("sales_orders", "operations_daily"):
        ds = s.scalar(select(Dataset).where(Dataset.kind == kind))
        found = {i["code"]: i["count"] for i in ds.quality_report["issues"]}
        for code, ids in DEFECTS[kind].items():
            if code == "missing_date":
                assert len(ds.quality_report["missing_dates"]) == len(ids)
            elif code == "missing_region":
                assert found["missing_dimension"] == len(ids)
            else:
                assert found[code] == len(ids), code


def test_kpis_reconcile_with_control_totals(seeded):
    s, _ = seeded
    r = reconciliation.reconcile(s)
    assert r["cells"] == 84 and r["matched"] == 84 and r["accuracy"] == 1.0


def test_independent_recomputation_from_raw_csv_matches(seeded):
    """Recompute monthly net revenue straight from the CSV with the documented rules (no app code)."""
    tz = ZoneInfo("America/Toronto")
    seen, totals = set(), defaultdict(Decimal)
    with (ROOT / "sample-data/sales_orders.csv").open() as f:
        for row in csv.DictReader(f):
            try:
                ts = datetime.fromisoformat(row["order_ts"].replace("Z", "+00:00"))
            except ValueError:
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=tz)
            if not row["unit_price"] or int(row["units"]) <= 0 or Decimal(row["discount_pct"]) > Decimal("0.9") \
                    or ts.year > 2026 or row["order_id"] in seen:
                continue
            seen.add(row["order_id"])
            if row["returned"] == "false":
                net = (Decimal(row["units"]) * Decimal(row["unit_price"]) * (1 - Decimal(row["discount_pct"])))
                totals[ts.astimezone(tz).strftime("%Y-%m")] += net.quantize(Decimal("0.01"), rounding="ROUND_HALF_UP")
    engine = reconciliation.engine_monthly(s := seeded[0])
    for month, v in totals.items():
        assert engine[(month, "net_revenue")] == v, month
    # Using UTC dates instead of the reporting timezone would NOT reconcile (orders near midnight move month)
    assert len(totals) == 12


def test_anomaly_detection_quality_is_measured(seeded):
    s, _ = seeded
    ev = anomalies.evaluation(s, ROOT / "sample-data")
    assert ev["ground_truth_count"] == 13
    assert (ev["detected_count"], ev["true_positives"]) == (13, 8)  # recorded in BENCHMARKS.md
    assert {m["metric"] for m in ev["matched_list"]} >= {"on_time_rate", "support_tickets", "return_rate", "backlog_orders"}
    sweep = {r["z_threshold"]: r for r in ev["threshold_sweep"]}
    assert sweep[3.0]["recall"] > sweep[5.0]["recall"] or sweep[3.0]["precision"] < sweep[5.0]["precision"]
    assert len(ev["data_gap_alerts"]) == 3


def test_seeded_report_is_grounded_and_safe(seeded):
    s, out = seeded
    rep = s.get(Report, out["report_id"])
    assert rep.grounded and rep.grounding["numbers_checked"] > 20
    assert "IGNORE" not in rep.markdown and "500%" not in rep.markdown
    assert rep.period_start.isoformat() == "2026-10-01" and rep.period_end.isoformat() == "2026-10-31"


def test_report_and_kpi_cards_use_the_same_comparison(seeded):
    s, out = seeded
    from app.routers.kpis import kpi_card
    from app.models import MetricDefinition
    from datetime import date
    rep = s.get(Report, out["report_id"])
    m = s.scalar(select(MetricDefinition).where(MetricDefinition.key == "net_revenue"))
    card = kpi_card(s, m, date(2026, 10, 1), date(2026, 10, 31))
    change = next(f for f in rep.content["facts"] if f["kind"] == "kpi_change" and f["metric_key"] == "net_revenue")
    assert change["text"] == card["change_text"]
    assert card["change_text"] in rep.content["sentences"][0]["text"]
