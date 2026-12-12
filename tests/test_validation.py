import pytest
from ingestion.validation import validate_measurement, ValidationError


def test_valid_measurement():
    raw = {
        "machine_id": "M01",
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "72.5",
        "pressure": "5.2",
        "vibration": "2.1",
        "status": "RUNNING",
    }
    result = validate_measurement(raw)
    assert result.machine_id == "M01"
    assert result.temperature == 72.5
    assert isinstance(result.temperature, float)


def test_missing_machine_id():
    raw = {
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "72.5",
        "pressure": "5.2",
        "vibration": "2.1",
        "status": "RUNNING",
    }
    with pytest.raises(ValidationError):
        validate_measurement(raw)


def test_invalid_temperature_text():
    raw = {
        "machine_id": "M01",
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "abc",
        "pressure": "5.2",
        "vibration": "2.1",
        "status": "RUNNING",
    }
    with pytest.raises(ValidationError):
        validate_measurement(raw)


def test_unknown_machine():
    raw = {
        "machine_id": "M99",
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "72.5",
        "pressure": "5.2",
        "vibration": "2.1",
        "status": "RUNNING",
    }
    with pytest.raises(ValidationError):
        validate_measurement(raw)


def test_invalid_status():
    raw = {
        "machine_id": "M01",
        "measured_at": "2026-12-03T09:00:00Z",
        "temperature": "72.5",
        "pressure": "5.2",
        "vibration": "2.1",
        "status": "BROKEN",
    }
    with pytest.raises(ValidationError):
        validate_measurement(raw)
