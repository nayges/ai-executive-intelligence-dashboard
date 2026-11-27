from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Report
from ..schemas import ApproveIn, DeliverIn, ReportCreate, ReportOut, ReportSummary
from ..security import require_admin, require_reader
from ..services import reports as svc

router = APIRouter(prefix="/api", tags=["reports"])


def _get(session: Session, report_id: str) -> Report:
    r = session.get(Report, report_id)
    if r is None:
        raise HTTPException(404, "Report not found")
    return r


@router.post("/reports", response_model=ReportOut, status_code=201,
             summary="Generate a grounded executive summary for a period (Idempotency-Key supported)")
def create_report(body: ReportCreate, idempotency_key: str | None = Header(default=None, max_length=128),
                  session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                  _: str = Depends(require_admin)):
    try:
        rep, _created = svc.create_report(session, settings, body.period_start, body.period_end, body.title,
                                          body.narrator, idempotency_key)
    except svc.ReportError as exc:
        raise HTTPException(422, str(exc)) from exc
    return rep


@router.get("/reports", response_model=list[ReportSummary])
def list_reports(session: Session = Depends(get_session), _: str = Depends(require_reader)):
    return session.scalars(select(Report).order_by(Report.created_at.desc())).all()


@router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: str, session: Session = Depends(get_session), _: str = Depends(require_reader)):
    return _get(session, report_id)


@router.get("/reports/{report_id}/markdown", response_class=PlainTextResponse)
def report_markdown(report_id: str, session: Session = Depends(get_session), _: str = Depends(require_reader)):
    r = _get(session, report_id)
    return PlainTextResponse(r.markdown, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="report-{r.id}.md"'})


@router.post("/reports/{report_id}/approve", response_model=ReportOut, summary="Human approval (required before delivery)")
def approve(report_id: str, body: ApproveIn, session: Session = Depends(get_session), _: str = Depends(require_admin)):
    r = _get(session, report_id)
    if not r.grounded:
        raise HTTPException(409, "Ungrounded reports cannot be approved")
    if r.status != "draft":
        raise HTTPException(409, f"Report is already {r.status}")
    r.status, r.approved_by, r.approved_at = "approved", body.approved_by.strip(), datetime.now(timezone.utc)
    session.commit()
    return r


@router.post("/reports/{report_id}/deliver", response_model=ReportOut,
             summary="EXTERNAL WRITE: send an approved report to the configured webhook (disabled by default)")
def deliver(report_id: str, body: DeliverIn, session: Session = Depends(get_session),
            settings: Settings = Depends(get_settings), _: str = Depends(require_admin)):
    r = _get(session, report_id)
    if not body.confirm:
        raise HTTPException(400, "Delivery is an external write: resend with confirm=true")
    if r.status == "delivered":
        return r  # idempotent
    try:
        svc.deliver(r, settings)
    except svc.ReportError as exc:
        raise HTTPException(409, str(exc)) from exc
    r.status, r.delivered_at = "delivered", datetime.now(timezone.utc)
    session.commit()
    return r


@router.get("/schedules/{cadence}/preview", summary="Next run times (DST-aware) and a dry-run preview; nothing is sent")
def schedule_preview(cadence: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                     _: str = Depends(require_reader)):
    if cadence not in svc.SCHEDULES:
        raise HTTPException(404, "Unknown schedule (use weekly or monthly)")
    return svc.schedule_preview(session, settings, cadence)
