# Interview guide

How to talk about this project honestly. It was built with an AI coding assistant from a brief (see
[PORTFOLIO.md](PORTFOLIO.md)); be ready to explain *why* each design choice was made and what you would change.
Don't claim you hand-wrote it; do show that you understand and can defend it.

## 1. Why a semantic layer instead of SQL in the dashboard?
One definition per KPI (formula text, unit, direction, thresholds) is shared by cards, charts, alerts and reports,
so the same word always means the same number. Measures are whitelisted in code; the API can edit thresholds but
not formulas — editable formulas would be a SQL-injection surface and a governance problem.
*Trade-off:* adding a KPI needs a code change and a deploy.

## 2. Why ratio-of-sums and "average of daily values" rollups?
Averaging daily return rates over a month weights a quiet Sunday like a busy Friday; the monthly return rate is
returned orders ÷ orders. Backlog is a stock, not a flow, so summing daily backlogs is meaningless; weekly/monthly
values average the daily ones. Both are stated in the definition text.

## 3. Why the robust z-score, and why those parameters?
Retail series have strong weekly patterns, so the expected value is the median of the same weekday over the
previous 6 weeks. Scale uses the median absolute residual (×1.4826 ≈ σ for normal data) over 56 days, which is not
inflated by the anomalies we are trying to find. Floors (1% of expected, one unit) stop tiny scales from producing
huge z-scores on flat series. Minimum history avoids false alarms in the first weeks.
*Weaknesses:* a rising trend makes the weekday median lag (the late-October false positives); level shifts are
flagged for a while and then absorbed. STL decomposition or a forecast-interval model would be the next step.

## 4. How do you know the detector works?
Precision/recall against synthetic injected ground truth (13 points from 8 events): 61.5% / 61.5% at |z| ≥ 4. The
UI shows a threshold sweep rather than a single flattering number. Be explicit that the generator and the detector
came from the same project, the default threshold was picked on this data, and there was no hold-out set — real
validation needs labelled incidents from the business.

## 5. Why data-gap alerts?
Missing warehouse files looked like a collapse in shipments. Coverage is checked per day; incomplete days get a
data-gap alert and their anomalies are suppressed, so people chase the missing file rather than a phantom drop.

## 6. What does "grounded" mean here, and what does it not catch?
The narrator returns sentences with citations to fact ids. The checker extracts every number/date from a
sentence and requires each to appear (as formatted) in a cited fact; unknown citations fail. The optional LLM
narrator must pass the same checker or the template is used, and the report records why.
*Not caught:* a sentence with the right numbers but a wrong claim ("revenue fell because of the outage"). The
template avoids causal language; an LLM would need claim-level checks or a restricted output schema.

## 7. Why are timezones a big deal?
Order timestamps arrive naive and with offsets. Business dates are the local date in the reporting time zone; a
test shows grouping by UTC date moves late-evening orders into the next month and breaks reconciliation. Schedule
previews compute 08:00 local across DST changes (UTC times differ by an hour in winter vs summer).

## 8. Idempotency and safety of writes
Imports dedupe by file SHA-256 and duplicate order ids across files are rejected; observations upsert with
stable ids so citations and alert links never dangle; report generation supports `Idempotency-Key`. The only
external write (webhook delivery) requires approval by a named person, `confirm=true` and configuration.

## 9. What would you change for production?
Background jobs for imports, incremental recompute per affected dates (today it recomputes everything per import,
≈5 s for 50k rows), OIDC with per-region permissions, connectors instead of CSV, a hold-out evaluation of the
detector, and audit logging of every read of sensitive data.

## 10. Numbers you can quote (all synthetic, all measured)
84/84 reconciliation · 61.5%/61.5% precision/recall at |z| ≥ 4 · report generation p50 22.9 ms (template) ·
≈10k rows/s import · 47 backend tests (95% coverage) · 8 Playwright tests.
