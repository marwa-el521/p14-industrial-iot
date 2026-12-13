import argparse
import time
from typing import Dict, List, Any, Optional
import redis

from common.config import (
    REDIS_HOST,
    REDIS_PORT,
    REDIS_PASSWORD,
    STREAM_SENSOR_DATA,
    CONSUMER_GROUP,
    CONSUMER_NAME,
    MACHINE_KEY_PREFIX,
    MACHINES_ALERT_SET,
    STATS_HASH,
    STREAM_ALERTS,
    HISTORY_BACKEND,
    MACHINE_IDS,
)
from common.interfaces import StateStore, HistoryStore
from common.models import Measurement, Alert
from ingestion.validation import validate_measurement, ValidationError
from ingestion.alert_engine import check_alerts


class _FallbackRedisStateStore(StateStore):
    """
    Adaptateur interne respectant le contrat StateStore (Section 3.C et 3.E).
    Utilisé automatiquement tant que storage/redis_store.py de l'Étudiant B n'est pas fusionné.
    """

    def __init__(self, client: redis.Redis) -> None:
        self.client = client

    def get_state(self, machine_id: str) -> Optional[Dict[str, Any]]:
        data = self.client.hgetall(f"{MACHINE_KEY_PREFIX}{machine_id}")
        return data if data else None

    def update_state(self, measure: Measurement, stream_id: str, in_alert: bool) -> None:
        key = f"{MACHINE_KEY_PREFIX}{measure.machine_id}"
        self.client.hset(
            key,
            mapping={
                "machine_id": measure.machine_id,
                "measured_at": measure.measured_at,
                "temperature": str(measure.temperature),
                "pressure": str(measure.pressure),
                "vibration": str(measure.vibration),
                "status": measure.status,
                "in_alert": "1" if in_alert else "0",
                "last_stream_id": stream_id,
            },
        )
        if in_alert:
            self.client.sadd(MACHINES_ALERT_SET, measure.machine_id)
        else:
            self.client.srem(MACHINES_ALERT_SET, measure.machine_id)

    def get_all_states(self) -> List[Dict[str, Any]]:
        states = []
        for mid in MACHINE_IDS:
            state = self.get_state(mid)
            if state:
                states.append(state)
        return states

    def incr_stat(self, name: str) -> None:
        self.client.hincrby(STATS_HASH, name, 1)

    def push_alert(self, alert: Alert) -> None:
        payload = {k: str(v) for k, v in alert.to_dict().items()}
        self.client.xadd(STREAM_ALERTS, payload)

    def recent_alerts(self, n: int = 20) -> List[Dict[str, Any]]:
        entries = self.client.xrevrange(STREAM_ALERTS, count=n)
        return [{"id": msg_id, **fields} for msg_id, fields in entries]


def get_redis_client() -> redis.Redis:
    """Crée une connexion au serveur Redis."""
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        decode_responses=True,
    )


def build_stores(client: redis.Redis) -> tuple[StateStore, HistoryStore]:
    """Instancie le StateStore (Redis) et le HistoryStore (Fake ou Cassandra)."""
    try:
        from storage.redis_store import RedisStateStore
        state_store: StateStore = RedisStateStore(client)
    except ImportError:
        state_store = _FallbackRedisStateStore(client)

    if HISTORY_BACKEND == "cassandra":
        from storage.cassandra_store import CassandraHistoryStore
        history_store: HistoryStore = CassandraHistoryStore()
    else:
        from storage.fake_history_store import FakeHistoryStore
        history_store = FakeHistoryStore()

    return state_store, history_store


def ensure_consumer_group(client: redis.Redis) -> None:
    """Crée le Consumer Group sur le Stream s'il n'existe pas encore."""
    try:
        client.xgroup_create(
            name=STREAM_SENSOR_DATA,
            groupname=CONSUMER_GROUP,
            id="0",
            mkstream=True,
        )
        print(f"Consumer group '{CONSUMER_GROUP}' créé sur '{STREAM_SENSOR_DATA}'.")
    except redis.exceptions.ResponseError as exc:
        if "BUSYGROUP" in str(exc):
            pass
        else:
            raise


