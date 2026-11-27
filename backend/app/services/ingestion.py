"""CSV ingestion and data-quality validation.

Every CSV row is treated as UNTRUSTED input: it is stored verbatim (SourceReference.raw) for drill-down, validated
field by field, and only rows that pass become facts. Free-text dimension values are restricted to a safe pattern
so that injected text (e.g. "ignore previous instructions...") can never reach dashboards or the narrator.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from ..models import ControlTotal, Dataset, OpsFact, SalesFact, SourceReference

REQUIRED_COLUMNS = {
    "sales_orders": ["order_id", "order_ts", "region", "channel", "category", "units", "unit_price", "discount_pct", "returned"],
    "operations_daily": ["date", "warehouse", "shipments", "on_time_shipments", "backlog_orders", "support_tickets",
                         "tickets_resolved", "avg_resolution_hours"],
    "control_totals": ["month", "metric_key", "value"],
}
CONTROL_KEYS = {"net_revenue", "orders", "returned_orders", "units_sold", "shipments", "on_time_shipments", "support_tickets"}
DIMENSION_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 &/_-]{0,29}$")
ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
NAIVE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M")
CENT = Decimal("0.01")

# issue code -> (severity, human description)
ISSUE_CATALOG = {
    "missing_order_id": ("reject", "order_id is empty or contains illegal characters"),
    "duplicate_order_id": ("reject", "order_id already seen in this file or loaded earlier"),
    "missing_timestamp": ("reject", "order_ts is empty"),
    "unparseable_timestamp": ("reject", "order_ts is not an ISO-8601 timestamp"),
    "future_timestamp": ("reject", "order_ts is more than 24 h in the future"),
    "naive_timestamp": ("warning", "order_ts has no UTC offset; interpreted in the dataset's source timezone"),
    "missing_dimension": ("warning", "a dimension (region/channel/category/warehouse) is empty; set to 'Unknown'"),
    "invalid_dimension_value": ("warning", "a dimension value failed the safe-text pattern (possible injected text); set to 'Unknown'"),
    "missing_units": ("reject", "units is empty"),
    "invalid_units": ("reject", "units is not a positive integer"),
    "negative_units": ("reject", "units is zero or negative"),
    "missing_unit_price": ("reject", "unit_price is empty, revenue cannot be computed"),
    "invalid_unit_price": ("reject", "unit_price is not a number between 0 and 100000"),
    "discount_out_of_range": ("reject", "discount_pct must be between 0 and 0.9"),
    "missing_discount": ("warning", "discount_pct is empty; assumed 0"),
    "invalid_returned": ("reject", "returned must be true/false"),
    "missing_date": ("reject", "date is empty or not YYYY-MM-DD"),
    "future_date": ("reject", "date is in the future"),
    "missing_warehouse": ("reject", "warehouse is empty or invalid"),
    "missing_shipments": ("reject", "shipments is empty"),
    "invalid_count": ("reject", "a count column is empty, negative or not an integer"),
    "on_time_exceeds_shipments": ("reject", "on_time_shipments is greater than shipments"),
    "duplicate_date_warehouse": ("reject", "this warehouse already has a row for this date"),
    "missing_avg_resolution_hours": ("warning", "avg_resolution_hours is empty; row excluded from resolution-time KPI only"),
    "invalid_avg_resolution_hours": ("reject", "avg_resolution_hours is not a number between 0 and 1000"),
    "invalid_month": ("reject", "month must be YYYY-MM"),
    "unknown_metric_key": ("reject", "metric_key is not a known control-total key"),
    "invalid_value": ("reject", "value is not a number"),
    "duplicate_control_total": ("reject", "month/metric_key already present in this file"),
}


class IngestionError(ValueError):
    """File-level problem (bad header, too large, not UTF-8): nothing is imported."""


@dataclass
class RowResult:
    status: str
    issues: list[dict] = field(default_factory=list)
    fact: dict | None = None

    def add(self, code: str, column: str | None = None) -> None:
        sev = ISSUE_CATALOG[code][0]
        self.issues.append({"code": code, "column": column, "severity": sev})
        if sev == "reject":
            self.status = "rejected"
        elif self.status == "accepted":
            self.status = "warning"


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_timestamp(value: str, source_tz: ZoneInfo) -> tuple[datetime | None, bool]:
    """Return (aware UTC datetime, was_naive). None when unparseable."""
    v = value.strip()
    if not v:
        return None, False
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        dt = None
        for fmt in NAIVE_FORMATS:
            try:
                dt = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return None, False
    if len(v) < 16:  # a bare date is not a timestamp
        return None, False
    if dt.tzinfo is None:
        return dt.replace(tzinfo=source_tz).astimezone(timezone.utc), True
    return dt.astimezone(timezone.utc), False


def _dimension(raw: dict, col: str, r: RowResult) -> str:
    v = (raw.get(col) or "").strip()
    if not v:
        r.add("missing_dimension", col)
        return "Unknown"
    if not DIMENSION_RE.match(v):
        r.add("invalid_dimension_value", col)
        return "Unknown"
    return v


def _int(v: str | None) -> int | None:
    v = (v or "").strip()
    if not re.fullmatch(r"-?\d{1,9}", v):
        return None
    return int(v)


def _dec(v: str | None) -> Decimal | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        d = Decimal(v)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def validate_sales(raw: dict, ctx: dict) -> RowResult:
    r = RowResult("accepted")
    oid = (raw.get("order_id") or "").strip()
    if not ORDER_ID_RE.match(oid):
        r.add("missing_order_id", "order_id")
    elif oid in ctx["seen"] or oid in ctx["existing"]:
        r.add("duplicate_order_id", "order_id")
    ts_raw = raw.get("order_ts") or ""
    ts, naive = parse_timestamp(ts_raw, ctx["source_tz"])
    if not ts_raw.strip():
        r.add("missing_timestamp", "order_ts")
    elif ts is None:
        r.add("unparseable_timestamp", "order_ts")
    elif ts > ctx["now"] + timedelta(hours=24):
        r.add("future_timestamp", "order_ts")
    elif naive:
        r.add("naive_timestamp", "order_ts")
    region, channel, category = (_dimension(raw, c, r) for c in ("region", "channel", "category"))
    units_raw = (raw.get("units") or "").strip()
    units = _int(units_raw)
    if not units_raw:
        r.add("missing_units", "units")
    elif units is None:
        r.add("invalid_units", "units")
    elif units <= 0:
        r.add("negative_units", "units")
    price_raw = (raw.get("unit_price") or "").strip()
    price = _dec(price_raw)
    if not price_raw:
        r.add("missing_unit_price", "unit_price")
    elif price is None or price < 0 or price > 100000:
        r.add("invalid_unit_price", "unit_price")
    disc_raw = (raw.get("discount_pct") or "").strip()
    disc = _dec(disc_raw) if disc_raw else Decimal(0)
    if not disc_raw:
        r.add("missing_discount", "discount_pct")
    elif disc is None or disc < 0 or disc > Decimal("0.9"):
        r.add("discount_out_of_range", "discount_pct")
    ret_raw = (raw.get("returned") or "").strip().lower()
    returned = {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False}.get(ret_raw)
    if returned is None:
        r.add("invalid_returned", "returned")
    if r.status != "rejected":
        ctx["seen"].add(oid)
        local_date = ts.astimezone(ctx["reporting_tz"]).date()
        r.fact = {"order_id": oid, "order_ts_utc": ts, "business_date": local_date, "region": region, "channel": channel,
                  "category": category, "units": units, "unit_price": price, "discount_pct": disc, "returned": returned,
                  "net_amount": money(Decimal(units) * price * (Decimal(1) - disc))}
        ctx["ts_formats"]["naive" if naive else ("utc" if ts_raw.strip().endswith("Z") else "offset")] += 1
    return r


def validate_ops(raw: dict, ctx: dict) -> RowResult:
    r = RowResult("accepted")
    try:
        d = date.fromisoformat((raw.get("date") or "").strip())
    except ValueError:
        d = None
        r.add("missing_date", "date")
    if d and d > ctx["today"] + timedelta(days=1):
        r.add("future_date", "date")
    wh = (raw.get("warehouse") or "").strip()
    if not DIMENSION_RE.match(wh):
        r.add("missing_warehouse", "warehouse")
    counts = {}
    for col in ("shipments", "on_time_shipments", "backlog_orders", "support_tickets"):
        raw_v = (raw.get(col) or "").strip()
        v = _int(raw_v)
        if col == "shipments" and not raw_v:
            r.add("missing_shipments", col)
        elif v is None or v < 0:
            r.add("invalid_count", col)
        counts[col] = v
    if counts["shipments"] is not None and counts["on_time_shipments"] is not None \
            and counts["on_time_shipments"] > counts["shipments"]:
        r.add("on_time_exceeds_shipments", "on_time_shipments")
    resolved_raw = (raw.get("tickets_resolved") or "").strip()
    resolved = _int(resolved_raw) if resolved_raw else None
    if resolved_raw and (resolved is None or resolved < 0):
        r.add("invalid_count", "tickets_resolved")
    hours_raw = (raw.get("avg_resolution_hours") or "").strip()
    hours = _dec(hours_raw) if hours_raw else None
    if not hours_raw:
        r.add("missing_avg_resolution_hours", "avg_resolution_hours")
    elif hours is None or hours < 0 or hours > 1000:
        r.add("invalid_avg_resolution_hours", "avg_resolution_hours")
    key = (d, wh)
    if r.status != "rejected" and (key in ctx["seen"] or key in ctx["existing"]):
        r.add("duplicate_date_warehouse", "date")
    if r.status != "rejected":
        ctx["seen"].add(key)
        r.fact = {"business_date": d, "warehouse": wh, **counts, "tickets_resolved": resolved,
                  "avg_resolution_hours": hours}
    return r


def validate_control(raw: dict, ctx: dict) -> RowResult:
    r = RowResult("accepted")
    m = (raw.get("month") or "").strip()
    month = None
    if re.fullmatch(r"\d{4}-\d{2}", m):
        try:
            month = date.fromisoformat(m + "-01")
        except ValueError:
            pass
    if month is None:
        r.add("invalid_month", "month")
    key = (raw.get("metric_key") or "").strip()
    if key not in CONTROL_KEYS:
        r.add("unknown_metric_key", "metric_key")
    value = _dec(raw.get("value"))
    if value is None:
        r.add("invalid_value", "value")
    if r.status != "rejected":
        if (month, key) in ctx["seen"]:
            r.add("duplicate_control_total", "metric_key")
        else:
            ctx["seen"].add((month, key))
            r.fact = {"month": month, "metric_key": key, "value": value}
    return r


VALIDATORS = {"sales_orders": validate_sales, "operations_daily": validate_ops, "control_totals": validate_control}


def read_csv(content: bytes, kind: str, max_rows: int) -> list[dict]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise IngestionError("File is not valid UTF-8 text") from exc
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS[kind] if c not in header]
    if missing:
        raise IngestionError(f"Missing required column(s) for {kind}: {', '.join(missing)}")
    reader.fieldnames = header
    rows = []
    for i, row in enumerate(reader):
        if i >= max_rows:
            raise IngestionError(f"File exceeds the {max_rows} row limit")
        rows.append({k: (v if isinstance(v, str) else "") for k, v in row.items() if k in REQUIRED_COLUMNS[kind]})
    if not rows:
        raise IngestionError("File has a header but no data rows")
    return rows


def import_csv(session: Session, *, content: bytes, kind: str, filename: str, name: str | None,
               source_timezone: str, reporting_timezone: str, max_rows: int, now: datetime | None = None
               ) -> tuple[Dataset, bool]:
    """Validate and load one CSV. Returns (dataset, created). Re-uploading identical bytes is idempotent."""
    if kind not in REQUIRED_COLUMNS:
        raise IngestionError(f"Unknown dataset kind '{kind}'")
    try:
        src_tz = ZoneInfo(source_timezone)
        rep_tz = ZoneInfo(reporting_timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise IngestionError(f"Unknown timezone '{source_timezone}'") from exc
    sha = hashlib.sha256(content).hexdigest()
    existing = session.scalar(select(Dataset).where(Dataset.kind == kind, Dataset.sha256 == sha))
    if existing is not None:
        return existing, False
    started = time.perf_counter()
    rows = read_csv(content, kind, max_rows)
    now = now or datetime.now(timezone.utc)
    ctx: dict = {"source_tz": src_tz, "reporting_tz": rep_tz, "now": now, "today": now.astimezone(rep_tz).date(),
                 "seen": set(), "ts_formats": Counter()}
    if kind == "sales_orders":
        ctx["existing"] = set(session.scalars(select(SalesFact.order_id)))
    elif kind == "operations_daily":
        ctx["existing"] = {(d, w) for d, w in session.execute(select(OpsFact.business_date, OpsFact.warehouse))}
    validator = VALIDATORS[kind]
    results = [validator(raw, ctx) for raw in rows]

    status_counts = Counter(r.status for r in results)
    ds = Dataset(name=(name or filename)[:120], kind=kind, filename=filename[:255], sha256=sha, size_bytes=len(content),
                 source_timezone=source_timezone, row_count=len(rows), accepted_count=status_counts["accepted"],
                 warning_count=status_counts["warning"], rejected_count=status_counts["rejected"], imported_at=now)
    session.add(ds)
    session.flush()
    ref_ids = session.scalars(
        insert(SourceReference).returning(SourceReference.id, sort_by_parameter_order=True),
        [{"dataset_id": ds.id, "row_number": i + 1, "raw": raw, "status": r.status, "issues": r.issues}
         for i, (raw, r) in enumerate(zip(rows, results))],
    ).all()
    facts = [dict(r.fact, source_ref_id=ref, dataset_id=ds.id) for ref, r in zip(ref_ids, results) if r.fact]
    model = {"sales_orders": SalesFact, "operations_daily": OpsFact, "control_totals": ControlTotal}[kind]
    if facts:
        session.execute(insert(model), facts)
        dates = [f["month"] if kind == "control_totals" else f["business_date"] for f in facts]
        ds.min_business_date, ds.max_business_date = min(dates), max(dates)
        if kind == "sales_orders":
            ds.max_record_ts = max(f["order_ts_utc"] for f in facts)
        elif kind == "operations_daily":
            end = datetime.combine(ds.max_business_date + timedelta(days=1), datetime.min.time(), tzinfo=rep_tz)
            ds.max_record_ts = end.astimezone(timezone.utc)
    ds.quality_report = quality_report(kind, rows, results, facts, ctx)
    ds.processing_ms = round((time.perf_counter() - started) * 1000, 1)
    session.flush()
    return ds, True


def quality_report(kind: str, rows: list[dict], results: list[RowResult], facts: list[dict], ctx: dict) -> dict:
    n = len(rows)
    columns = {}
    for col in REQUIRED_COLUMNS[kind]:
        missing = sum(1 for r in rows if not (r.get(col) or "").strip())
        columns[col] = {"missing": missing, "completeness": round(1 - missing / n, 4)}
    issues: dict[str, dict] = {}
    for i, r in enumerate(results):
        for iss in r.issues:
            e = issues.setdefault(iss["code"], {"code": iss["code"], "severity": iss["severity"],
                                                "description": ISSUE_CATALOG[iss["code"]][1], "count": 0, "sample_rows": []})
            e["count"] += 1
            if len(e["sample_rows"]) < 5:
                e["sample_rows"].append(i + 1)
    report: dict = {
        "rows": n,
        "accepted": sum(1 for r in results if r.status == "accepted"),
        "warnings": sum(1 for r in results if r.status == "warning"),
        "rejected": sum(1 for r in results if r.status == "rejected"),
        "validity_rate": round(sum(1 for r in results if r.status != "rejected") / n, 4),
        "columns": columns,
        "issues": sorted(issues.values(), key=lambda e: (e["severity"] != "reject", -e["count"])),
    }
    if kind == "sales_orders":
        report["timestamp_formats"] = dict(ctx["ts_formats"])
    if kind == "operations_daily" and facts:
        by_wh: dict[str, set] = defaultdict(set)
        for f in facts:
            by_wh[f["warehouse"]].add(f["business_date"])
        lo = min(f["business_date"] for f in facts)
        hi = max(f["business_date"] for f in facts)
        gaps = []
        for wh, ds in sorted(by_wh.items()):
            d = lo
            while d <= hi:
                if d not in ds:
                    gaps.append({"warehouse": wh, "date": d.isoformat()})
                d += timedelta(days=1)
        report["missing_dates"] = gaps
    return report
