"""Data freshness per source: age of the newest record vs a per-source SLA."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Dataset

KIND_SOURCE = {"sales_orders": ("sales", "freshness_sla_hours_sales"),
               "operations_daily": ("operations", "freshness_sla_hours_operations")}


def freshness(session: Session, settings: Settings, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    out = []
    for kind, (source, sla_attr) in KIND_SOURCE.items():
        sla = getattr(settings, sla_attr)
        newest, last_import, n = session.execute(
            select(func.max(Dataset.max_record_ts), func.max(Dataset.imported_at), func.count())
            .where(Dataset.kind == kind)).one()
        if newest is None:
            out.append({"source": source, "kind": kind, "status": "no_data", "sla_hours": sla, "datasets": n,
                        "newest_record": None, "last_import": last_import.isoformat() if last_import else None,
                        "lag_hours": None})
            continue
        lag = (now - newest).total_seconds() / 3600
        out.append({"source": source, "kind": kind, "status": "fresh" if lag <= sla else "stale", "sla_hours": sla,
                    "datasets": n, "newest_record": newest.isoformat(),
                    "last_import": last_import.isoformat() if last_import else None, "lag_hours": round(lag, 1)})
    return out
