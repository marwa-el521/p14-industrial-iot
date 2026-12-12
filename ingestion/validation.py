import math
from datetime import datetime
from typing import Dict, Any

from common.config import MACHINE_IDS
from common.models import Measurement, VALID_STATUSES

# Liste des 6 champs obligatoires définis dans le contrat (Section 3.A)
REQUIRED_FIELDS = {
    "machine_id",
    "measured_at",
    "temperature",
    "pressure",
    "vibration",
    "status",
}


class ValidationError(Exception):
    """Erreur levée lorsqu'une mesure reçue est invalide ou incomplète."""
    pass


def _parse_float(value: Any, field_name: str) -> float:
    """Convertit une valeur en float et vérifie qu'il s'agit d'un vrai nombre fini."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"Champ '{field_name}' invalide (nombre attendu, reçu: {value!r})")

    if math.isnan(number) or math.isinf(number):
        raise ValidationError(f"Champ '{field_name}' ne peut pas être NaN ou Inf")

    return number


def validate_measurement(raw_data: Dict[str, Any]) -> Measurement:
    """
    Vérifie un dictionnaire brut issu de Redis Stream.
    Retourne un objet Measurement valide, ou lève ValidationError.
    """
    if not isinstance(raw_data, dict) or not raw_data:
        raise ValidationError("Message vide ou format incorrect")

    # 1. Vérifier que tous les champs obligatoires sont présents
    missing_fields = REQUIRED_FIELDS - set(raw_data.keys())
    if missing_fields:
        raise ValidationError(f"Champs manquants: {sorted(missing_fields)}")

    # 2. Vérifier machine_id (M01 à M20)
    machine_id = str(raw_data["machine_id"]).strip()
    if machine_id not in MACHINE_IDS:
        raise ValidationError(f"machine_id inconnu: {machine_id!r}")

    # 3. Vérifier measured_at (format ISO 8601 UTC)
    measured_at = str(raw_data["measured_at"]).strip()
    if not measured_at:
        raise ValidationError("Champ 'measured_at' vide")
    try:
        datetime.fromisoformat(measured_at.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(f"Format de date ISO 8601 invalide: {measured_at!r}")

    # 4. Vérifier et convertir les 3 capteurs en float
    temperature = _parse_float(raw_data["temperature"], "temperature")
    pressure = _parse_float(raw_data["pressure"], "pressure")
    vibration = _parse_float(raw_data["vibration"], "vibration")

    # 5. Vérifier status (RUNNING ou STOPPED)
    status = str(raw_data["status"]).strip()
    if status not in VALID_STATUSES:
        raise ValidationError(f"Statut invalide: {status!r}")

    # Tout est valide : on retourne l'objet propre Measurement
    return Measurement(
        machine_id=machine_id,
        measured_at=measured_at,
        temperature=temperature,
        pressure=pressure,
        vibration=vibration,
        status=status,
    )
