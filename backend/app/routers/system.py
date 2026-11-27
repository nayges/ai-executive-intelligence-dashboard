from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Alert, Dataset, Report
from ..security import require_admin, require_reader
from ..services import reconciliation
from ..services.freshness import freshness
from ..services.seed import seed

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/meta", summary="Mode, integrations and labels shown in the UI")
def meta(settings: Settings = Depends(get_settings)):
    return {"app_name": settings.app_name, "mode": settings.app_mode, "reporting_timezone": settings.reporting_timezone,
            "narrator": "llm available" if settings.openai_enabled else "template only (no AI model configured)",
            "llm_enabled": settings.openai_enabled, "webhook_enabled": settings.webhook_enabled,
            "auth": "open (demo, localhost only)" if settings.app_mode == "demo" else "API key required",
            "data_label": "Synthetic demo data: Harbor & Pine Outfitters is a fictional company."}


@router.get("/freshness", summary="Newest record age per source vs SLA")
def get_freshness(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                  _: str = Depends(require_reader)):
    return freshness(session, settings)


@router.get("/quality/reconciliation", summary="Monthly KPI totals vs imported control totals")
def get_reconciliation(session: Session = Depends(get_session), _: str = Depends(require_reader)):
    return reconciliation.reconcile(session)


@router.get("/overview", summary="Counts for the executive overview")
def overview(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
             _: str = Depends(require_reader)):
    open_alerts = dict(session.execute(select(Alert.severity, func.count()).where(Alert.status == "open")
                                       .group_by(Alert.severity)).all())
    latest = session.scalar(select(Report).order_by(Report.created_at.desc()))
    rec = reconciliation.reconcile(session)
    return {"datasets": session.scalar(select(func.count()).select_from(Dataset)),
            "rows_rejected": session.scalar(select(func.coalesce(func.sum(Dataset.rejected_count), 0))),
            "rows_total": session.scalar(select(func.coalesce(func.sum(Dataset.row_count), 0))),
            "open_alerts": open_alerts, "freshness": freshness(session, settings),
            "reconciliation": {k: rec.get(k) for k in ("available", "cells", "matched", "accuracy")},
            "latest_report": None if latest is None else {
                "id": latest.id, "title": latest.title, "grounded": latest.grounded, "status": latest.status,
                "headline": latest.content["sentences"][0]["text"] if latest.content.get("sentences") else None,
                "created_at": latest.created_at.isoformat()}}


@router.post("/demo/seed", summary="Demo mode only: load the synthetic sample data through the normal pipeline")
def demo_seed(session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
              _: str = Depends(require_admin)):
    if settings.app_mode != "demo":
        raise HTTPException(403, "Seeding is only available in demo mode")
    return seed(session, settings)
