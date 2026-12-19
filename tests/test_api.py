from unittest.mock import MagicMock
import redis
from fastapi.testclient import TestClient

from api.main import app, get_dependencies
from common.models import Measurement, Alert
from tests.fake_history_store import FakeHistoryStore


def _setup_mock_dependencies():
    fake_redis = MagicMock()
    fake_redis.ping.return_value = True
    fake_redis.smembers.return_value = {"M05"}
    fake_redis.scard.return_value = 1
    fake_redis.hgetall.return_value = {"processed": "19", "rejected": "1", "alerts": "1"}

    fake_state = MagicMock()
    fake_state.get_all_states.return_value = [
        {"machine_id": "M01", "temperature": "72.0", "in_alert": "0"},
        {"machine_id": "M05", "temperature": "95.0", "in_alert": "1"},
    ]
    fake_state.get_state.side_effect = lambda mid: (
        {"machine_id": "M05", "temperature": "95.0", "in_alert": "1"} if mid == "M05" else None
    )
    fake_state.recent_alerts.return_value = [
        {"machine_id": "M05", "sensor_type": "temperature", "value": "95.0"}
    ]

    fake_history = FakeHistoryStore()
    m = Measurement("M05", "2026-12-03T09:00:00Z", 95.0, 5.0, 2.0, "RUNNING")
    fake_history.save_measurement(m, "1000-0")
    fake_history.save_alert(
        Alert("1000-0-temperature", "M05", "2026-12-03T09:00:00Z", "temperature", 95.0, 85.0, "1000-0")
    )

    app.dependency_overrides[get_dependencies] = lambda: (fake_redis, fake_state, fake_history)
    return fake_redis


def test_api_all_6_routes_success():
    _setup_mock_dependencies()
    client = TestClient(app)

    # 1. /health
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.json()["status"] == "ok"
    assert r1.json()["history_backend"] == "cassandra"

    # 2. /machines
    r2 = client.get("/machines")
    assert r2.status_code == 200
    assert r2.json()["count"] == 2

    # 3. /machines/M05
    r3 = client.get("/machines/M05")
    assert r3.status_code == 200
    assert r3.json()["machine_id"] == "M05"

    # 4. /history/M05
    r4 = client.get("/history/M05?day=2026-12-03")
    assert r4.status_code == 200
    assert r4.json()["count"] == 1

    # 5. /alerts
    r5 = client.get("/alerts")
    assert r5.status_code == 200
    assert r5.json()["active_machines"] == ["M05"]

    # 6. /stats
    r6 = client.get("/stats")
    assert r6.status_code == 200
    assert r6.json()["processed"] == 19
    assert r6.json()["machines_in_alert"] == 1

    app.dependency_overrides.clear()


def test_api_404_unknown_or_empty_machine():
    _setup_mock_dependencies()
    client = TestClient(app)

    # Machine inconnue M99 -> 404
    r_unknown = client.get("/machines/M99")
    assert r_unknown.status_code == 404

    # Machine valide M02 mais sans donnée enregistrée -> 404
    r_empty = client.get("/machines/M02")
    assert r_empty.status_code == 404

    app.dependency_overrides.clear()


def test_api_503_when_redis_down():
    fake_redis = _setup_mock_dependencies()
    fake_redis.ping.side_effect = redis.ConnectionError("Connection refused")
    fake_redis.hgetall.side_effect = redis.ConnectionError("Connection refused")
    client = TestClient(app)

    assert client.get("/health").status_code == 503
    assert client.get("/stats").status_code == 503

    app.dependency_overrides.clear()
