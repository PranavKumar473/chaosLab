import pytest

import app as shop_app


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    shop_app.READY = True
    shop_app.LIVE = True
    shop_app.REQUEST_COUNTS.clear()
    monkeypatch.setenv("CHAOS_ENABLED", "true")
    yield
    shop_app.READY = True
    shop_app.LIVE = True
    shop_app.REQUEST_COUNTS.clear()


@pytest.fixture
def client():
    shop_app.app.config["TESTING"] = True
    with shop_app.app.test_client() as test_client:
        yield test_client


def test_index(client):
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["service"] == "shop-api"
    assert "pod" in data
    assert "version" in data


def test_healthz_and_break_liveness(client):
    assert client.get("/healthz").status_code == 200
    assert client.post("/chaos/break-liveness").status_code == 200
    assert client.get("/healthz").status_code == 500


def test_ready_and_toggle_ready(client):
    assert client.get("/ready").status_code == 200
    assert client.post("/chaos/toggle-ready").status_code == 200
    assert client.get("/ready").status_code == 503
    assert client.post("/chaos/toggle-ready").status_code == 200
    assert client.get("/ready").status_code == 200


def test_metrics(client):
    client.get("/")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "shop_requests_total" in resp.get_data(as_text=True)


def test_chaos_disabled_returns_403(client, monkeypatch):
    monkeypatch.setenv("CHAOS_ENABLED", "false")
    resp = client.post("/chaos/toggle-ready")
    assert resp.status_code == 403
    assert resp.get_json()["error"] == "chaos disabled"
