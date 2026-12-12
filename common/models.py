from dataclasses import dataclass, asdict
from typing import Dict, Any

# Statuts autorisés pour une machine
VALID_STATUSES = {"RUNNING", "STOPPED"}


@dataclass
class Measurement:
    """Représente une mesure industrielle validée."""
    machine_id: str       # Ex: "M01"
    measured_at: str      # Format ISO 8601 UTC, ex: "2026-12-03T09:00:00Z"
    temperature: float    # En °C
    pressure: float       # En bar
    vibration: float      # En mm/s
    status: str           # "RUNNING" ou "STOPPED"

    def to_stream_dict(self) -> Dict[str, str]:
        """Convertit la mesure en dictionnaire de chaînes pour Redis XADD."""
        return {
            "machine_id": self.machine_id,
            "measured_at": self.measured_at,
            "temperature": str(self.temperature),
            "pressure": str(self.pressure),
            "vibration": str(self.vibration),
            "status": self.status,
        }


@dataclass
class Alert:
    """Représente une anomalie détectée sur un capteur."""
    alert_id: str         # Identifiant unique de l'alerte
    machine_id: str       # Ex: "M05"
    alert_time: str       # Horodatage ISO 8601 UTC
    sensor_type: str      # "temperature", "pressure" ou "vibration"
    value: float          # Valeur mesurée ayant déclenché l'alerte
    threshold: float      # Seuil dépassé (ex: 85.0)
    stream_id: str        # ID du message Redis Stream d'origine

    def to_dict(self) -> Dict[str, Any]:
        """Convertit l'alerte en dictionnaire standard."""
        return asdict(self)
