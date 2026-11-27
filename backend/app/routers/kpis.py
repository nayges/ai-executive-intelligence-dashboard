from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import ALL, MetricDefinition, Observation
from ..schemas import MetricOut, ThresholdUpdate
from ..security import require_admin, require_reader
from ..services import anomalies, kpi_engine
from ..services.anomalies import threshold_breach
from ..services.formatting import change_value, fmt_change, fmt_value
from ..services.reports import last_complete_month
from ..services.semantic import SOURCES

router = APIRouter(prefix="/api", tags=["kpis"])


def get_metric(session: Session, key: str) -> MetricDefinition:
    m = session.scalar(select(MetricDefinition).where(MetricDefinition.key == key))
    if m is None:
        raise HTTPException(404, f"Unknown KPI '{key}'")
    return m


def kpi_card(session: Session, m: MetricDefinition, start: date | None, end: date | None) -> dict:
    card = {"definition": MetricOut.model_validate(m).model_dump(mode="json"), "period_start": None, "period_end": None,
            "value": None, "previous": None, "change": None, "change_text": None, "value_text": None, "status": "no_data",
            "sparkline": []}
    if start is None:
        return card
    pend = start - timedelta(days=1)
    pstart = pend.replace(day=1)
    cur = kpi_engine.rollup_value(m, kpi_engine.daily_series(session, m, ALL, start, end))
    prev = kpi_engine.rollup_value(m, kpi_engine.daily_series(session, m, ALL, pstart, pend))
    status = "ok"
    if cur is None:
        status = "no_data"
    else:
        br = threshold_breach(m, cur)
        status = br[0] if br else "ok"
    spark = kpi_engine.series(session, m, "month", ALL, None, end)[-12:]
    card.update({"period_start": start.isoformat(), "period_end": end.isoformat(), "value": cur, "previous": prev,
                 "value_text": fmt_value(cur, m.unit), "previous_text": fmt_value(prev, m.unit),
                 "change": change_value(cur, prev, m.unit), "change_text": fmt_change(cur, prev, m.unit),
                 "status": status, "sparkline": [{"period": p["period"], "value": p["value"]} for p in spark]})
    return card


@router.get("/kpis", summary="All KPI definitions with the last complete month vs the previous month")
def list_kpis(session: Session = Depends(get_session), _: str = Depends(require_reader)):
    start, end = last_complete_month(session)
    metrics = session.scalars(select(MetricDefinition).order_by(MetricDefinition.sort_order)).all()
    return {"period_start": start, "period_end": end, "kpis": [kpi_card(session, m, start, end) for m in metrics]}


@router.get("/kpis/{key}/series", summary="KPI time series (day/week/month) for the company or one dimension value")
def kpi_series(key: str, grain: str = Query("day", pattern="^(day|week|month)$"), dimension: str = ALL,
               start: date | None = None, end: date | None = None,
               session: Session = Depends(get_session), _: str = Depends(require_reader)):
    m = get_metric(session, key)
    points = kpi_engine.series(session, m, grain, dimension, start, end)
    alerts = []
    if grain == "day":
        from ..models import Alert
        q = select(Alert).where(Alert.metric_id == m.id, Alert.dimension_value == dimension)
        alerts = [{"id": a.id, "date": a.business_date.isoformat(), "kind": a.kind, "severity": a.severity,
                   "z_score": a.z_score, "status": a.status} for a in session.scalars(q)]
    return {"metric": MetricOut.model_validate(m).model_dump(mode="json"), "grain": grain, "dimension": dimension,
            "dimension_values": kpi_engine.dimension_values(session, m), "points": points, "alerts": alerts}


@router.get("/kpis/{key}/breakdown", summary="KPI by dimension value for a period")
def kpi_breakdown(key: str, start: date, end: date, session: Session = Depends(get_session),
                  _: str = Depends(require_reader)):
    m = get_metric(session, key)
    if end < start:
        raise HTTPException(422, "end must be on or after start")
    return {"metric_key": m.key, "dimension": m.dimension, "unit": m.unit, "start": start, "end": end,
            "items": kpi_engine.breakdown(session, m, start, end)}


@router.post("/kpis/{key}/thresholds", response_model=MetricOut,
             summary="Edit alert thresholds (formulas are not editable through the API); re-evaluates alerts")
