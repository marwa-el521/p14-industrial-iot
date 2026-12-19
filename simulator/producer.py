import argparse
import random
import time
from datetime import datetime, timezone
import redis

from common.config import (
    REDIS_HOST,
    REDIS_PORT,
    REDIS_PASSWORD,
    STREAM_SENSOR_DATA,
    MACHINE_IDS,
)
from common.thresholds import (
    TEMP_NORMAL_MIN,
    TEMP_NORMAL_MAX,
    PRESSURE_NORMAL_MIN,
    PRESSURE_NORMAL_MAX,
    VIBRATION_NORMAL_MIN,
    VIBRATION_NORMAL_MAX,
)
from common.models import Measurement


def get_redis_client() -> redis.Redis:
    """Crée et retourne une connexion au serveur Redis."""
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        decode_responses=True,
    )


def generate_normal_measurement(machine_id: str) -> dict:
    """Génère une mesure conforme à docs/contracts.md, dans les plages normales de common/thresholds.py."""
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    measure = Measurement(
        machine_id=machine_id,
        measured_at=now_utc,
        temperature=round(random.uniform(TEMP_NORMAL_MIN, TEMP_NORMAL_MAX), 2),
        pressure=round(random.uniform(PRESSURE_NORMAL_MIN, PRESSURE_NORMAL_MAX), 2),
        vibration=round(random.uniform(VIBRATION_NORMAL_MIN, VIBRATION_NORMAL_MAX), 2),
        status=random.choices(["RUNNING", "STOPPED"], weights=[90, 10])[0],
    )
    return measure.to_stream_dict()


def generate_anomaly_measurement(machine_id: str) -> dict:
    """Génère une mesure avec une anomalie de température (> 85 °C)."""
    data = generate_normal_measurement(machine_id)
    data["temperature"] = "95.0"  # Dépasse le seuil critique de 85.0 °C
    data["status"] = "RUNNING"
    return data


def generate_invalid_measurement() -> dict:
    """Génère volontairement une donnée invalide pour tester la validation."""
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        # machine_id volontairement absent
        "measured_at": now_utc,
        "temperature": "abc",  # Texte invalide au lieu d'un nombre
        "pressure": "5.0",
        "vibration": "2.0",
        "status": "RUNNING",
    }


def run_simulator(count: int, interval: float, anomaly_machine: str | None, inject_invalid: bool) -> None:
    """Boucle principale d'envoi des mesures vers Redis Stream avec XADD."""
    client = get_redis_client()
    print(f"Démarrage du simulateur vers '{STREAM_SENSOR_DATA}' ({count} messages)...")

    for i in range(count):
        # Choisit la machine en boucle : M01, M02, ..., M20, puis recommence à M01
        machine_id = MACHINE_IDS[i % len(MACHINE_IDS)]

        if inject_invalid and i == 0:
            payload = generate_invalid_measurement()
            tag = "[INVALIDE]"
        elif anomaly_machine and machine_id == anomaly_machine:
            payload = generate_anomaly_measurement(machine_id)
            tag = "[ANOMALIE]"
        else:
            payload = generate_normal_measurement(machine_id)
            tag = "[NORMAL]"

        # Envoi dans Redis Stream via XADD
        stream_id = client.xadd(STREAM_SENSOR_DATA, payload)
        print(f"{i + 1}/{count} {tag} ID={stream_id} -> {payload}")

        if interval > 0:
            time.sleep(interval)

    print("Simulation terminée avec succès.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulateur IoT industriel P14 (M01 à M20)")
    parser.add_argument("--count", type=int, default=20, help="Nombre de mesures à envoyer (défaut: 20)")
    parser.add_argument("--interval", type=float, default=0.0, help="Pause en secondes entre chaque envoi (défaut: 0.0)")
    parser.add_argument("--inject-anomaly", nargs="?", const="M05", default=None, help="Injecter une anomalie sur une machine (ex: M05)")
    parser.add_argument("--inject-invalid", action="store_true", help="Injecter une mesure invalide")

    args = parser.parse_args()
    run_simulator(
        count=args.count,
        interval=args.interval,
        anomaly_machine=args.inject_anomaly,
        inject_invalid=args.inject_invalid,
    )
