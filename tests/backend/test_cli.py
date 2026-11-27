"""CLI: import with exit codes, reconcile exit code."""
import pytest
from conftest import ROOT

from app.cli import main

pytestmark = pytest.mark.usefixtures("clean_db")


def test_cli_import_and_reconcile(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("order_id\nX\n")
    assert main(["import", str(bad), "--kind", "sales_orders"]) == 2
    assert main(["reconcile"]) == 1  # no control totals yet
    assert main(["import", str(ROOT / "sample-data/operations_daily.csv"), "--kind", "operations_daily"]) == 0
    ct = tmp_path / "ct.csv"
    ct.write_text("month,metric_key,value\n2026-05,shipments,1\n")
    assert main(["import", str(ct), "--kind", "control_totals"]) == 0
    assert main(["reconcile"]) == 1  # 1 shipment does not match the real total
    assert '"matched": 0' in capsys.readouterr().out
