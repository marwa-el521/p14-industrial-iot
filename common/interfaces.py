from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
from common.models import Measurement, Alert


class StateStore(ABC):
    """Interface du stockage temps réel Redis (implémentée par Étudiant B)."""

    @abstractmethod
    def get_state(self, machine_id: str) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    def update_state(self, measure: Measurement, stream_id: str, in_alert: bool) -> None:
        pass

    @abstractmethod
    def get_all_states(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def incr_stat(self, name: str) -> None:
        pass

    @abstractmethod
    def push_alert(self, alert: Alert) -> None:
        pass

    @abstractmethod
    def recent_alerts(self, n: int = 20) -> List[Dict[str, Any]]:
        pass


class HistoryStore(ABC):
    """Interface du stockage historique (Fake par A, Cassandra par B)."""

    @abstractmethod
    def save_measurement(self, measure: Measurement, stream_id: str) -> None:
        pass

    @abstractmethod
    def save_alert(self, alert: Alert) -> None:
        pass

    @abstractmethod
    def get_alerts(self, day: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def get_history(
        self,
        machine_id: str,
        day: str,
        start: Optional[str] = None,
        end: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        pass
