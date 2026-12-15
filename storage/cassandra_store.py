from datetime import date, datetime, timezone
from functools import lru_cache

from cassandra.cluster import Cluster
from cassandra.query import dict_factory

from common.config import CASSANDRA_HOSTS, CASSANDRA_KEYSPACE
from common.interfaces import HistoryStore
from common.models import Measurement, Alert



@lru_cache(maxsize=1)
def connection():
    cluster = Cluster(CASSANDRA_HOSTS)

    try:
        session = cluster.connect(CASSANDRA_KEYSPACE)
        session.row_factory = dict_factory
        return session

    except Exception:
        cluster.shutdown()
        raise
@lru_cache(maxsize=12)
def prepared(session, query):
    return session.prepare(query)

def utc(value):
    dt = datetime.fromisoformat(value) if isinstance(value, str) else value

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt.astimezone(timezone.utc)


class CassandraHistoryStore(HistoryStore):

    def _run(self, query, *params):
        session = connection()
        return session.execute(
            prepared(session, query),
            params
        )

    def save_measurement(self, measure: Measurement,stream_id: str) -> None:

        ts = utc(measure.measured_at)

        self._run("""
            INSERT INTO measurements_by_machine_day
            (machine_id, day, measured_at, stream_id,
             temperature, pressure, vibration, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            measure.machine_id,
            ts.date(),
            ts,
            stream_id,
            measure.temperature,
            measure.pressure,
            measure.vibration,
            measure.status
        )

    def save_alert(self, alert: Alert) -> None:

        ts = utc(alert.alert_time)

        self._run("""
            INSERT INTO alerts_by_day
            (day, alert_time, alert_id, machine_id,
             sensor_type, value, threshold, stream_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            ts.date(),
            ts,
            alert.alert_id,
            alert.machine_id,
            alert.sensor_type,
            alert.value,
            alert.threshold,
            alert.stream_id
        )
    


    def get_history(self, machine_id: str, day: str,
                    start: str | None = None,
                    end: str | None = None,
                    limit: int = 100) -> list[dict]:

        query = """
            SELECT * FROM measurements_by_machine_day
            WHERE machine_id = ? AND day = ?
        """

        params = [machine_id, date.fromisoformat(day)]

        if start:
            query += " AND measured_at >= ?"
            params.append(utc(start))

        if end:
            query += " AND measured_at <= ?"
            params.append(utc(end))

        query += " LIMIT ?"
        params.append(limit)

        rows = self._run(query, *params)

        results = []

        for row in rows:
            row["day"] = str(row["day"])
            row["measured_at"] = utc(
                row["measured_at"]
            ).isoformat().replace("+00:00", "Z")

            results.append(row)

        return results
    

    def get_alerts(self, day: str) -> list[dict]:

        query = """
            SELECT * FROM alerts_by_day
            WHERE day = ?
        """

        rows = self._run(query, date.fromisoformat(day))

        results = []

        for row in rows:
            row["day"] = str(row["day"])
            row["alert_time"] = utc(
                row["alert_time"]
            ).isoformat().replace("+00:00", "Z")

            results.append(row)

        return results