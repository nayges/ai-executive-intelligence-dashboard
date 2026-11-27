"""The Alembic migration is the source of truth for the schema and matches the ORM models."""
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app import db, models  # noqa: F401


def test_all_entities_exist_with_constraints():
    insp = inspect(db.get_engine())
    tables = set(insp.get_table_names())
    assert {"datasets", "metric_definitions", "observations", "alerts", "reports", "source_references",
            "sales_facts", "ops_facts", "control_totals", "alembic_version"} <= tables
    assert "uq_observation" in {u["name"] for u in insp.get_unique_constraints("observations")}
    assert {"ck_alert_kind", "ck_alert_status"} <= {c["name"] for c in insp.get_check_constraints("alerts")}
    assert "ck_dataset_counts" in {c["name"] for c in insp.get_check_constraints("datasets")}


def test_models_and_migration_do_not_drift():
    with db.get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), db.Base.metadata)
    assert diff == []
