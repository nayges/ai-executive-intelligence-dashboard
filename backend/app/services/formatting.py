"""Deterministic number formatting shared by alerts, the narrator and the grounding checker."""
from __future__ import annotations


def fmt_value(v: float | None, unit: str) -> str:
    if v is None:
        return "n/a"
    if unit == "currency":
        return f"${v:,.0f}" if abs(v) >= 1000 else f"${v:,.2f}"
    if unit == "percent":
        return f"{v * 100:.1f}%"
    if unit == "hours":
        return f"{v:.1f} h"
    return f"{v:,.0f}"


def fmt_change(cur: float | None, prev: float | None, unit: str) -> str | None:
    """Relative change for amounts/counts/hours; percentage-point change for rates."""
    if cur is None or prev is None:
        return None
    if unit == "percent":
        return f"{(cur - prev) * 100:+.1f} pp"
    if prev == 0:
        return None
    return f"{(cur - prev) / abs(prev) * 100:+.1f}%"


def change_value(cur: float | None, prev: float | None, unit: str) -> float | None:
    if cur is None or prev is None:
        return None
    if unit == "percent":
        return cur - prev
    return (cur - prev) / abs(prev) if prev else None
