# Security

This is a portfolio project. It has not been penetration-tested or audited; do not treat it as production-ready
without your own review.

## Reporting
Please open a private security advisory on GitHub rather than a public issue.

## Modes
| | `APP_MODE=demo` (default) | `APP_MODE=production` |
|---|---|---|
| Authentication | none — **bind to 127.0.0.1 only** (compose publishes `127.0.0.1:8000/8080`) | `X-API-Key` on every `/api` route except `/api/health` and `/api/meta` |
| Roles | — | `admin` (import, thresholds, reports, approval, delivery) · `viewer` (read-only) |
| Demo seed endpoint | enabled | disabled (403) |
| Missing admin key | — | requests fail closed (503) instead of opening up |
Keys are compared in constant time and never logged. Generate with `python -c "import secrets;print(secrets.token_urlsafe(32))"`.

## Untrusted input
- **CSV files**: size limit (10 MB) and row limit (200k); UTF-8 only; required headers per kind; every value typed
  and range-checked; dimension values must match `^[A-Za-z][A-Za-z0-9 &/_-]{0,29}$`; order ids
  `^[A-Za-z0-9_-]{1,64}$`; timestamps parsed strictly. All values are bound as SQL parameters. Raw text is stored for
  traceability and rendered as text by React (no HTML injection). Formulas in cells are never evaluated.
- **API bodies**: typed Pydantic models with bounds and patterns; validation errors do not echo input
  values (tested).
- **Semantic layer**: KPI formulas map to whitelisted SQL measures in code. The API can change thresholds (with
  validation and an actor name) but cannot change formulas, so no user input reaches SQL structure.

## AI output
The optional LLM narrator receives only numeric facts and fixed labels. Its output must be valid JSON of the
expected shape **and** pass the grounding checker (every number/date in a sentence must appear in a cited fact).
Otherwise the template narrator is used and the reason is stored on the report. Grounding verifies numbers, not
meaning — see limitations in the README.

## External actions
Report delivery (webhook) is the only external write. It is disabled unless `REPORT_WEBHOOK_URL` is set, and even
then requires: a grounded report, human approval by a named person, and `confirm=true` on the request. Calls use a
timeout, at most 3 attempts (5xx/network only) and send an `Idempotency-Key`. Schedule previews never send anything.

## Other controls
- Idempotency: SHA-256 dedupe of imports (re-upload is a no-op); `Idempotency-Key` on `POST /api/reports`; delivery of an already delivered report is a no-op.
- Rate limiting (in-memory, per process) and request-body limit.
- Security headers: CSP, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` (API and nginx).
- Structured JSON logs with an allow-list of extra fields; no row contents, keys or report text are logged.
- Database errors return a generic `503 Database error`.
- Secrets only via environment; `.env` is git-ignored; gitleaks scans the full history in CI.
- CORS restricted to configured origins.

## Known gaps
Static API keys (no OIDC/SSO, no rotation workflow); no row-level security by region; in-memory rate limiting;
no audit log beyond alert/threshold/approval actor fields; no malware scanning of uploads; Docker images not
hardened or scanned.
