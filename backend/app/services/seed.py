"""Reproducible demo seed: KPI definitions + the three SYNTHETIC CSV files, imported through the same pipeline
as user uploads (no shortcuts), then one grounded report for the last complete month."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Dataset, Report
from . import semantic
from .pipeline import run_import

FILES = [("sales_orders", "sales_orders.csv", "Sales orders FY25/26 (synthetic)"),
         ("operations_daily", "operations_daily.csv", "Warehouse & support daily ops (synthetic)"),
         ("control_totals", "control_totals.csv", "Finance monthly control totals (synthetic)")]


def sample_dir(settings: Settings) -> Path:
    p = Path(settings.sample_data_dir)
    if not p.is_absolute():
        p = (Path(__file__).resolve().parents[2] / p).resolve()
    return p


def ensure_definitions(session: Session, settings: Settings) -> int:
    n = semantic.load_definitions(session, sample_dir(settings) / "kpi_definitions.json")
    session.commit()
    return n


def seed(session: Session, settings: Settings) -> dict:
    d = sample_dir(settings)
    out: dict = {"definitions_added": ensure_definitions(session, settings), "datasets": []}
    for kind, fname, name in FILES:
        ds, created, stats = run_import(session, settings, content=(d / fname).read_bytes(), kind=kind,
                                        filename=fname, name=name, source_timezone=settings.reporting_timezone)
        out["datasets"].append({"id": ds.id, "kind": kind, "created": created, "rows": ds.row_count,
                                "accepted": ds.accepted_count, "warnings": ds.warning_count,
                                "rejected": ds.rejected_count, **{k: v for k, v in stats.items() if k != "created"}})
    if not session.scalar(select(func.count()).select_from(Report)):
        from .reports import create_report, last_complete_month
        start, end = last_complete_month(session)
        if start:
            r, _ = create_report(session, settings, start, end, title=None, narrator="template", idempotency_key="demo-seed")
            out["report_id"] = r.id
    out["dataset_count"] = session.scalar(select(func.count()).select_from(Dataset))
    return out