def process_message(
    client: redis.Redis,
    state_store: StateStore,
    history_store: HistoryStore,
    stream_id: str,
    raw_data: Dict[str, Any],
) -> None:
    """
    Traite un message individuel :
    1. Validation -> si invalide, incrémente rejected + XACK
    2. Détection d'alertes
    3. Écriture état actuel (Redis) + historique (Fake/Cassandra)
    4. XACK après les écritures
    """
    try:
        measure = validate_measurement(raw_data)
    except ValidationError as err:
        print(f"[REJETÉ] ID={stream_id} -> {err}")
        state_store.incr_stat("rejected")
        client.xack(STREAM_SENSOR_DATA, CONSUMER_GROUP, stream_id)
        return

    alerts = check_alerts(measure, stream_id)
    in_alert = len(alerts) > 0

    # 1. Écritures dans Redis (état actuel + statistiques + alertes)
    state_store.update_state(measure, stream_id, in_alert)
    state_store.incr_stat("processed")
    for alert in alerts:
        state_store.push_alert(alert)
        state_store.incr_stat("alerts")
        print(f"[ALERTE] {alert.machine_id} | {alert.sensor_type}={alert.value} (seuil {alert.threshold})")

    # 2. Écritures dans le stockage historique (Fake ou Cassandra)
    history_store.save_measurement(measure, stream_id)
    for alert in alerts:
        history_store.save_alert(alert)

    # 3. Confirmation XACK UNIQUEMENT après la réussite des écritures
    client.xack(STREAM_SENSOR_DATA, CONSUMER_GROUP, stream_id)
    print(f"[OK + XACK] ID={stream_id} | {measure.machine_id} T={measure.temperature}°C")


def reclaim_pending_messages(
    client: redis.Redis,
    state_store: StateStore,
    history_store: HistoryStore,
    min_idle_ms: int = 5000,
) -> int:
    """
    Reprise après crash (XAUTOCLAIM) :
    Récupère les messages bloqués dans XPENDING depuis plus de `min_idle_ms` ms
    et les retraite proprement avant d'envoyer XACK.
    """
    reclaimed_count = 0
    start_id = "0-0"

    while True:
        result = client.xautoclaim(
            name=STREAM_SENSOR_DATA,
            groupname=CONSUMER_GROUP,
            consumername=CONSUMER_NAME,
            min_idle_time=min_idle_ms,
            start_id=start_id,
            count=50,
        )
        next_start_id = result[0]
        claimed_messages = result[1]

        if not claimed_messages:
            break

        for stream_id, fields in claimed_messages:
            print(f"[REPRISE XAUTOCLAIM] Retraitement du message bloqué ID={stream_id}")
            process_message(client, state_store, history_store, stream_id, fields)
            reclaimed_count += 1

        if next_start_id == "0-0":
            break
        start_id = next_start_id

    return reclaimed_count


def run_consumer(exit_when_empty: bool = False, claim_idle_ms: int = 5000) -> None:
    """Boucle principale avec reprise après crash (XAUTOCLAIM) et lecture (XREADGROUP)."""
    client = get_redis_client()
    state_store, history_store = build_stores(client)
    ensure_consumer_group(client)

    print(
        f"Démarrage du consumer '{CONSUMER_NAME}' (groupe='{CONSUMER_GROUP}', "
        f"backend='{HISTORY_BACKEND}', claim_idle={claim_idle_ms}ms)..."
    )

    # 1. Au démarrage, récupérer immédiatement d'éventuels messages abandonnés après un crash
    recovered = reclaim_pending_messages(client, state_store, history_store, min_idle_ms=claim_idle_ms)
    if recovered > 0:
        print(f"Reprise terminée : {recovered} message(s) récupéré(s) et acquitté(s).")

    try:
        while True:
            # 2. Lire les nouveaux messages ('>')
            response = client.xreadgroup(
                groupname=CONSUMER_GROUP,
                consumername=CONSUMER_NAME,
                streams={STREAM_SENSOR_DATA: ">"},
                count=10,
                block=2000,
            )

            if not response:
                # Vérifie s'il reste des messages en attente avant de quitter
                reclaim_pending_messages(client, state_store, history_store, min_idle_ms=claim_idle_ms)
                if exit_when_empty:
                    print("Plus aucun nouveau message dans le Stream. Arrêt propre.")
                    break
                continue

            for _stream_name, messages in response:
                for stream_id, fields in messages:
                    process_message(client, state_store, history_store, stream_id, fields)

    except KeyboardInterrupt:
        print("\nArrêt manuel du consumer (Ctrl+C).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Consumer IoT industriel P14")
    parser.add_argument(
        "--exit-when-empty",
        action="store_true",
        help="S'arrêter automatiquement quand tous les messages ont été lus",
    )
    parser.add_argument(
        "--claim-idle-ms",
        type=int,
        default=5000,
        help="Délai d'inactivité (en ms) avant reprise via XAUTOCLAIM (défaut: 5000)",
    )
    args = parser.parse_args()
    run_consumer(exit_when_empty=args.exit_when_empty, claim_idle_ms=args.claim_idle_ms)

