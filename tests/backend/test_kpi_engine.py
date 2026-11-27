"""KPI semantics: hand-computed expected values, rollups, dimensions, stable observation ids, reconciliation."""
from datetime import date

import pytest
from conftest import ops_csv, sales_csv
from sqlalchemy import select

from app.models import ALL, MetricDefinition, Observation
from app.services import kpi_engine, reconciliation, semantic
from app.services.pipeline import run_import

pytestmark = pytest.mark.usefixtures("clean_db")


def metric(session, key):
    return session.scalar(select(MetricDefinition).where(MetricDefinition.key == key))


@pytest.fixture
def loaded(session, settings):
    run_import(session, settings, kind="sales_orders", filename="s.csv", content=sales_csv([
        "K-1,2026-05-04T10:00:00-04:00,North,online,apparel,2,10.00,0,false",      # 20.00
        "K-2,2026-05-04T11:00:00-04:00,South,online,apparel,1,30.00,0.1,false",    # 27.00
        "K-3,2026-05-04T12:00:00-04:00,North,retail,apparel,3,5.00,0,true",        # returned
        "K-4,2026-05-05T12:00:00-04:00,North,retail,apparel,1,100.00,0.2,false",   # 80.00
    ]))
    run_import(session, settings, kind="operations_daily", filename="o.csv", content=ops_csv([
        "2026-05-04,TOR-1,100,90,50,10,10,6.0",
        "2026-05-04,VAN-1,100,80,30,10,5,12.0",
        "2026-05-05,TOR-1,200,200,70,0,0,",
    ]))
    return session


def test_daily_values_match_hand_calculation(loaded):
    s = loaded
    def v(key, d, dim=ALL):
        return s.scalar(select(Observation.value).where(Observation.metric_id == metric(s, key).id,
                                                         Observation.business_date == d, Observation.dimension_value == dim))
    d = date(2026, 5, 4)
    assert v("net_revenue", d) == pytest.approx(47.0)
    assert v("orders", d) == 3
    assert v("return_rate", d) == pytest.approx(1 / 3)
    assert v("average_order_value", d) == pytest.approx(23.5)
    assert v("units_sold", d) == 3
    assert v("net_revenue", d, "North") == pytest.approx(20.0)
    assert v("on_time_rate", d) == pytest.approx(170 / 200)
    assert v("on_time_rate", d, "VAN-1") == pytest.approx(0.8)
    assert v("avg_resolution_hours", d) == pytest.approx((6 * 10 + 12 * 5) / 15)  # ticket-weighted
    assert v("backlog_orders", d) == 80


def test_rollups_ratio_of_sums_and_daily_average(loaded):
    s = loaded
    month = kpi_engine.series(s, metric(s, "on_time_rate"), "month")
    assert month[0]["period"] == "2026-05-01" and month[0]["value"] == pytest.approx(370 / 400)  # not mean of ratios
    backlog = kpi_engine.series(s, metric(s, "backlog_orders"), "week")
    assert backlog[0]["value"] == pytest.approx((80 + 70) / 2)  # a stock is averaged, not summed
    rev = kpi_engine.series(s, metric(s, "net_revenue"), "week")
    assert rev[0]["period"] == "2026-05-04" and rev[0]["value"] == pytest.approx(127.0)
    # day without resolution time does not drag the weighted average to zero
    res = kpi_engine.series(s, metric(s, "avg_resolution_hours"), "month")
    assert res[0]["value"] == pytest.approx(8.0)


def test_breakdown_and_dimension_values(loaded):
    s = loaded
    m = metric(s, "net_revenue")
    items = {i["dimension_value"]: i["value"] for i in kpi_engine.breakdown(s, m, date(2026, 5, 1), date(2026, 5, 31))}
    assert items == {"North": pytest.approx(100.0), "South": pytest.approx(27.0)}


def test_observation_ids_are_stable_when_more_data_arrives(loaded, settings):
    s = loaded
    m = metric(s, "net_revenue")
    before = {o.business_date: o.id for o in kpi_engine.daily_series(s, m)}
    run_import(s, settings, kind="sales_orders", filename="late.csv", content=sales_csv([
        "K-9,2026-05-04T20:00:00-04:00,North,online,apparel,1,3.00,0,false"]))
    s.expire_all()
    after = {o.business_date: (o.id, o.value) for o in kpi_engine.daily_series(s, m)}
    assert after[date(2026, 5, 4)] == (before[date(2026, 5, 4)], pytest.approx(50.0))


def test_semantic_layer_rejects_non_whitelisted_measures():
    with pytest.raises(ValueError, match="not whitelisted"):
        semantic.validate_definition({"key": "x", "source": "sales", "numerator": "1; DROP TABLE x", "dimension": "region"})
    with pytest.raises(ValueError, match="dimension"):
        semantic.validate_definition({"key": "x", "source": "sales", "numerator": "orders", "dimension": "warehouse"})


def test_reconciliation_flags_mismatches(loaded, settings):
    s = loaded
    content = b"month,metric_key,value\n2026-05,net_revenue,127.00\n2026-05,orders,5\n2026-05,shipments,400\n"
    run_import(s, settings, kind="control_totals", filename="ct.csv", content=content)
    r = reconciliation.reconcile(s)
    by = {row["metric_key"]: row for row in r["rows"]}
    assert by["net_revenue"]["matched"] and by["shipments"]["matched"]
    assert not by["orders"]["matched"] and by["orders"]["difference"] == -1  # engine 4 vs control 5
    assert r["accuracy"] == pytest.approx(2 / 3)
