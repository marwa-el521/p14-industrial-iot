from unittest.mock import MagicMock, call

from common.config import MACHINE_IDS
from common.models import Measurement, Alert
from storage.redis_store import RedisStateStore


def _make_store():
    """Crée un RedisStateStore relié à un faux client Redis (MagicMock)."""
    fake_redis = MagicMock()
    # Faux pipeline renvoyé par "with client.pipeline(...) as pipe:"
    fake_pipe = MagicMock()
    fake_redis.pipeline.return_value.__enter__.return_value = fake_pipe
    return RedisStateStore(fake_redis), fake_redis, fake_pipe


def test_get_state():
    store, fake_redis, _ = _make_store()

    # Cas 1 : machine existante -> le Hash est renvoyé tel quel
    fake_redis.hgetall.return_value = {"machine_id": "M05", "temperature": "95.0", "in_alert": "1"}
    state = store.get_state("M05")

    fake_redis.hgetall.assert_called_once_with("machine:M05")
    assert state == {"machine_id": "M05", "temperature": "95.0", "in_alert": "1"}

    # Cas 2 : machine sans donnée -> Redis renvoie {} et get_state renvoie None
    fake_redis.hgetall.return_value = {}
    assert store.get_state("M02") is None
    fake_redis.hgetall.assert_called_with("machine:M02")


def test_update_state():
    store, fake_redis, fake_pipe = _make_store()
    m = Measurement("M05", "2026-12-03T09:00:00Z", 95.0, 5.0, 2.0, "RUNNING")

    # Cas 1 : machine en alerte
    store.update_state(m, "1000-0", in_alert=True)

    # Pipeline transactionnel (MULTI/EXEC)
    fake_redis.pipeline.assert_called_with(transaction=True)
    fake_pipe.hset.assert_called_once_with(
        "machine:M05",
        mapping={
            "machine_id": "M05",
            "measured_at": "2026-12-03T09:00:00Z",
            "temperature": "95.0",
            "pressure": "5.0",
            "vibration": "2.0",
            "status": "RUNNING",
            "in_alert": "1",
            "last_stream_id": "1000-0",
        },
    )
    fake_pipe.sadd.assert_called_once_with("machines:alert", "M05")
    fake_pipe.srem.assert_not_called()
    fake_pipe.execute.assert_called_once()
    # Les écritures passent par le pipeline, pas directement par le client
    fake_redis.hset.assert_not_called()

    # Cas 2 : retour à la normale -> in_alert = "0" et retrait du Set
    fake_pipe.reset_mock()
    store.update_state(m, "1001-0", in_alert=False)

    mapping = fake_pipe.hset.call_args.kwargs["mapping"]
    assert mapping["in_alert"] == "0"
    assert mapping["last_stream_id"] == "1001-0"
    fake_pipe.srem.assert_called_once_with("machines:alert", "M05")
    fake_pipe.sadd.assert_not_called()
    fake_pipe.execute.assert_called_once()


def test_get_all_states():
    store, fake_redis, fake_pipe = _make_store()

    # 20 résultats : seules M01 et M05 ont des données
    results = [{} for _ in MACHINE_IDS]
    results[0] = {"machine_id": "M01", "in_alert": "0"}
    results[4] = {"machine_id": "M05", "in_alert": "1"}
    fake_pipe.execute.return_value = results

    states = store.get_all_states()

    # Pipeline simple (non transactionnel) pour regrouper les 20 lectures
    fake_redis.pipeline.assert_called_once_with(transaction=False)
    expected_calls = [call(f"machine:{mid}") for mid in MACHINE_IDS]
    assert fake_pipe.hgetall.call_args_list == expected_calls
    fake_pipe.execute.assert_called_once()

    # Les Hash vides sont ignorés
    assert states == [
        {"machine_id": "M01", "in_alert": "0"},
        {"machine_id": "M05", "in_alert": "1"},
    ]


def test_incr_stat():
    store, fake_redis, _ = _make_store()

    store.incr_stat("processed")
    store.incr_stat("alerts")

    assert fake_redis.hincrby.call_args_list == [
        call("stats", "processed", 1),
        call("stats", "alerts", 1),
    ]


def test_push_alert():
    store, fake_redis, _ = _make_store()
    alert = Alert("1000-0-temperature", "M05", "2026-12-03T09:00:00Z",
                  "temperature", 95.0, 85.0, "1000-0")

    store.push_alert(alert)

    # Toutes les valeurs sont converties en chaînes pour XADD
    fake_redis.xadd.assert_called_once_with(
        "stream:alerts",
        {
            "alert_id": "1000-0-temperature",
            "machine_id": "M05",
            "alert_time": "2026-12-03T09:00:00Z",
            "sensor_type": "temperature",
            "value": "95.0",
            "threshold": "85.0",
            "stream_id": "1000-0",
        },
    )


def test_recent_alerts():
    store, fake_redis, _ = _make_store()

    # XREVRANGE renvoie des tuples (id, champs), du plus récent au plus ancien
    fake_redis.xrevrange.return_value = [
        ("1001-0", {"machine_id": "M05", "sensor_type": "temperature"}),
        ("1000-0", {"machine_id": "M03", "sensor_type": "pressure"}),
    ]

    alerts = store.recent_alerts(2)

    fake_redis.xrevrange.assert_called_once_with("stream:alerts", count=2)
    assert alerts == [
        {"id": "1001-0", "machine_id": "M05", "sensor_type": "temperature"},
        {"id": "1000-0", "machine_id": "M03", "sensor_type": "pressure"},
    ]

    # n <= 0 -> liste vide, sans interroger Redis
    fake_redis.xrevrange.reset_mock()
    assert store.recent_alerts(0) == []
    fake_redis.xrevrange.assert_not_called()
