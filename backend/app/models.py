"""ORM entities. Core brief entities: Dataset, MetricDefinition, Observation, Alert, Report, SourceReference.

Normalised fact tables (SalesFact, OpsFact, ControlTotal) sit between source rows and observations so that
every KPI value can be traced back (drill-down) to the exact CSV rows it was computed from.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer,
                        Numeric, String, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


DATASET_KINDS = ("sales_orders", "operations_daily", "control_totals")


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("kind", "sha256", name="uq_dataset_kind_sha256"),
        CheckConstraint("kind in ('sales_orders','operations_daily','control_totals')", name="ck_dataset_kind"),
        CheckConstraint("status in ('processed','failed')", name="ck_dataset_status"),
        CheckConstraint("row_count = accepted_count + warning_count + rejected_count", name="ck_dataset_counts"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    source_timezone: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="processed")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    accepted_count: Mapped[int] = mapped_column(Integer, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0)
    min_business_date: Mapped[date | None] = mapped_column(Date)
    max_business_date: Mapped[date | None] = mapped_column(Date)
    max_record_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality_report: Mapped[dict] = mapped_column(JSONB, default=dict)
    processing_ms: Mapped[float] = mapped_column(Float, default=0.0)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SourceReference(Base):
    """One raw CSV row exactly as received (untrusted), with its validation outcome."""
    __tablename__ = "source_references"
    __table_args__ = (
        UniqueConstraint("dataset_id", "row_number", name="uq_source_row"),
        CheckConstraint("status in ('accepted','warning','rejected')", name="ck_source_status"),
        Index("ix_source_dataset_status", "dataset_id", "status"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    row_number: Mapped[int] = mapped_column(Integer)  # 1-based data row (header excluded)
    raw: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16))
    issues: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SalesFact(Base):
    __tablename__ = "sales_facts"
    __table_args__ = (
        CheckConstraint("units > 0", name="ck_sales_units"),
        CheckConstraint("unit_price >= 0", name="ck_sales_price"),
        CheckConstraint("discount_pct >= 0 and discount_pct <= 0.9", name="ck_sales_discount"),
        Index("ix_sales_date_region", "business_date", "region"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_ref_id: Mapped[int] = mapped_column(ForeignKey("source_references.id", ondelete="CASCADE"), unique=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(String(64), unique=True)
    order_ts_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    business_date: Mapped[date] = mapped_column(Date)
    region: Mapped[str] = mapped_column(String(40))
    channel: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(40))
    units: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    returned: Mapped[bool] = mapped_column(Boolean)


class OpsFact(Base):
    __tablename__ = "ops_facts"
    __table_args__ = (
        UniqueConstraint("business_date", "warehouse", name="uq_ops_date_warehouse"),
        CheckConstraint("shipments >= 0 and on_time_shipments >= 0 and on_time_shipments <= shipments", name="ck_ops_ship"),
        CheckConstraint("backlog_orders >= 0 and support_tickets >= 0", name="ck_ops_counts"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_ref_id: Mapped[int] = mapped_column(ForeignKey("source_references.id", ondelete="CASCADE"), unique=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    business_date: Mapped[date] = mapped_column(Date)
    warehouse: Mapped[str] = mapped_column(String(40))
    shipments: Mapped[int] = mapped_column(Integer)
    on_time_shipments: Mapped[int] = mapped_column(Integer)
    backlog_orders: Mapped[int] = mapped_column(Integer)
    support_tickets: Mapped[int] = mapped_column(Integer)
    tickets_resolved: Mapped[int | None] = mapped_column(Integer)
    avg_resolution_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))


class ControlTotal(Base):
    __tablename__ = "control_totals"
    __table_args__ = (UniqueConstraint("dataset_id", "month", "metric_key", name="uq_control_total"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    source_ref_id: Mapped[int] = mapped_column(ForeignKey("source_references.id", ondelete="CASCADE"), unique=True)
    month: Mapped[date] = mapped_column(Date)  # first day of month
    metric_key: Mapped[str] = mapped_column(String(64))
    value: Mapped[Decimal] = mapped_column(Numeric(18, 4))


class MetricDefinition(Base):
    """Semantic KPI definition: formula is a whitelisted measure name, never raw SQL."""
    __tablename__ = "metric_definitions"
    __table_args__ = (
        CheckConstraint("source in ('sales','operations')", name="ck_metric_source"),
        CheckConstraint("unit in ('currency','count','percent','hours')", name="ck_metric_unit"),
        CheckConstraint("direction in ('higher_is_better','lower_is_better','neutral')", name="ck_metric_direction"),
        CheckConstraint("rollup in ('ratio_of_sums','daily_average')", name="ck_metric_rollup"),
        CheckConstraint("anomaly_z > 0", name="ck_metric_z"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    formula: Mapped[str] = mapped_column(Text)  # human readable
    source: Mapped[str] = mapped_column(String(16))
    numerator: Mapped[str] = mapped_column(String(64))
    denominator: Mapped[str | None] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(16))
    direction: Mapped[str] = mapped_column(String(24))
    dimension: Mapped[str] = mapped_column(String(32))
    rollup: Mapped[str] = mapped_column(String(24), default="ratio_of_sums")
    owner: Mapped[str] = mapped_column(String(120))
    warn_low: Mapped[float | None] = mapped_column(Float)
    warn_high: Mapped[float | None] = mapped_column(Float)
    crit_low: Mapped[float | None] = mapped_column(Float)
    crit_high: Mapped[float | None] = mapped_column(Float)
    anomaly_z: Mapped[float] = mapped_column(Float, default=4.0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


ALL = "__all__"


class Observation(Base):
    """A computed KPI value for one business day and one dimension value (ALL = company total)."""
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("metric_id", "business_date", "dimension_value", name="uq_observation"),
        Index("ix_observation_metric_dim_date", "metric_id", "dimension_value", "business_date"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    metric_id: Mapped[int] = mapped_column(ForeignKey("metric_definitions.id", ondelete="CASCADE"))
    business_date: Mapped[date] = mapped_column(Date)
    dimension_value: Mapped[str] = mapped_column(String(40))
    value: Mapped[float | None] = mapped_column(Float)
    numerator: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    denominator: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    source_row_count: Mapped[int] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metric: Mapped[MetricDefinition] = relationship(lazy="joined")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("kind in ('anomaly','threshold','data_gap')", name="ck_alert_kind"),
        CheckConstraint("severity in ('info','warning','critical')", name="ck_alert_severity"),
        CheckConstraint("status in ('open','acknowledged','resolved')", name="ck_alert_status"),
        CheckConstraint("direction in ('high','low')", name="ck_alert_direction"),
        Index("ix_alert_status_date", "status", "business_date"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(200), unique=True)  # idempotent re-evaluation
    kind: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="open")
    metric_id: Mapped[int | None] = mapped_column(ForeignKey("metric_definitions.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(16))
    observation_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"))
    business_date: Mapped[date] = mapped_column(Date)
    dimension_value: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(8))
    value: Mapped[float] = mapped_column(Float)
    expected: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    z_score: Mapped[float | None] = mapped_column(Float)
    method: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    acknowledged_by: Mapped[str | None] = mapped_column(String(120))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    metric: Mapped[MetricDefinition | None] = relationship(lazy="joined")


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("status in ('draft','approved','delivered')", name="ck_report_status"),
        CheckConstraint("period_end >= period_start", name="ck_report_period"),
        CheckConstraint("narrator in ('template','llm')", name="ck_report_narrator"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    narrator: Mapped[str] = mapped_column(String(16))
    narrator_note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="draft")
    content: Mapped[dict] = mapped_column(JSONB)
    markdown: Mapped[str] = mapped_column(Text)
    grounded: Mapped[bool] = mapped_column(Boolean)
    grounding: Mapped[dict] = mapped_column(JSONB)
    generation_ms: Mapped[float] = mapped_column(Float)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True)
    approved_by: Mapped[str | None] = mapped_column(String(120))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
