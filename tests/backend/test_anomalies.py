"""Anomaly scoring, thresholds and data-gap suppression."""
import random
from datetime import date, timedelta

import pytest
from conftest import ops_csv

from app.models import MetricDefinition
from app.services import anomalies
from app.services.pipeline import run_import

START = date(2026, 1, 5)  # a Monday


def series(values):
    return [(START + timedelta(days=i), v) for i, v in enumerate(values)]


def test_flat_noisy_series_without_events_is_quiet():
    rng = random.Random(7)
    vals = [100 + rng.gauss(0, 5) for _ in range(150)]
    assert anomalies.score_series(series(vals), 4.0, "count") == []


def test_spike_and_drop_are_detected_with_direction_and_severity():
    rng = random.Random(1)
    vals = [100 + rng.gauss(0, 5) for _ in range(120)]
    vals[90], vals[100] = 220, 20
    found = {a["date"]: a for a in anomalies.score_series(series(vals), 4.0, "count")}
    assert set(found) == {START + timedelta(days=90), START + timedelta(days=100)}
    assert found[START + timedelta(days=90)]["direction"] == "high"
    assert found[START + timedelta(days=100)]["direction"] == "low"
    assert found[START + timedelta(days=90)]["severity"] == "critical"


def test_weekly_seasonality_is_not_an_anomaly():
    vals = [(200 if (i % 7) in (5, 6) else 100) + (i % 3) for i in range(120)]  # weekends double
    assert anomalies.score_series(series(vals), 4.0, "count") == []


def test_needs_history_before_scoring():
    vals = [100.0] * 30 + [1000.0]
    assert anomalies.score_series(series(vals), 4.0, "count") == []  # only 30 days: noise window not filled


def test_threshold_breach_precedence():
    m = MetricDefinition(warn_low=0.92, crit_low=0.85, warn_high=None, crit_high=None)
    assert anomalies.threshold_breach(m, 0.80) == ("critical", "low", 0.85)
    assert anomalies.threshold_breach(m, 0.90) == ("warning", "low", 0.92)
    assert anomalies.threshold_breach(m, 0.95) is None


@pytest.mark.usefixtures("clean_db")
def test_missing_warehouse_report_creates_data_gap_and_suppresses_anomaly(session, settings):
    rows = []
    d0 = date(2026, 1, 1)
    for i in range(90):
        d = (d0 + timedelta(days=i)).isoformat()
        for wh in ("TOR-1", "VAN-1"):
            if wh == "VAN-1" and i == 80:
                continue  # VAN-1 silent for one day -> company shipments halve
            rows.append(f"{d},{wh},{100 + (i * 7 + len(wh)) % 5},{95},{50},{10},{10},{7.0}")
    run_import(session, settings, kind="operations_daily", filename="g.csv", content=ops_csv(rows))
    from sqlalchemy import select

    from app.models import Alert
    alerts = session.scalars(select(Alert)).all()
    gap = [a for a in alerts if a.kind == "data_gap"]
    assert len(gap) == 1 and gap[0].business_date == d0 + timedelta(days=80) and "VAN-1" in gap[0].message
    assert not [a for a in alerts if a.kind == "anomaly" and a.business_date == d0 + timedelta(days=80)]
