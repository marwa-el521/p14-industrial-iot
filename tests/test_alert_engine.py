from common.models import Measurement
from ingestion.alert_engine import check_alerts


def test_no_alert_normal_values():
    m = Measurement("M01", "2026-12-03T09:00:00Z", 72.5, 5.2, 2.1, "RUNNING")
    alerts = check_alerts(m, "1733216400000-0")
    assert alerts == []


def test_high_temperature_alert():
    m = Measurement("M05", "2026-12-03T09:00:00Z", 95.0, 5.0, 2.0, "RUNNING")
    alerts = check_alerts(m, "1733216400000-1")
    assert len(alerts) == 1
    assert alerts[0].sensor_type == "temperature"
    assert alerts[0].value == 95.0
    assert alerts[0].threshold == 85.0
    assert alerts[0].machine_id == "M05"


def test_low_pressure_alert():
    m = Measurement("M02", "2026-12-03T09:00:00Z", 70.0, 2.5, 2.0, "RUNNING")
    alerts = check_alerts(m, "1733216400000-2")
    assert len(alerts) == 1
    assert alerts[0].sensor_type == "pressure"
    assert alerts[0].threshold == 3.0


def test_high_pressure_alert():
    m = Measurement("M03", "2026-12-03T09:00:00Z", 70.0, 7.8, 2.0, "RUNNING")
    alerts = check_alerts(m, "1733216400000-3")
    assert len(alerts) == 1
    assert alerts[0].sensor_type == "pressure"
    assert alerts[0].threshold == 7.0


def test_high_vibration_alert():
    m = Measurement("M04", "2026-12-03T09:00:00Z", 70.0, 5.0, 6.8, "RUNNING")
    alerts = check_alerts(m, "1733216400000-4")
    assert len(alerts) == 1
    assert alerts[0].sensor_type == "vibration"
    assert alerts[0].threshold == 6.0


def test_multiple_alerts_simultaneously():
    m = Measurement("M10", "2026-12-03T09:00:00Z", 90.0, 5.0, 7.2, "RUNNING")
    alerts = check_alerts(m, "1733216400000-5")
    assert len(alerts) == 2
    sensor_types = {a.sensor_type for a in alerts}
    assert sensor_types == {"temperature", "vibration"}
