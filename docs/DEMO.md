# Five-minute demo script

Setup (before the demo): empty database, backend on 127.0.0.1:8000, frontend dev server (see README). All data is
synthetic; say so up front.

**0:00 — Framing (30 s).** "Executives don't trust dashboards because numbers don't reconcile, gaps look like
drops, and AI summaries invent figures. This app makes every number traceable." Point at the yellow demo banner:
synthetic data, template narrator, delivery disabled.

**0:30 — Load data (30 s).** Overview → **Load synthetic demo data**. ~5 s: 12 months, 50k orders, 3 warehouses,
through the same pipeline as a real upload. The overview fills: KPI cards vs September, reconciliation **84/84**,
freshness banner **stale** (the synthetic year ends 2026-10-31 — the app says so instead of hiding it).

**1:00 — Data quality (40 s).** Data page → the sales dataset: 49,848 accepted, 239 warnings, 103 rejected, each
with a rule. Upload a small CSV with one bad row → per-row result; upload it again → "already imported"; upload a
file with wrong headers → readable error.

**1:40 — Dashboards and drill-down (60 s).** Sales → Return rate → day grain → **Source rows** on any point: the
exact order lines, dataset and line number behind that value. Operations → On-time rate: red anomaly dots on
2026-05-26…28 (injected VAN-1 carrier disruption). Mention the data-gap alerts for missing warehouse days.

**2:40 — Alerts and honesty about detection (50 s).** Alerts page: anomaly, threshold and data-gap alerts.
Detection quality vs the injected ground truth: precision 61.5%, recall 61.5% at |z| ≥ 4, and the threshold sweep
(|z| ≥ 5 → 100% precision, same recall on this data). Acknowledge an alert with your name.

**3:30 — Grounded report (60 s).** Reports → generate October 2026. "Grounding check passed", narrator: template
(no AI model). Click a citation `[F2]` → fact panel → drill to source rows. Explain: an LLM narrator can be enabled,
but its text must pass the same checker or the template is used. Approve as a named person. Click **Deliver** →
blocked: no webhook configured (external write, off by default).

**4:30 — Schedule and definitions (30 s).** Monthly schedule preview: next run times in America/Toronto (DST-aware),
dry run only. Definitions page: formula text per KPI; thresholds are editable with validation, formulas are not.

**5:00 — Close.** Tests: 47 backend, 8 browser E2E; CI reconciles the seeded data on every push.
