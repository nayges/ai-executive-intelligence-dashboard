"""Anomaly detection and threshold alerts on the company-level daily series.

Method (documented in the UI and BENCHMARKS.md): for each day, expected = median of the same weekday in the
previous 6 weeks (needs >= 4 points); residual = value - expected. scale = max(1.4826 x median |residual| over
the previous 56 days (needs >= 28 residuals), 1% of |expected|, unit floor); robust z = residual / scale. |z| >= metric.anomaly_z -> anomaly; |z| >= 2 x anomaly_z -> critical.
Static thresholds from the semantic layer produce 'threshold' alerts. Alerts are upserted by fingerprint so
re-running detection never duplicates them and never resets an acknowledgement.
"""
from __future__ import annotations

import json
import statistics
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..models import ALL, Alert, MetricDefinition, OpsFact
from .formatting import fmt_value
from .kpi_engine import daily_series

LOOKBACK_WEEKS = 6
MIN_HISTORY = 4
NOISE_WINDOW_DAYS = 56
MIN_NOISE_POINTS = 28
REL_FLOOR = 0.01
UNIT_FLOOR = {"percent": 0.005, "count": 1.0, "currency": 1.0, "hours": 0.1}
METHOD = ("robust z-score: expected = median of same weekday over previous 6 weeks (>=4 points); "
          "scale = max(1.4826 x median |residual| over previous 56 days (>=28), 1% of expected, unit floor)")


def score_series(points: list[tuple[date, float | None]], z_threshold: float, unit: str) -> list[dict]:
    by_date = {d: v for d, v in points if v is not None}
    expected_by_date: dict[date, float] = {}
    residuals: dict[date, float] = {}
    for d, v in sorted(by_date.items()):
        hist = [by_date[d - timedelta(weeks=k)] for k in range(1, LOOKBACK_WEEKS + 1) if (d - timedelta(weeks=k)) in by_date]
        if len(hist) >= MIN_HISTORY:
            expected_by_date[d] = statistics.median(hist)
            residuals[d] = v - expected_by_date[d]
    out = []
    for d in sorted(residuals):
        window = [abs(residuals[p]) for p in (d - timedelta(days=k) for k in range(1, NOISE_WINDOW_DAYS + 1))
                  if p in residuals]
        if len(window) < MIN_NOISE_POINTS:
            continue
        expected, v = expected_by_date[d], by_date[d]
        scale = max(1.4826 * statistics.median(window), REL_FLOOR * abs(expected), UNIT_FLOOR.get(unit, 0.0))
        z = residuals[d] / scale
        if abs(z) >= z_threshold:
            out.append({"date": d, "value": v, "expected": expected, "z": z,
                        "severity": "critical" if abs(z) >= 2 * z_threshold else "warning",
                        "direction": "high" if z > 0 else "low", "history_points": len(window)})
    return out


def threshold_breach(m: MetricDefinition, v: float) -> tuple[str, str, float] | None:
    if m.crit_high is not None and v > m.crit_high:
        return "critical", "high", m.crit_high
    if m.crit_low is not None and v < m.crit_low:
        return "critical", "low", m.crit_low
    if m.warn_high is not None and v > m.warn_high:
        return "warning", "high", m.warn_high
    if m.warn_low is not None and v < m.warn_low:
        return "warning", "low", m.warn_low
    return None


def _upsert(session: Session, row: dict) -> int:
    """Insert or refresh one alert (acknowledgement status is preserved). Returns 1 per evaluated alert."""
    stmt = pg_insert(Alert).values(**row)
    stmt = stmt.on_conflict_do_update(index_elements=["fingerprint"], set_={
        "value": stmt.excluded.value, "expected": stmt.excluded.expected, "z_score": stmt.excluded.z_score,
        "severity": stmt.excluded.severity, "message": stmt.excluded.message, "observation_id": stmt.excluded.observation_id,
        "threshold": stmt.excluded.threshold,
        # a resolved alert whose condition holds again is reopened; acknowledged/open alerts keep their status
        "status": case((Alert.status == "resolved", "open"), else_=Alert.status)})
    session.execute(stmt)
    return 1


