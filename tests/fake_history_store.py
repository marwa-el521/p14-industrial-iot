from typing import Dict, List, Any, Optional

from common.interfaces import HistoryStore
from common.models import Measurement, Alert


class FakeHistoryStore(HistoryStore):
    """
    Implémentation en mémoire de HistoryStore, réservée aux tests unitaires.
    Les données sont propres à l'instance : elles ne sont ni persistées, ni partagées entre processus.
    """

    def __init__(self) -> None:
        # Dictionnaires indexés par ID unique pour éviter tout doublon (idempotence)
        self._measurements: Dict[str, Dict[str, Any]] = {}
        self._alerts: Dict[str, Dict[str, Any]] = {}

    def save_measurement(self, measure: Measurement, stream_id: str) -> None:
        """Enregistre ou met à jour une mesure en mémoire (indexée par stream_id)."""
        day = measure.measured_at[:10]  # Extrait "YYYY-MM-DD" depuis ISO 8601
        self._measurements[stream_id] = {
            "machine_id": measure.machine_id,
            "day": day,
            "measured_at": measure.measured_at,
            "stream_id": stream_id,
            "temperature": measure.temperature,
            "pressure": measure.pressure,
            "vibration": measure.vibration,
            "status": measure.status,
        }

    def save_alert(self, alert: Alert) -> None:
        """Enregistre ou met à jour une alerte en mémoire (indexée par alert_id)."""
        day = alert.alert_time[:10]
        row = alert.to_dict()
        row["day"] = day
        self._alerts[alert.alert_id] = row

    def get_alerts(self, day: str) -> List[Dict[str, Any]]:
        """Retourne toutes les alertes d'un jour donné, triées de la plus récente à la plus ancienne."""
        results = [
            alert for alert in self._alerts.values()
            if alert["day"] == day
        ]
        results.sort(key=lambda item: item["alert_time"], reverse=True)
        return results

    def get_history(
        self,
        machine_id: str,
        day: str,
        start: Optional[str] = None,
        end: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Retourne l'historique d'une machine pour un jour donné, trié par measured_at DESC."""
        results = []
        for row in self._measurements.values():
            if row["machine_id"] != machine_id or row["day"] != day:
                continue
            if start and row["measured_at"] < start:
                continue
            if end and row["measured_at"] > end:
                continue
            results.append(row)

        # Tri décroissant par date (identique à Cassandra : measured_at DESC)
        results.sort(key=lambda item: item["measured_at"], reverse=True)
        return results[:limit]
