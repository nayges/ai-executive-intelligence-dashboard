"""KPI reconciliation: monthly totals from the KPI engine (observations) vs the latest imported control totals."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ALL, ControlTotal, Dataset, MetricDefinition, Observation
from .semantic import CONTROL_MAP

TOLERANCE = {"currency": Decimal("0.005"), "default": Decimal("0")}


def engine_monthly(session: Session) -> dict[tuple[str, str], Decimal]:
    out: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    metrics = {m.key: m for m in session.scalars(select(MetricDefinition))}
    for ckey, (mkey, part) in CONTROL_MAP.items():
        m = metrics.get(mkey)
        if m is None:
            continue
        for o in session.scalars(select(Observation).where(Observation.metric_id == m.id, Observation.dimension_value == ALL)):
            v = o.numerator if part == "numerator" else (o.denominator or Decimal(0))
            out[(o.business_date.strftime("%Y-%m"), ckey)] += Decimal(v)
    return out


def reconcile(session: Session) -> dict:
    ds = session.scalar(select(Dataset).where(Dataset.kind == "control_totals").order_by(Dataset.imported_at.desc()))
    if ds is None:
        return {"available": False, "detail": "No control totals imported yet", "rows": []}
    metrics = {m.key: m for m in session.scalars(select(MetricDefinition))}
    eng = engine_monthly(session)
    rows = []
    for ct in session.scalars(select(ControlTotal).where(ControlTotal.dataset_id == ds.id)
                              .order_by(ControlTotal.month, ControlTotal.metric_key)):
        month = ct.month.strftime("%Y-%m")
        unit = metrics[CONTROL_MAP[ct.metric_key][0]].unit if CONTROL_MAP[ct.metric_key][0] in metrics else "count"
        tol = TOLERANCE["currency"] if ct.metric_key == "net_revenue" else TOLERANCE["default"]
        engine_v = eng.get((month, ct.metric_key))
        diff = (engine_v - ct.value) if engine_v is not None else None
        rows.append({"month": month, "metric_key": ct.metric_key, "control_value": float(ct.value),
                     "engine_value": float(engine_v) if engine_v is not None else None,
                     "difference": float(diff) if diff is not None else None,
                     "matched": diff is not None and abs(diff) <= tol, "unit": "currency" if ct.metric_key == "net_revenue" else unit,
                     "source_ref_id": ct.source_ref_id})
    matched = sum(1 for r in rows if r["matched"])
    return {"available": True, "control_dataset_id": ds.id, "control_dataset_name": ds.name,
            "cells": len(rows), "matched": matched, "accuracy": matched / len(rows) if rows else None,
            "tolerance": "net revenue ±$0.005 (half a cent); counts exact",
            "method": "SUM of daily company-level observations per calendar month (reporting timezone) vs control file",
            "rows": rows}
