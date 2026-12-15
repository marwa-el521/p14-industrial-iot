import redis

from common.interfaces import StateStore
from common.models import Measurement, Alert

from common.config import (
    MACHINE_KEY_PREFIX,
    MACHINES_ALERT_SET,
    STATS_HASH,
    STREAM_ALERTS,
    MACHINE_IDS
)

class RedisStateStore(StateStore):

    def __init__(self, client: redis.Redis):
        self.client = client

    def get_state(self, machine_id: str) -> dict | None:
        key = f"{MACHINE_KEY_PREFIX}{machine_id}"

        data = self.client.hgetall(key)

        return data if data else None
        
    def update_state(self, measure: Measurement,
                     stream_id: str, in_alert: bool) -> None:

        key = f"{MACHINE_KEY_PREFIX}{measure.machine_id}"

        data = measure.to_stream_dict()

        data["in_alert"] = "1" if in_alert else "0"
        data["last_stream_id"] = stream_id

        with self.client.pipeline(transaction=True) as pipe:

            pipe.hset(key, mapping=data)

            if in_alert:
                pipe.sadd(MACHINES_ALERT_SET, measure.machine_id)
            else:
                pipe.srem(MACHINES_ALERT_SET, measure.machine_id)

            pipe.execute()
    

    def get_all_states(self) -> list[dict]:

        with self.client.pipeline(transaction=False) as pipe:

            for machine_id in MACHINE_IDS:
                key = f"{MACHINE_KEY_PREFIX}{machine_id}"
                pipe.hgetall(key)

            results = pipe.execute()

        return [data for data in results if data]


    def incr_stat(self, name: str) -> None:
        self.client.hincrby(STATS_HASH, name, 1)

    def push_alert(self, alert: Alert) -> None:

        data = {
            key: str(value)
            for key, value in alert.to_dict().items()
        }

        self.client.xadd(STREAM_ALERTS, data)



    def recent_alerts(self, n: int = 20) -> list[dict]:

        if n <= 0:
            return []

        entries = self.client.xrevrange(
            STREAM_ALERTS,
            count=n
        )

        return [
            {"id": msg_id, **fields}
            for msg_id, fields in entries
        ]   