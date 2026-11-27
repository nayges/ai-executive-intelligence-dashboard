"""Typed request/response schemas (documented in OpenAPI at /docs)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    kind: str
    filename: str
    sha256: str
    size_bytes: int
    source_timezone: str
    status: str
    row_count: int
    accepted_count: int
    warning_count: int
    rejected_count: int
    min_business_date: date | None
    max_business_date: date | None
    max_record_ts: datetime | None
    processing_ms: float
    imported_at: datetime


class DatasetDetail(DatasetOut):
    quality_report: dict


class ImportResult(BaseModel):
    dataset: DatasetDetail
    created: bool
    pipeline: dict


class SourceRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    row_number: int
    status: str
    raw: dict
    issues: list


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    key: str
    name: str
    description: str
    formula: str
    source: str
    numerator: str
    denominator: str | None
    unit: str
    direction: str
    dimension: str
    rollup: str
    owner: str
    warn_low: float | None
    warn_high: float | None
    crit_low: float | None
    crit_high: float | None
    anomaly_z: float
    version: int
    updated_at: datetime


class ThresholdUpdate(BaseModel):
    warn_low: float | None = None
    warn_high: float | None = None
    crit_low: float | None = None
    crit_high: float | None = None
    anomaly_z: float = Field(default=4.0, gt=1.0, le=20.0)
    changed_by: str = Field(min_length=2, max_length=120)


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    severity: str
    status: str
    source: str
    metric_key: str | None = None
    metric_name: str | None = None
    unit: str | None = None
    observation_id: int | None
    business_date: date
    dimension_value: str
    direction: str
    value: float
    expected: float | None
    threshold: float | None
    z_score: float | None
    method: str
    message: str
    acknowledged_by: str | None
    acknowledged_at: datetime | None
    created_at: datetime


class AcknowledgeIn(BaseModel):
    acknowledged_by: str = Field(min_length=2, max_length=120)
    resolve: bool = False


class ReportCreate(BaseModel):
    period_start: date
    period_end: date
    title: str | None = Field(default=None, max_length=200)
    narrator: Literal["template", "llm"] = "template"

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str | None) -> str | None:
        return v.strip() or None if v else None


class ReportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    period_start: date
    period_end: date
    narrator: str
    narrator_note: str
    status: str
    grounded: bool
    generation_ms: float
    approved_by: str | None
    approved_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime


class ReportOut(ReportSummary):
    content: dict
    grounding: dict
    markdown: str


class ApproveIn(BaseModel):
    approved_by: str = Field(min_length=2, max_length=120)


class DeliverIn(BaseModel):
    confirm: bool = False
