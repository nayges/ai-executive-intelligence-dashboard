"""API integration: import → KPIs → drill-down → alerts → reports → schedules."""
from datetime import datetime, timezone

from conftest import ops_csv, sales_csv

from app.services.reports import next_runs


def upload(client, content, kind="sales_orders", name="t.csv", **extra):
    return client.post("/api/datasets/import", files={"file": (name, content, "text/csv")}, data={"kind": kind, **extra})


def sales_rows(n_days=40, month=5):
    rows = []
    for d in range(n_days):
        day = f"2026-{month + d // 31:02d}-{d % 31 + 1:02d}"
        for k in range(3):
            rows.append(f"S-{d}-{k},{day}T12:00:00-04:00,{['North', 'South'][k % 2]},online,apparel,1,{10 + k}.00,0,false")
    return rows


def test_import_and_query_flow(client):
    r = upload(client, sales_csv(sales_rows(31)))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["created"] and body["dataset"]["accepted_count"] == 93 and body["pipeline"]["observations_upserted"] > 0
    again = upload(client, sales_csv(sales_rows(31)), name="same.csv")
    assert again.status_code == 201 and again.json()["created"] is False
    ds_id = body["dataset"]["id"]
    assert client.get(f"/api/datasets/{ds_id}").json()["quality_report"]["validity_rate"] == 1.0
    rows = client.get(f"/api/datasets/{ds_id}/rows", params={"page_size": 5}).json()
    assert rows["total"] == 93 and len(rows["rows"]) == 5
    kpis = client.get("/api/kpis").json()
    assert kpis["period_start"] == "2026-05-01" and kpis["period_end"] == "2026-05-31"
    rev = next(k for k in kpis["kpis"] if k["definition"]["key"] == "net_revenue")
    assert rev["value"] == 31 * 33 and rev["value_text"] == "$1,023"
    s = client.get("/api/kpis/net_revenue/series", params={"grain": "week", "dimension": "North"}).json()
    assert s["dimension_values"] == ["North", "South"] and s["points"]
    b = client.get("/api/kpis/net_revenue/breakdown", params={"start": "2026-05-01", "end": "2026-05-31"}).json()
    assert {i["dimension_value"]: i["value"] for i in b["items"]} == {"North": 31 * 22, "South": 31 * 11}
    dd = client.get("/api/drilldown", params={"metric": "net_revenue", "start": "2026-05-03", "end": "2026-05-03",
                                              "dimension": "South"}).json()
    assert dd["source_row_total"] == 1 and dd["rows"][0]["order_id"] == "S-2-1" and dd["rows"][0]["row_number"] == 8
    assert dd["value"] == 11
    obs_id = s["points"] and client.get("/api/kpis/net_revenue/series").json()["points"][0]["observation_id"]
    assert client.get(f"/api/observations/{obs_id}").json()["source_row_count"] == 3


def test_import_errors_are_visible(client):
    r = upload(client, b"order_id\nX\n")
    assert r.status_code == 422 and "Missing required column" in r.json()["detail"]
    assert upload(client, b"x", name="evil.exe").status_code == 415
    assert upload(client, sales_csv(sales_rows(1)), kind="invoices").status_code == 422
    assert client.get("/api/kpis/nope/series").status_code == 404
    assert client.get("/api/drilldown", params={"metric": "orders", "start": "2026-05-02", "end": "2026-05-01"}).status_code == 422


def test_thresholds_alerts_and_acknowledge(client):
    rows = [f"2026-0{1 + i // 28}-{i % 28 + 1:02d},TOR-1,100,{70 if i == 20 else 96},50,10,10,7.0" for i in range(56)]
    assert upload(client, ops_csv(rows), kind="operations_daily", name="o.csv").status_code == 201
    alerts = client.get("/api/alerts", params={"kind": "threshold"}).json()
    assert alerts["total"] == 1 and alerts["items"][0]["severity"] == "critical" and alerts["items"][0]["business_date"] == "2026-01-21"
    # Relax the thresholds -> alert is resolved automatically, never deleted
    r = client.post("/api/kpis/on_time_rate/thresholds", json={"warn_low": 0.6, "crit_low": 0.5, "changed_by": "COO"})
    assert r.status_code == 200 and r.json()["version"] == 2
    assert client.get("/api/alerts", params={"kind": "threshold", "status": "resolved"}).json()["total"] == 1
    bad = client.post("/api/kpis/on_time_rate/thresholds", json={"warn_low": 0.5, "crit_low": 0.6, "changed_by": "COO"})
    assert bad.status_code == 422
    client.post("/api/kpis/on_time_rate/thresholds", json={"warn_low": 0.92, "crit_low": 0.85, "changed_by": "COO"})
    a = client.get("/api/alerts", params={"kind": "threshold", "status": "open"}).json()["items"][0]
    ack = client.post(f"/api/alerts/{a['id']}/acknowledge", json={"acknowledged_by": "Ops lead"})
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged" and ack.json()["acknowledged_by"] == "Ops lead"
    assert client.post("/api/alerts/999999/acknowledge", json={"acknowledged_by": "x y"}).status_code == 404


