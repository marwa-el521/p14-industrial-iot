from unittest.mock import MagicMock
from ingestion.consumer import process_message
from storage.fake_history_store import FakeHistoryStore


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

    # Vérifie que l'état, les stats et l'historique ont été mis à jour
    fake_state.update_state.assert_called_once()
    fake_state.incr_stat.assert_any_call("processed")
    fake_state.incr_stat.assert_any_call("alerts")
    assert len(fake_history.get_history("M05", "2026-12-03")) == 1
    assert len(fake_history.get_alerts("2026-12-03")) == 1

    # Vérifie que XACK a bien été appelé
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
    # Le message invalide doit aussi être acquitté pour ne pas bloquer XPENDING
    fake_redis.xack.assert_called_once_with("stream:sensor_data", "ingestion_group", "1001-0")
