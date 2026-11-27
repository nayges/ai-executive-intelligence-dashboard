from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Alert, MetricDefinition
from ..schemas import AcknowledgeIn, AlertOut
from ..security import require_admin, require_reader
from ..services import anomalies
from ..services.seed import sample_dir

router = APIRouter(prefix="/api", tags=["alerts"])


def alert_out(a: Alert) -> dict:
    d = AlertOut.model_validate(a).model_dump(mode="json")
    if a.metric is not None:
        d.update(metric_key=a.metric.key, metric_name=a.metric.name, unit=a.metric.unit)
    return d


def _query(kind, status, severity, metric, start, end, session):
    q = select(Alert)
    if kind:
        q = q.where(Alert.kind == kind)
    if status:
        q = q.where(Alert.status == status)
    if severity:
        q = q.where(Alert.severity == severity)
    if metric:
        q = q.join(MetricDefinition, Alert.metric_id == MetricDefinition.id).where(MetricDefinition.key == metric)
    if start:
        q = q.where(Alert.business_date >= start)
    if end:
        q = q.where(Alert.business_date <= end)
    return q


@router.get("/alerts", summary="Alerts of every kind (anomaly, threshold, data_gap) with filters")
def list_alerts(kind: str | None = Query(None, pattern="^(anomaly|threshold|data_gap)$"),
                status: str | None = Query(None, pattern="^(open|acknowledged|resolved)$"),
                severity: str | None = Query(None, pattern="^(info|warning|critical)$"),
                metric: str | None = None, start: date | None = None, end: date | None = None,
                limit: int = Query(200, ge=1, le=1000), session: Session = Depends(get_session),
                _: str = Depends(require_reader)):
    q = _query(kind, status, severity, metric, start, end, session)
    total = session.scalar(select(func.count()).select_from(q.subquery()))
    rows = session.scalars(q.order_by(Alert.business_date.desc(), Alert.id.desc()).limit(limit)).all()
    counts = dict(session.execute(select(Alert.kind, func.count()).where(Alert.status == "open").group_by(Alert.kind)).all())
    return {"total": total, "open_by_kind": counts, "items": [alert_out(a) for a in rows]}


@router.get("/anomalies", summary="Detected anomalies (robust z-score) with expected values and method")
def list_anomalies(status: str | None = Query(None, pattern="^(open|acknowledged|resolved)$"),
                   metric: str | None = None, start: date | None = None, end: date | None = None,
                   session: Session = Depends(get_session), _: str = Depends(require_reader)):
    q = _query("anomaly", status, None, metric, start, end, session)
    rows = session.scalars(q.order_by(Alert.business_date.desc())).all()
    return {"method": anomalies.METHOD, "items": [alert_out(a) for a in rows]}


@router.get("/anomalies/evaluation", summary="Precision/recall vs the SYNTHETIC injected ground truth + threshold sweep")
def anomaly_evaluation(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                       _: str = Depends(require_reader)):
    return anomalies.evaluation(session, sample_dir(settings))


@router.post("/alerts/{alert_id}/acknowledge", summary="Acknowledge (or resolve) an alert; records who did it")
def acknowledge(alert_id: int, body: AcknowledgeIn, session: Session = Depends(get_session),
                _: str = Depends(require_admin)):
    a = session.get(Alert, alert_id)
    if a is None:
        raise HTTPException(404, "Alert not found")
    if a.status == "resolved":
        raise HTTPException(409, "Alert is already resolved")
    a.status = "resolved" if body.resolve else "acknowledged"
    a.acknowledged_by = body.acknowledged_by.strip()
    a.acknowledged_at = datetime.now(timezone.utc)
    session.commit()
    return alert_out(a)