def update_thresholds(key: str, body: ThresholdUpdate, session: Session = Depends(get_session),
                      _: str = Depends(require_admin)):
    m = get_metric(session, key)
    for lo, hi in (("warn_low", "warn_high"), ("crit_low", "crit_high")):
        a, b = getattr(body, lo), getattr(body, hi)
        if a is not None and b is not None and a >= b:
            raise HTTPException(422, f"{lo} must be below {hi}")
    if body.crit_low is not None and body.warn_low is not None and body.crit_low > body.warn_low:
        raise HTTPException(422, "crit_low must be at or below warn_low")
    if body.crit_high is not None and body.warn_high is not None and body.crit_high < body.warn_high:
        raise HTTPException(422, "crit_high must be at or above warn_high")
    for f in ("warn_low", "warn_high", "crit_low", "crit_high", "anomaly_z"):
        setattr(m, f, getattr(body, f))
    m.version += 1
    session.flush()
    anomalies.evaluate(session, m.source)
    session.commit()
    return m


@router.get("/observations/{observation_id}", summary="One computed KPI value with its lineage")
def get_observation(observation_id: int, session: Session = Depends(get_session), _: str = Depends(require_reader)):
    o = session.get(Observation, observation_id)
    if o is None:
        raise HTTPException(404, "Observation not found")
    return {"id": o.id, "metric_key": o.metric.key, "business_date": o.business_date, "dimension_value": o.dimension_value,
            "value": o.value, "numerator": float(o.numerator), "denominator": float(o.denominator) if o.denominator is not None else None,
            "source_row_count": o.source_row_count, "computed_at": o.computed_at}


SALES_COLS = "f.order_id, f.order_ts_utc, f.business_date, f.region, f.channel, f.category, f.units, f.unit_price, " \
             "f.discount_pct, f.net_amount, f.returned"
OPS_COLS = "f.business_date, f.warehouse, f.shipments, f.on_time_shipments, f.backlog_orders, f.support_tickets, " \
           "f.tickets_resolved, f.avg_resolution_hours"


@router.get("/drilldown", summary="Source rows behind a KPI value (metric, date range, optional dimension value)")
def drilldown(metric: str, start: date, end: date, dimension: str = ALL, page: int = Query(1, ge=1),
              page_size: int = Query(50, ge=1, le=200), session: Session = Depends(get_session),
              _: str = Depends(require_reader)):
    m = get_metric(session, metric)
    if end < start or (end - start).days > 400:
        raise HTTPException(422, "Invalid date range")
    src = SOURCES[m.source]
    dim_col = src["dimensions"][m.dimension]
    where = "f.business_date BETWEEN :start AND :end"
    params: dict = {"start": start, "end": end, "limit": page_size, "offset": (page - 1) * page_size}
    if dimension != ALL:
        where += f" AND f.{dim_col} = :dim"
        params["dim"] = dimension
    cols = SALES_COLS if m.source == "sales" else OPS_COLS
    total = session.execute(text(f"SELECT COUNT(*) FROM {src['table']} f WHERE {where}"), params).scalar_one()
    rows = session.execute(text(
        f"SELECT {cols}, s.id AS source_ref_id, s.row_number, s.status, s.issues, s.raw, d.name AS dataset_name, "
        f"d.id AS dataset_id FROM {src['table']} f JOIN source_references s ON s.id = f.source_ref_id "
        f"JOIN datasets d ON d.id = f.dataset_id WHERE {where} ORDER BY f.business_date, s.row_number "
        f"LIMIT :limit OFFSET :offset"), params).mappings().all()
    obs = kpi_engine.daily_series(session, m, dimension, start, end)
    value = kpi_engine.rollup_value(m, obs)
    out_rows = []
    for r in rows:
        d = dict(r)
        for k, v in list(d.items()):
            if hasattr(v, "isoformat"):
                d[k] = v.isoformat()
            elif v.__class__.__name__ == "Decimal":
                d[k] = float(v)
        out_rows.append(d)
    return {"metric": MetricOut.model_validate(m).model_dump(mode="json"), "start": start, "end": end,
            "dimension": dimension, "value": value, "value_text": fmt_value(value, m.unit),
            "observations": [{"id": o.id, "date": o.business_date.isoformat(), "value": o.value,
                              "source_row_count": o.source_row_count} for o in obs][:400],
            "source_row_total": total, "page": page, "page_size": page_size, "rows": out_rows,
            "note": "Only accepted/warning rows feed KPIs. Rejected rows are listed on the Data quality page."}

