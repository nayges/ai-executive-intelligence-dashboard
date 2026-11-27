"""Report generation, rendering, schedule preview and (opt-in, human-approved) delivery."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Report
from . import kpi_engine
from .narrative import build_facts, check_grounding, llm_narrative, period_label, template_narrative

NARRATOR_LABEL = {
    "template": "Deterministic template narrator (no AI model). Every number comes from the cited facts.",
    "llm": "OpenAI-compatible LLM narrator; output validated by the grounding checker.",
}


class ReportError(ValueError):
    pass


def last_complete_month(session: Session) -> tuple[date | None, date | None]:
    _, hi = kpi_engine.data_range(session, "sales")
    if hi is None:
        return None, None
    if (hi + timedelta(days=1)).day == 1:  # data ends on a month end -> that month is complete
        return hi.replace(day=1), hi
    end = hi.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def compose(session: Session, settings: Settings, start: date, end: date, narrator: str,
            transport: httpx.BaseTransport | None = None) -> dict:
    t0 = time.perf_counter()
    book = build_facts(session, start, end)
    note = NARRATOR_LABEL["template"]
    used = "template"
    sentences = None
    if narrator == "llm":
        if not settings.openai_enabled:
            note = "LLM narrator requested but OPENAI_API_KEY is not set; used the deterministic template narrator."
        else:
            try:
                candidate = llm_narrative(book, settings, transport)
                g = check_grounding(candidate, book["facts"])
                if g["grounded"]:
                    sentences, used, note = candidate, "llm", NARRATOR_LABEL["llm"]
                else:
                    note = (f"LLM output rejected: {len(g['unsupported'])} unsupported number(s); "
                            "used the deterministic template narrator.")
            except RuntimeError as exc:
                note = f"{exc}; used the deterministic template narrator."
    if sentences is None:
        sentences = template_narrative(book)
    grounding = check_grounding(sentences, book["facts"])
    facts = book["facts"]
    content = {"period_label": book["period_label"], "period_start": book["period_start"], "period_end": book["period_end"],
               "previous_start": book["previous_start"], "previous_end": book["previous_end"],
               "sentences": sentences, "facts": facts}
    ms = round((time.perf_counter() - t0) * 1000, 1)
    return {"content": content, "grounding": grounding, "narrator": used, "narrator_note": note, "generation_ms": ms}


def render_markdown(title: str, c: dict, narrator_note: str, grounding: dict) -> str:
    lines = [f"# {title}", "", f"_Period: {c['period_start']} to {c['period_end']} (compared with {c['previous_start']} "
             f"to {c['previous_end']}). Synthetic demo data._", "", f"> {narrator_note}", ""]
    section = None
    for s in c["sentences"]:
        if s["section"] != section:
            section = s["section"]
            lines += [f"## {section}", ""]
        lines.append(f"- {s['text']} [{', '.join(s['citations'])}]")
    lines += ["", "## Sources", "", "| Fact | Label | Value | Drill-down |", "|---|---|---|---|"]
    for f in c["facts"]:
        d = f.get("drilldown")
        link = (f"`/drilldown?metric={d['metric_key']}&start={d['start']}&end={d['end']}&dimension={d['dimension']}`"
                if d else "")
        lines.append(f"| {f['id']} | {f['label']} | {f['text']} | {link} |")
    lines += ["", f"Grounding check: {'PASSED' if grounding['grounded'] else 'FAILED'} "
                  f"({grounding['numbers_checked']} numbers in {grounding['sentences_checked']} sentences)."]
    return "\n".join(lines) + "\n"


def create_report(session: Session, settings: Settings, start: date, end: date, title: str | None,
                  narrator: str = "template", idempotency_key: str | None = None,
                  transport: httpx.BaseTransport | None = None) -> tuple[Report, bool]:
    if idempotency_key:
        existing = session.scalar(select(Report).where(Report.idempotency_key == idempotency_key))
        if existing is not None:
            return existing, False
    if end < start:
        raise ReportError("period_end must be on or after period_start")
    if (end - start).days > 366:
        raise ReportError("Reporting period may not exceed 366 days")
    lo, hi = kpi_engine.data_range(session, "sales")
    if lo is None or end < lo or start > hi:
        raise ReportError("No sales data in the requested period")
    r = compose(session, settings, start, end, narrator, transport)
    title = title or f"Executive summary — {period_label(start, end)}"
    rep = Report(title=title[:200], period_start=start, period_end=end, narrator=r["narrator"],
                 narrator_note=r["narrator_note"], content=r["content"], grounded=r["grounding"]["grounded"],
                 grounding=r["grounding"], generation_ms=r["generation_ms"], idempotency_key=idempotency_key,
                 markdown=render_markdown(title, r["content"], r["narrator_note"], r["grounding"]))
    session.add(rep)
    session.commit()
    return rep, True


# ---------------- schedules -----------------
SCHEDULES = {
    "weekly": {"label": "Weekly executive summary", "when": "Mondays 08:00", "covers": "previous Monday–Sunday"},
    "monthly": {"label": "Monthly executive summary", "when": "1st of the month 08:00", "covers": "previous calendar month"},
}


def next_runs(cadence: str, tz_name: str, now: datetime, count: int = 5) -> list[dict]:
    tz = ZoneInfo(tz_name)
    local = now.astimezone(tz)
    runs: list[dict] = []
    if cadence == "weekly":
        d = local.date() + timedelta(days=(7 - local.weekday()) % 7)
        while len(runs) < count:
            at = datetime(d.year, d.month, d.day, 8, 0, tzinfo=tz)
            if at > local:
                runs.append({"run_at_local": at.isoformat(), "run_at_utc": at.astimezone(timezone.utc).isoformat(),
                             "period_start": (d - timedelta(days=7)).isoformat(), "period_end": (d - timedelta(days=1)).isoformat()})
            d += timedelta(days=7)
    elif cadence == "monthly":
        y, m = local.year, local.month
        while len(runs) < count:
            at = datetime(y, m, 1, 8, 0, tzinfo=tz)
            if at > local:
                end = date(y, m, 1) - timedelta(days=1)
                runs.append({"run_at_local": at.isoformat(), "run_at_utc": at.astimezone(timezone.utc).isoformat(),
                             "period_start": end.replace(day=1).isoformat(), "period_end": end.isoformat()})
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    else:
        raise ReportError("cadence must be 'weekly' or 'monthly'")
    return runs


def latest_period_with_data(session: Session, cadence: str) -> tuple[date | None, date | None]:
    _, hi = kpi_engine.data_range(session, "sales")
    if hi is None:
        return None, None
    if cadence == "monthly":
        return last_complete_month(session)
    end = hi - timedelta(days=(hi.weekday() + 1) % 7)  # last Sunday on/before hi
    return end - timedelta(days=6), end


def schedule_preview(session: Session, settings: Settings, cadence: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    runs = next_runs(cadence, settings.reporting_timezone, now)
    start, end = latest_period_with_data(session, cadence)
    preview = None
    if start:
        r = compose(session, settings, start, end, "template")
        preview = {"period_start": start.isoformat(), "period_end": end.isoformat(), "content": r["content"],
                   "grounding": r["grounding"], "generation_ms": r["generation_ms"], "narrator_note": r["narrator_note"]}
    return {"cadence": cadence, **SCHEDULES[cadence], "timezone": settings.reporting_timezone, "next_runs": runs,
            "preview_note": ("Preview of the most recent complete period that has data (the upcoming runs would "
                             "cover periods with no data yet in this synthetic demo). Nothing is sent."),
            "delivery": delivery_status(settings), "preview": preview}


def delivery_status(settings: Settings) -> dict:
    if not settings.webhook_enabled:
        return {"enabled": False, "detail": "Delivery disabled: REPORT_WEBHOOK_URL is not configured (default)."}
    return {"enabled": True, "detail": "Webhook configured. Each delivery still needs an approved report and confirm=true."}


def deliver(report: Report, settings: Settings, transport: httpx.BaseTransport | None = None) -> dict:
    """External write: POST the approved report to the configured webhook with a timeout and bounded retries."""
    if not settings.webhook_enabled:
        raise ReportError("Delivery is disabled: REPORT_WEBHOOK_URL is not configured")
    if report.status != "approved":
        raise ReportError("Report must be approved by a named person before delivery")
    if not report.grounded:
        raise ReportError("Ungrounded reports cannot be delivered")
    url = settings.report_webhook_url.get_secret_value()  # type: ignore[union-attr]
    payload = {"report_id": report.id, "title": report.title, "period_start": report.period_start.isoformat(),
               "period_end": report.period_end.isoformat(), "approved_by": report.approved_by, "markdown": report.markdown}
    last = None
    with httpx.Client(timeout=settings.webhook_timeout_s, transport=transport) as client:
        for attempt in range(3):
            try:
                r = client.post(url, json=payload, headers={"Idempotency-Key": f"report-{report.id}"})
            except httpx.HTTPError as exc:
                last = type(exc).__name__
                continue
            if r.status_code < 300:
                return {"status_code": r.status_code, "attempts": attempt + 1}
            if r.status_code < 500:  # client errors are not retried
                raise ReportError(f"Webhook rejected the delivery (HTTP {r.status_code})")
            last = f"HTTP {r.status_code}"
    raise ReportError(f"Webhook delivery failed after 3 attempts ({last})")