def coverage_gaps(session: Session, source: str, window_days: int = 28) -> dict[date, list[str]]:
    """Days on which a dimension member (e.g. a warehouse) that reported during the previous `window_days`
    did not report. Company totals on those days are partial, so anomaly checks are suppressed for them and a
    single data_gap alert names the missing members instead (otherwise a missing report looks like a collapse)."""
    if source != "operations":
        return {}
    rows = session.execute(select(OpsFact.business_date, OpsFact.warehouse)).all()
    by_date: dict[date, set[str]] = {}
    for d, w in rows:
        by_date.setdefault(d, set()).add(w)
    gaps: dict[date, list[str]] = {}
    for d in sorted(by_date):
        recent: set[str] = set()
        for k in range(1, window_days + 1):
            recent |= by_date.get(d - timedelta(days=k), set())
        missing = sorted(recent - by_date[d])
        if missing:
            gaps[d] = missing
    return gaps


def evaluate(session: Session, source: str | None = None) -> dict:
    """(Re)evaluate data gaps, anomalies and thresholds for all metrics (or one source)."""
    q = select(MetricDefinition)
    if source:
        q = q.where(MetricDefinition.source == source)
    metrics = session.scalars(q).all()
    counts = {"anomaly": 0, "threshold": 0, "data_gap": 0, "suppressed_by_gap": 0}
    live_fps: set[str] = set()
    for src in sorted({m.source for m in metrics}):
        for d, missing in coverage_gaps(session, src).items():
            fp = f"data_gap:{src}:{d.isoformat()}"
            live_fps.add(fp)
            msg = (f"Partial data on {d.isoformat()}: {', '.join(missing)} did not report. Company totals for "
                   f"{src} KPIs are incomplete for this day; anomaly checks were suppressed.")
            counts["data_gap"] += _upsert(session, {
                "fingerprint": fp, "kind": "data_gap", "severity": "warning", "metric_id": None, "source": src,
                "observation_id": None, "business_date": d, "dimension_value": ALL, "direction": "low",
                "value": float(len(missing)), "expected": None, "threshold": None, "z_score": None,
                "method": "coverage check: dimension members that reported in the previous 28 days but not today",
                "message": msg})
    gap_days = {src: set(coverage_gaps(session, src)) for src in {m.source for m in metrics}}
    for m in metrics:
        obs = daily_series(session, m, ALL)
        obs_by_date = {o.business_date: o for o in obs}
        for a in score_series([(o.business_date, o.value) for o in obs], m.anomaly_z, m.unit):
            if a["date"] in gap_days[m.source]:
                counts["suppressed_by_gap"] += 1
                continue
            o = obs_by_date[a["date"]]
            fp = f"anomaly:{m.key}:{ALL}:{a['date'].isoformat()}"
            live_fps.add(fp)
            word = "above" if a["direction"] == "high" else "below"
            msg = (f"{m.name} on {a['date'].isoformat()} was {fmt_value(a['value'], m.unit)}, {word} the expected "
                   f"{fmt_value(a['expected'], m.unit)} (robust z = {a['z']:+.1f}).")
            counts["anomaly"] += _upsert(session, {
                "fingerprint": fp, "kind": "anomaly", "severity": a["severity"], "metric_id": m.id, "source": m.source,
                "observation_id": o.id, "business_date": a["date"], "dimension_value": ALL, "direction": a["direction"],
                "value": a["value"], "expected": a["expected"], "threshold": None, "z_score": round(a["z"], 3),
                "method": METHOD, "message": msg})
        for o in obs:
            if o.value is None:
                continue
            br = threshold_breach(m, o.value)
            if not br:
                continue
            sev, direction, thr = br
            fp = f"threshold:{m.key}:{ALL}:{o.business_date.isoformat()}"
            live_fps.add(fp)
            word = "above" if direction == "high" else "below"
            msg = (f"{m.name} on {o.business_date.isoformat()} was {fmt_value(o.value, m.unit)}, {word} the "
                   f"{sev} threshold of {fmt_value(thr, m.unit)}.")
            counts["threshold"] += _upsert(session, {
                "fingerprint": fp, "kind": "threshold", "severity": sev, "metric_id": m.id, "source": m.source,
                "observation_id": o.id, "business_date": o.business_date, "dimension_value": ALL,
                "direction": direction, "value": o.value, "expected": None, "threshold": thr, "z_score": None,
                "method": "static threshold from the KPI definition", "message": msg})
    # Alerts whose condition no longer holds (e.g. thresholds were edited) are resolved, never deleted.
    sources = {m.source for m in metrics}
    for al in session.scalars(select(Alert).where(Alert.status != "resolved", Alert.source.in_(sources))):
        if al.fingerprint not in live_fps:
            al.status = "resolved"
    session.flush()
    return counts


