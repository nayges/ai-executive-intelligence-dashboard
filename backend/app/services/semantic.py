"""Semantic KPI layer: whitelisted measures (SQL fragments written by developers, never by users) and the loader
for KPI definitions in sample-data/kpi_definitions.json."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MetricDefinition

SOURCES = {
    "sales": {"table": "sales_facts", "dimensions": {"region": "region", "channel": "channel", "category": "category"}},
    "operations": {"table": "ops_facts", "dimensions": {"warehouse": "warehouse"}},
}

MEASURES = {
    "sales": {
        "net_revenue": "SUM(CASE WHEN NOT returned THEN net_amount ELSE 0 END)",
        "orders": "COUNT(*)",
        "kept_orders": "SUM(CASE WHEN NOT returned THEN 1 ELSE 0 END)",
        "returned_orders": "SUM(CASE WHEN returned THEN 1 ELSE 0 END)",
        "units_kept": "SUM(CASE WHEN NOT returned THEN units ELSE 0 END)",
    },
    "operations": {
        "shipments": "SUM(shipments)",
        "on_time_shipments": "SUM(on_time_shipments)",
        "backlog_orders": "SUM(backlog_orders)",
        "support_tickets": "SUM(support_tickets)",
        "resolution_hours_weighted": "SUM(CASE WHEN avg_resolution_hours IS NOT NULL AND tickets_resolved IS NOT NULL "
                                     "THEN avg_resolution_hours * tickets_resolved ELSE 0 END)",
        "tickets_resolved_with_time": "SUM(CASE WHEN avg_resolution_hours IS NOT NULL AND tickets_resolved IS NOT NULL "
                                      "THEN tickets_resolved ELSE 0 END)",
    },
}

# control-total key -> (metric key, which part of the observation to sum)
CONTROL_MAP = {
    "net_revenue": ("net_revenue", "numerator"),
    "orders": ("orders", "numerator"),
    "returned_orders": ("return_rate", "numerator"),
    "units_sold": ("units_sold", "numerator"),
    "shipments": ("shipments", "numerator"),
    "on_time_shipments": ("on_time_rate", "numerator"),
    "support_tickets": ("support_tickets", "numerator"),
}


def validate_definition(d: dict) -> None:
    src = d["source"]
    if src not in MEASURES:
        raise ValueError(f"{d['key']}: unknown source {src}")
    for part in ("numerator", "denominator"):
        if d.get(part) and d[part] not in MEASURES[src]:
            raise ValueError(f"{d['key']}: measure '{d[part]}' is not whitelisted for {src}")
    if d["dimension"] not in SOURCES[src]["dimensions"]:
        raise ValueError(f"{d['key']}: dimension '{d['dimension']}' not available for {src}")


def load_definitions(session: Session, path: Path) -> int:
    data = json.loads(path.read_text())
    n = 0
    for i, d in enumerate(data["metrics"]):
        validate_definition(d)
        m = session.scalar(select(MetricDefinition).where(MetricDefinition.key == d["key"]))
        fields = {k: d.get(k) for k in ("name", "description", "formula", "source", "numerator", "denominator", "unit",
                                         "direction", "dimension", "rollup", "owner", "warn_low", "warn_high",
                                         "crit_low", "crit_high")}
        fields["anomaly_z"] = d.get("anomaly_z", 4.0)
        if m is None:
            session.add(MetricDefinition(key=d["key"], sort_order=i, **fields))
            n += 1
    session.flush()
    return n
