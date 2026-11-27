"""Command line.

    python -m app.cli migrate
    python -m app.cli seed                 # loads the synthetic CSVs through the normal import pipeline
    python -m app.cli import <file.csv> --kind sales_orders|operations_daily|control_totals [--tz America/Toronto]
    python -m app.cli reconcile            # exit 1 when any control total does not match
"""
import argparse
import json
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from .config import get_settings
from .db import session_factory

BACKEND = Path(__file__).resolve().parents[1]


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("seed")
    sub.add_parser("reconcile")
    imp = sub.add_parser("import")
    imp.add_argument("file")
    imp.add_argument("--kind", required=True, choices=["sales_orders", "operations_daily", "control_totals"])
    imp.add_argument("--tz")
    args = p.parse_args(argv)
    settings = get_settings()
    if args.cmd == "migrate":
        migrate()
        print("migrations applied")
        return 0
    migrate()
    with session_factory()() as s:
        if args.cmd == "seed":
            from .services.seed import seed
            print(json.dumps(seed(s, settings), indent=2, default=str))
            return 0
        if args.cmd == "import":
            from .services.ingestion import IngestionError
            from .services.pipeline import run_import
            from .services.seed import ensure_definitions
            ensure_definitions(s, settings)
            path = Path(args.file)
            try:
                ds, created, stats = run_import(s, settings, content=path.read_bytes(), kind=args.kind,
                                                filename=path.name, source_timezone=args.tz)
            except IngestionError as exc:
                print(f"import failed: {exc}", file=sys.stderr)
                return 2
            print(json.dumps({"dataset_id": ds.id, "created": created, "rows": ds.row_count, "accepted": ds.accepted_count,
                              "warnings": ds.warning_count, "rejected": ds.rejected_count, **stats}, indent=2))
            return 0
        from .services.reconciliation import reconcile
        r = reconcile(s)
        print(json.dumps({k: r.get(k) for k in ("available", "cells", "matched", "accuracy")}, indent=2))
        return 0 if r.get("available") and r["matched"] == r["cells"] else 1


if __name__ == "__main__":
    sys.exit(main())