SWEEP = (3.0, 3.5, 4.0, 4.5, 5.0, 6.0)


def threshold_sweep(session: Session, truth_keys: set[tuple[str, str]]) -> list[dict]:
    """Precision/recall at several global z thresholds (computed on the fly, nothing persisted).
    Days with a coverage gap are excluded exactly as in production evaluation."""
    metrics = session.scalars(select(MetricDefinition)).all()
    gap_days = {src: set(coverage_gaps(session, src)) for src in {m.source for m in metrics}}
    scored: list[tuple[str, str, float]] = []
    for m in metrics:
        pts = [(o.business_date, o.value) for o in daily_series(session, m, ALL)]
        for a in score_series(pts, min(SWEEP), m.unit):
            if a["date"] not in gap_days[m.source]:
                scored.append((m.key, a["date"].isoformat(), abs(a["z"])))
    out = []
    for t in SWEEP:
        det = {(k, d) for k, d, z in scored if z >= t}
        tp = len(det & truth_keys)
        out.append({"z_threshold": t, "detected": len(det), "true_positives": tp,
                    "precision": tp / len(det) if det else None,
                    "recall": tp / len(truth_keys) if truth_keys else None})
    return out


def ground_truth(sample_dir: Path) -> list[dict]:
    p = sample_dir / "injected_anomalies.json"
    if not p.exists():
        return []
    return json.loads(p.read_text())["anomalies"]


def evaluation(session: Session, sample_dir: Path) -> dict:
    """Precision/recall of anomaly alerts against the SYNTHETIC injected ground truth."""
    truth = ground_truth(sample_dir)
    detected = session.scalars(select(Alert).where(Alert.kind == "anomaly", Alert.dimension_value == ALL)).all()
    gaps = session.scalars(select(Alert).where(Alert.kind == "data_gap")).all()
    truth_keys = {(t["metric"], t["date"]) for t in truth}
    det_keys = {(a.metric.key, a.business_date.isoformat()): a for a in detected}
    tp = [k for k in det_keys if k in truth_keys]
    fp = [k for k in det_keys if k not in truth_keys]
    fn = [k for k in truth_keys if k not in det_keys]
    precision = len(tp) / len(det_keys) if det_keys else None
    recall = len(tp) / len(truth_keys) if truth_keys else None
    return {
        "label": "Measured against SYNTHETIC injected anomalies (sample-data/injected_anomalies.json)",
        "method": METHOD,
        "ground_truth_count": len(truth_keys), "detected_count": len(det_keys),
        "true_positives": len(tp), "false_positives": len(fp), "false_negatives": len(fn),
        "precision": precision, "recall": recall,
        "threshold_sweep": threshold_sweep(session, truth_keys),
        "data_gap_alerts": [{"date": g.business_date.isoformat(), "message": g.message} for g in gaps],
        "false_positive_list": [{"metric": k[0], "date": k[1], "z": det_keys[k].z_score} for k in sorted(fp, key=lambda x: x[1])],
        "missed_list": [{"metric": k[0], "date": k[1]} for k in sorted(fn, key=lambda x: x[1])],
        "matched_list": [{"metric": k[0], "date": k[1], "z": det_keys[k].z_score} for k in sorted(tp, key=lambda x: x[1])],
    }
