"""Security: role-based auth in production mode, headers, limits, error hygiene."""
import pytest
from conftest import sales_csv
from fastapi.testclient import TestClient

from app.config import get_settings

ADMIN = {"X-API-Key": "admin-test-key-not-real"}
VIEWER = {"X-API-Key": "viewer-test-key-not-real"}


@pytest.fixture
def prod_client(monkeypatch, clean_db):
    monkeypatch.setenv("APP_MODE", "production")
    monkeypatch.setenv("ADMIN_API_KEY", "admin-test-key-not-real")
    monkeypatch.setenv("VIEWER_API_KEY", "viewer-test-key-not-real")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


def test_production_requires_api_key(prod_client):
    assert prod_client.get("/api/health").status_code == 200
    assert prod_client.get("/api/kpis").status_code == 401
    assert prod_client.get("/api/kpis", headers={"X-API-Key": "wrong"}).status_code == 401
    assert prod_client.get("/api/kpis", headers=VIEWER).status_code == 200


def test_viewer_is_read_only(prod_client):
    files = {"file": ("s.csv", sales_csv(["V-1,2026-05-01T10:00:00Z,North,online,apparel,1,1.00,0,false"]), "text/csv")}
    assert prod_client.post("/api/datasets/import", files=files, data={"kind": "sales_orders"}, headers=VIEWER).status_code == 403
    assert prod_client.post("/api/reports", json={"period_start": "2026-05-01", "period_end": "2026-05-01"},
                            headers=VIEWER).status_code == 403
    assert prod_client.post("/api/kpis/orders/thresholds", json={"changed_by": "me"}, headers=VIEWER).status_code == 403
    assert prod_client.post("/api/datasets/import", files=files, data={"kind": "sales_orders"}, headers=ADMIN).status_code == 201


def test_demo_seed_disabled_in_production(prod_client):
    assert prod_client.post("/api/demo/seed", headers=ADMIN).status_code == 403


def test_production_without_admin_key_fails_closed(monkeypatch, clean_db):
    monkeypatch.setenv("APP_MODE", "production")
    monkeypatch.setenv("ADMIN_API_KEY", "")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        assert c.get("/api/kpis", headers={"X-API-Key": "anything"}).status_code == 503
    get_settings.cache_clear()


def test_security_headers_and_body_limit(client, monkeypatch):
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    big = client.post("/api/reports", content=b"x" * 10, headers={"Content-Length": str(50_000_000),
                                                                   "Content-Type": "application/json"})
    assert big.status_code == 413


def test_validation_errors_do_not_echo_input(client):
    r = client.post("/api/reports", json={"period_start": "not-a-date<script>", "period_end": "2026-01-01"})
    assert r.status_code == 422 and "<script>" not in r.text
