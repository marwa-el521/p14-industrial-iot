from typing import List

from common.models import Measurement, Alert
from common.thresholds import (
    TEMP_ALERT_MAX,
    PRESSURE_ALERT_MIN,
    PRESSURE_ALERT_MAX,
    VIBRATION_ALERT_MAX,
)


def check_alerts(measure: Measurement, stream_id: str) -> List[Alert]:
    """
    Compare une mesure validée aux seuils d'alerte du contrat.
    Retourne la liste des alertes déclenchées (vide si aucune anomalie).
    """
    alerts: List[Alert] = []

    # 1. Contrôle de la température (> 85.0 °C)
    if measure.temperature > TEMP_ALERT_MAX:
        alerts.append(
            Alert(
                alert_id=f"{stream_id}-temperature",
                machine_id=measure.machine_id,
                alert_time=measure.measured_at,
                sensor_type="temperature",
                value=measure.temperature,
                threshold=TEMP_ALERT_MAX,
                stream_id=stream_id,
            )
        )

    # 2. Contrôle de la pression (< 3.0 bar ou > 7.0 bar)
    if measure.pressure < PRESSURE_ALERT_MIN:
        alerts.append(
            Alert(
                alert_id=f"{stream_id}-pressure",
                machine_id=measure.machine_id,
                alert_time=measure.measured_at,
                sensor_type="pressure",
                value=measure.pressure,
                threshold=PRESSURE_ALERT_MIN,
                stream_id=stream_id,
            )
        )
    elif measure.pressure > PRESSURE_ALERT_MAX:
        alerts.append(
            Alert(
                alert_id=f"{stream_id}-pressure",
                machine_id=measure.machine_id,
                alert_time=measure.measured_at,
                sensor_type="pressure",
                value=measure.pressure,
                threshold=PRESSURE_ALERT_MAX,
                stream_id=stream_id,
            )
        )

    # 3. Contrôle de la vibration (> 6.0 mm/s)
    if measure.vibration > VIBRATION_ALERT_MAX:
        alerts.append(
            Alert(
                alert_id=f"{stream_id}-vibration",
                machine_id=measure.machine_id,
                alert_time=measure.measured_at,
                sensor_type="vibration",
                value=measure.vibration,
                threshold=VIBRATION_ALERT_MAX,
                stream_id=stream_id,
            )
        )

    return alerts
