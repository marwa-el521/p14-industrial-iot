from common.models import Measurement, Alert
from storage.fake_history_store import FakeHistoryStore


def test_save_and_get_history():
    store = FakeHistoryStore()
    m1 = Measurement("M01", "2026-12-03T09:00:00Z", 70.0, 5.0, 2.0, "RUNNING")
    m2 = Measurement("M01", "2026-12-03T10:00:00Z", 75.0, 5.1, 2.2, "RUNNING")
    m3 = Measurement("M02", "2026-12-03T10:00:00Z", 68.0, 4.9, 1.8, "RUNNING")

    store.save_measurement(m1, "1000-0")
    store.save_measurement(m2, "1001-0")
    store.save_measurement(m3, "1002-0")

    history_m01 = store.get_history("M01", "2026-12-03")
    assert len(history_m01) == 2
    # Vérifie le tri décroissant (10h00 avant 09h00)
    assert history_m01[0]["measured_at"] == "2026-12-03T10:00:00Z"
    assert history_m01[1]["measured_at"] == "2026-12-03T09:00:00Z"


def test_idempotence_same_stream_id():
    store = FakeHistoryStore()
    m1 = Measurement("M01", "2026-12-03T09:00:00Z", 70.0, 5.0, 2.0, "RUNNING")

    # On sauvegarde deux fois avec le même stream_id (simulation de reprise après crash)
    store.save_measurement(m1, "1000-0")
    store.save_measurement(m1, "1000-0")

    history = store.get_history("M01", "2026-12-03")
    assert len(history) == 1  # Aucun doublon !


def test_history_time_filter_and_limit():
    store = FakeHistoryStore()
    for hour in ["08", "09", "10", "11"]:
        m = Measurement("M01", f"2026-12-03T{hour}:00:00Z", 70.0, 5.0, 2.0, "RUNNING")
        store.save_measurement(m, f"10{hour}-0")

    filtered = store.get_history(
        "M01", "2026-12-03", start="2026-12-03T09:00:00Z", end="2026-12-03T10:00:00Z"
    )
    assert len(filtered) == 2

    limited = store.get_history("M01", "2026-12-03", limit=1)
    assert len(limited) == 1


def test_save_and_get_alerts():
    store = FakeHistoryStore()
    alert = Alert(
        alert_id="2000-0-temperature",
        machine_id="M05",
        alert_time="2026-12-03T11:30:00Z",
        sensor_type="temperature",
        value=95.0,
        threshold=85.0,
        stream_id="2000-0",
    )
    store.save_alert(alert)

    alerts = store.get_alerts("2026-12-03")
    assert len(alerts) == 1
    assert alerts[0]["machine_id"] == "M05"
    assert alerts[0]["value"] == 95.0
