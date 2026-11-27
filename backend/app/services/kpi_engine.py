"""KPI engine: materialises daily Observations from facts with set-based SQL (upsert keeps ids stable so that
report citations and alerts keep pointing at the same observation), and rolls them up to week/month."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import ALL, MetricDefinition, Observation
from .semantic import MEASURES, SOURCES


def _upsert_sql(m: MetricDefinition, by_dimension: bool) -> str:
    src = SOURCES[m.source]
    num = MEASURES[m.source][m.numerator]
    den = MEASURES[m.source][m.denominator] if m.denominator else None
    dim = src["dimensions"][m.dimension] if by_dimension else f"'{ALL}'"
    value = f"({num})::float8 / NULLIF(({den}), 0)::float8" if den else f"({num})::float8"
    return f"""
        INSERT INTO observations (metric_id, business_date, dimension_value, value, numerator, denominator,
                                  source_row_count, computed_at)
        SELECT :metric_id, business_date, {dim}, {value}, ({num}), {f'({den})' if den else 'NULL'}, COUNT(*), now()
        FROM {src['table']}
        GROUP BY business_date{', ' + dim if by_dimension else ''}
        ON CONFLICT (metric_id, business_date, dimension_value) DO UPDATE SET
            value = EXCLUDED.value, numerator = EXCLUDED.numerator, denominator = EXCLUDED.denominator,
            source_row_count = EXCLUDED.source_row_count, computed_at = EXCLUDED.computed_at
    """


def recompute(session: Session, source: str | None = None) -> int:
    """Recompute observations for all metrics (or one source). Returns the number of upserted rows."""
    q = select(MetricDefinition)
    if source:
        q = q.where(MetricDefinition.source == source)
    total = 0
    for m in session.scalars(q):
        for by_dim in (False, True):
            total += session.execute(text(_upsert_sql(m, by_dim)), {"metric_id": m.id}).rowcount or 0
    session.flush()
    return total


def daily_series(session: Session, metric: MetricDefinition, dimension: str = ALL,
                 start: date | None = None, end: date | None = None) -> list[Observation]:
    q = select(Observation).where(Observation.metric_id == metric.id, Observation.dimension_value == dimension)
    if start:
        q = q.where(Observation.business_date >= start)
    if end:
        q = q.where(Observation.business_date <= end)
    return list(session.scalars(q.order_by(Observation.business_date)))


def rollup_value(metric: MetricDefinition, obs: list[Observation]) -> float | None:
    """Aggregate daily observations according to the metric's semantic rollup rule."""
    if not obs:
        return None
    if metric.rollup == "daily_average":
        vals = [o.value for o in obs if o.value is not None]
        return sum(vals) / len(vals) if vals else None
    num = sum(float(o.numerator) for o in obs)
    if metric.denominator:
        den = sum(float(o.denominator or 0) for o in obs)
        return num / den if den else None
    return num


def period_key(d: date, grain: str) -> date:
    if grain == "week":
        return d - timedelta(days=d.weekday())
    if grain == "month":
        return d.replace(day=1)
    return d


def series(session: Session, metric: MetricDefinition, grain: str = "day", dimension: str = ALL,
           start: date | None = None, end: date | None = None) -> list[dict]:
    obs = daily_series(session, metric, dimension, start, end)
    if grain == "day":
        return [{"period": o.business_date.isoformat(), "value": o.value, "observation_id": o.id,
                 "source_row_count": o.source_row_count, "days": 1} for o in obs]
    buckets: dict[date, list[Observation]] = {}
    for o in obs:
        buckets.setdefault(period_key(o.business_date, grain), []).append(o)
    out = []
    for k in sorted(buckets):
        b = buckets[k]
        out.append({"period": k.isoformat(), "value": rollup_value(metric, b), "observation_id": None,
                    "source_row_count": sum(o.source_row_count for o in b), "days": len(b)})
    return out


def dimension_values(session: Session, metric: MetricDefinition) -> list[str]:
    q = select(Observation.dimension_value).where(Observation.metric_id == metric.id,
                                                   Observation.dimension_value != ALL).distinct()
    return sorted(session.scalars(q))


def breakdown(session: Session, metric: MetricDefinition, start: date, end: date) -> list[dict]:
    out = []
    for dv in dimension_values(session, metric):
        obs = daily_series(session, metric, dv, start, end)
        out.append({"dimension_value": dv, "value": rollup_value(metric, obs),
                    "source_row_count": sum(o.source_row_count for o in obs)})
    return out


def data_range(session: Session, source: str) -> tuple[date | None, date | None]:
    table = SOURCES[source]["table"]
    lo, hi = session.execute(text(f"SELECT MIN(business_date), MAX(business_date) FROM {table}")).one()
    return lo, hi
