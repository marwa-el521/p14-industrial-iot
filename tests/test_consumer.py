from unittest.mock import MagicMock, patch
from ingestion.consumer import build_stores, process_message, reclaim_pending_messages
from storage.cassandra_store import CassandraHistoryStore
from storage.redis_store import RedisStateStore
from tests.fake_history_store import FakeHistoryStore


def test_build_stores_uses_redis_and_cassandra_only():
    with patch("storage.cassandra_store.connection") as connection:
        state_store, history_store = build_stores(MagicMock())

    assert isinstance(state_store, RedisStateStore)
    assert isinstance(history_store, CassandraHistoryStore)
    connection.assert_not_called()  # Aucune connexion avant la première requête


def test_process_valid_and_alert_message():
    fake_redis = MagicMock()
    fake_state = MagicMock()
    fake_history = FakeHistoryStore()

    raw_alert_msg = {
        "machine_id": "M05",
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "95.0",
        "pressure": "5.0",
        "vibration": "2.0",
        "status": "RUNNING",
    }

    process_message(fake_redis, fake_state, fake_history, "1000-0", raw_alert_msg)

    fake_state.update_state.assert_called_once()
    fake_state.incr_stat.assert_any_call("processed")
    fake_state.incr_stat.assert_any_call("alerts")
    assert len(fake_history.get_history("M05", "2026-12-03")) == 1
    assert len(fake_history.get_alerts("2026-12-03")) == 1
    fake_redis.xack.assert_called_once_with("stream:sensor_data", "ingestion_group", "1000-0")


def test_process_invalid_message_rejected_and_acked():
    fake_redis = MagicMock()
    fake_state = MagicMock()
    fake_history = FakeHistoryStore()

    raw_invalid_msg = {
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "abc",
        "pressure": "5.0",
        "vibration": "2.0",
        "status": "RUNNING",
    }

    process_message(fake_redis, fake_state, fake_history, "1001-0", raw_invalid_msg)

    fake_state.incr_stat.assert_called_once_with("rejected")
    fake_state.update_state.assert_not_called()
    fake_redis.xack.assert_called_once_with("stream:sensor_data", "ingestion_group", "1001-0")


def test_reclaim_pending_messages_after_crash():
    fake_redis = MagicMock()
    fake_state = MagicMock()
    fake_history = FakeHistoryStore()

    stuck_msg = {
        "machine_id": "M08",
        "measured_at": "2026-12-03T12:00:00Z",
        "temperature": "74.0",
        "pressure": "5.1",
        "vibration": "2.3",
        "status": "RUNNING",
    }
    fake_redis.xautoclaim.return_value = ("0-0", [("1700000000000-0", stuck_msg)], [])

    count = reclaim_pending_messages(fake_redis, fake_state, fake_history, min_idle_ms=1000)

    assert count == 1
    assert len(fake_history.get_history("M08", "2026-12-03")) == 1
    fake_redis.xack.assert_called_once_with("stream:sensor_data", "ingestion_group", "1700000000000-0")
