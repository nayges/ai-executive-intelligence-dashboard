import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://execdash:execdash_local_dev@localhost:5432/execdash_test")
os.environ["APP_MODE"] = "demo"
os.environ["SAMPLE_DATA_DIR"] = str(ROOT / "sample-data")
os.environ["OPENAI_API_KEY"] = ""
os.environ["REPORT_WEBHOOK_URL"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["REPORTING_TIMEZONE"] = "America/Toronto"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.cli import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402

SALES_HEADER = "order_id,order_ts,region,channel,category,units,unit_price,discount_pct,returned\n"
OPS_HEADER = "date,warehouse,shipments,on_time_shipments,backlog_orders,support_tickets,tickets_resolved,avg_resolution_hours\n"


@pytest.fixture(scope="session", autouse=True)
def _database():
    get_settings.cache_clear()
    db.reset_engine()
    with db.get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    migrate()  # the schema under test is the one produced by the Alembic migrations
    yield
    db.reset_engine()


def wipe() -> None:
    from app import models  # noqa: F401
    with db.get_engine().begin() as conn:
        for table in reversed(db.Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def clean_db():
    wipe()
    from app.services.seed import ensure_definitions
    with db.session_factory()() as s:
        ensure_definitions(s, get_settings())
    yield
    wipe()


@pytest.fixture
def settings():
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def client(clean_db):
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture
def session():
    s = db.session_factory()()
    yield s
    s.close()


def sales_csv(rows: list[str]) -> bytes:
    return (SALES_HEADER + "\n".join(rows) + "\n").encode()


def ops_csv(rows: list[str]) -> bytes:
    return (OPS_HEADER + "\n".join(rows) + "\n").encode()