def test_report_lifecycle_and_idempotency(client):
    upload(client, sales_csv(sales_rows(40)))
    body = {"period_start": "2026-06-01", "period_end": "2026-06-09"}
    r1 = client.post("/api/reports", json=body, headers={"Idempotency-Key": "abc-1"})
    r2 = client.post("/api/reports", json=body, headers={"Idempotency-Key": "abc-1"})
    assert r1.status_code == 201 and r1.json()["id"] == r2.json()["id"]
    rep = r1.json()
    assert rep["grounded"] and rep["narrator"] == "template" and rep["generation_ms"] > 0
    assert "no AI model" in rep["narrator_note"]
    md = client.get(f"/api/reports/{rep['id']}/markdown")
    assert md.status_code == 200 and "## Sources" in md.text and "Grounding check: PASSED" in md.text
    assert client.post(f"/api/reports/{rep['id']}/deliver", json={"confirm": True}).status_code == 409  # not approved
    ap = client.post(f"/api/reports/{rep['id']}/approve", json={"approved_by": "Dana (CFO)"})
    assert ap.status_code == 200 and ap.json()["status"] == "approved"
    assert client.post(f"/api/reports/{rep['id']}/approve", json={"approved_by": "Dana (CFO)"}).status_code == 409
    assert client.post(f"/api/reports/{rep['id']}/deliver", json={}).status_code == 400  # needs confirm=true
    d = client.post(f"/api/reports/{rep['id']}/deliver", json={"confirm": True})
    assert d.status_code == 409 and "REPORT_WEBHOOK_URL" in d.json()["detail"]  # external writes off by default
    assert client.post("/api/reports", json={"period_start": "2030-01-01", "period_end": "2030-01-31"}).status_code == 422
    assert client.post("/api/reports", json={"period_start": "2026-06-09", "period_end": "2026-06-01"}).status_code == 422
    assert len(client.get("/api/reports").json()) == 1


def test_schedule_preview_and_dst_aware_run_times(client):
    upload(client, sales_csv(sales_rows(40)))
    p = client.get("/api/schedules/weekly/preview").json()
    assert p["delivery"]["enabled"] is False and p["preview"]["grounding"]["grounded"]
    assert p["preview"]["period_start"] == "2026-06-01" and p["preview"]["period_end"] == "2026-06-07"
    assert client.get("/api/schedules/hourly/preview").status_code == 404
    runs = next_runs("weekly", "America/Toronto", datetime(2027, 3, 3, tzinfo=timezone.utc), 3)
    # 08:00 Toronto is 13:00 UTC before the DST switch on 14 March 2027 and 12:00 UTC after it
    assert [r["run_at_utc"][11:16] for r in runs] == ["13:00", "12:00", "12:00"]  # Mon 8 Mar (EST), 15 and 22 Mar (EDT)
    monthly = next_runs("monthly", "America/Toronto", datetime(2026, 12, 15, tzinfo=timezone.utc), 2)
    assert monthly[0]["period_start"] == "2026-12-01" and monthly[1]["period_start"] == "2027-01-01"


def test_meta_overview_freshness(client):
    m = client.get("/api/meta").json()
    assert m["mode"] == "demo" and m["llm_enabled"] is False and "fictional" in m["data_label"]
    f = client.get("/api/freshness").json()
    assert {x["status"] for x in f} == {"no_data"}
    upload(client, sales_csv(sales_rows(2)))
    f = {x["source"]: x for x in client.get("/api/freshness").json()}
    assert f["sales"]["status"] == "stale" and f["sales"]["lag_hours"] > 36
    o = client.get("/api/overview").json()
    assert o["datasets"] == 1 and o["rows_total"] == 6
