"""Ingestion -> validation -> KPI engine -> anomaly detection, as one transaction per import."""
from __future__ import annotations

import logging
import time

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Dataset
from . import anomalies, kpi_engine
from .ingestion import import_csv

log = logging.getLogger("dashboard.pipeline")
SOURCE_OF_KIND = {"sales_orders": "sales", "operations_daily": "operations"}


def run_import(session: Session, settings: Settings, *, content: bytes, kind: str, filename: str,
               name: str | None = None, source_timezone: str | None = None) -> tuple[Dataset, bool, dict]:
    started = time.perf_counter()
    ds, created = import_csv(session, content=content, kind=kind, filename=filename, name=name,
                             source_timezone=source_timezone or settings.reporting_timezone,
                             reporting_timezone=settings.reporting_timezone, max_rows=settings.max_upload_rows)
    stats: dict = {"created": created}
    if created and kind in SOURCE_OF_KIND and ds.accepted_count + ds.warning_count > 0:
        src = SOURCE_OF_KIND[kind]
        stats["observations_upserted"] = kpi_engine.recompute(session, src)
        stats["alerts_upserted"] = anomalies.evaluate(session, src)
    session.commit()
    stats["total_ms"] = round((time.perf_counter() - started) * 1000, 1)
    log.info("dataset_imported", extra={"kind": kind, "status": ds.status, "rows": ds.row_count,
                                        "duration_ms": stats["total_ms"]})
    return ds, created, stats
