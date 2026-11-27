# Contributing

1. Create a PostgreSQL database for tests and export `TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/execdash_test`
   (the test suite wipes it).
2. Backend: `cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt`,
   then from the repo root `python -m pytest --cov=backend/app`.
3. Frontend: `cd frontend && npm ci && npm run lint && npm run build`.
4. E2E: `cd tests/e2e && npm ci && npx playwright install chromium && DATABASE_URL=... npx playwright test dashboard.spec.ts`
   (starts the backend on 8221 and the frontend on 5321).
5. Schema changes: edit `backend/app/models.py`, then `cd backend && alembic revision --autogenerate -m "..."`;
   `test_models_and_migration_do_not_drift` fails if you forget.
6. Sample data changes: edit `backend/scripts/generate_sample_data.py`, regenerate with
   `python backend/scripts/generate_sample_data.py --out sample-data`, and update the expectations in
   `tests/backend/test_seeded_scenario.py` and BENCHMARKS.md from a real run.
7. Never commit `.env` or real data. CI runs gitleaks on the full history.
