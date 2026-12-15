from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

from common.models import Measurement, Alert
from storage.cassandra_store import CassandraHistoryStore


def _fake_session(rows=None):
    """Fausse session Cassandra : execute() renvoie les lignes données."""
    session = MagicMock()
    session.execute.return_value = rows if rows is not None else []
    return session


def _patch_cassandra(session):
    """
    Remplace la connexion réelle par la fausse session.
    prepared() renvoie directement le texte CQL pour pouvoir l'inspecter.
    """
    return (
        patch("storage.cassandra_store.connection", return_value=session),
        patch("storage.cassandra_store.prepared", side_effect=lambda s, query: query),
    )


def _last_query(session):
    """Renvoie (requête CQL normalisée, paramètres) du dernier execute()."""
    query, params = session.execute.call_args.args
    return " ".join(query.split()), params


UTC_9H = datetime(2026, 12, 3, 9, 0, 0, tzinfo=timezone.utc)


def test_save_measurement():
    session = _fake_session()
    p_conn, p_prep = _patch_cassandra(session)
    m = Measurement("M05", "2026-12-03T09:00:00Z", 95.0, 5.0, 2.0, "RUNNING")

    with p_conn, p_prep:
        CassandraHistoryStore().save_measurement(m, "1000-0")

    query, params = _last_query(session)
    assert query.startswith("INSERT INTO measurements_by_machine_day")
    # Ordre identique aux colonnes de la requête
    assert params == ("M05", date(2026, 12, 3), UTC_9H, "1000-0",
                      95.0, 5.0, 2.0, "RUNNING")
    # Le timestamp est bien un datetime UTC (pas une chaîne)
    assert params[2].tzinfo == timezone.utc


def test_save_alert():
    session = _fake_session()
    p_conn, p_prep = _patch_cassandra(session)
    alert = Alert("1000-0-temperature", "M05", "2026-12-03T23:30:00+02:00",
                  "temperature", 95.0, 85.0, "1000-0")

    with p_conn, p_prep:
        CassandraHistoryStore().save_alert(alert)

    query, params = _last_query(session)
    assert query.startswith("INSERT INTO alerts_by_day")
    # 23h30 à UTC+2 = 21h30 UTC, le jour reste le 3 décembre
    expected_ts = datetime(2026, 12, 3, 21, 30, 0, tzinfo=timezone.utc)
    assert params == (date(2026, 12, 3), expected_ts, "1000-0-temperature",
                      "M05", "temperature", 95.0, 85.0, "1000-0")


def test_get_history():
    # Le driver Cassandra renvoie des dates "naïves" (sans fuseau) en UTC
    rows = [
        {"machine_id": "M05", "day": date(2026, 12, 3),
         "measured_at": datetime(2026, 12, 3, 10, 0, 0), "stream_id": "1001-0",
         "temperature": 96.0, "pressure": 5.0, "vibration": 2.0, "status": "RUNNING"},
        {"machine_id": "M05", "day": date(2026, 12, 3),
         "measured_at": datetime(2026, 12, 3, 9, 0, 0), "stream_id": "1000-0",
         "temperature": 95.0, "pressure": 5.0, "vibration": 2.0, "status": "RUNNING"},
    ]
    session = _fake_session(rows)
    p_conn, p_prep = _patch_cassandra(session)

    with p_conn, p_prep:
        history = CassandraHistoryStore().get_history("M05", "2026-12-03")

    query, params = _last_query(session)
    assert query == ("SELECT * FROM measurements_by_machine_day "
                     "WHERE machine_id = ? AND day = ? LIMIT ?")
    # Pas de filtre temporel, limite par défaut = 100
    assert params == ("M05", date(2026, 12, 3), 100)

    # Conversion en dictionnaires JSON-compatibles
    assert len(history) == 2
    assert history[0]["day"] == "2026-12-03"
    assert history[0]["measured_at"] == "2026-12-03T10:00:00Z"
    assert history[1]["measured_at"] == "2026-12-03T09:00:00Z"
    assert history[0]["stream_id"] == "1001-0"
    assert history[0]["temperature"] == 96.0


def test_get_alerts():
    rows = [
        {"day": date(2026, 12, 3), "alert_time": datetime(2026, 12, 3, 11, 30, 0),
         "alert_id": "2000-0-temperature", "machine_id": "M05",
         "sensor_type": "temperature", "value": 95.0, "threshold": 85.0,
         "stream_id": "2000-0"},
    ]
    session = _fake_session(rows)
    p_conn, p_prep = _patch_cassandra(session)

    with p_conn, p_prep:
        alerts = CassandraHistoryStore().get_alerts("2026-12-03")

    query, params = _last_query(session)
    assert query == "SELECT * FROM alerts_by_day WHERE day = ?"
    assert params == (date(2026, 12, 3),)

    assert alerts == [{
        "day": "2026-12-03",
        "alert_time": "2026-12-03T11:30:00Z",
        "alert_id": "2000-0-temperature",
        "machine_id": "M05",
        "sensor_type": "temperature",
        "value": 95.0,
        "threshold": 85.0,
        "stream_id": "2000-0",
    }]


def test_get_history_time_filter_and_limit():
    session = _fake_session()
    p_conn, p_prep = _patch_cassandra(session)

    with p_conn, p_prep:
        store = CassandraHistoryStore()

        # Cas 1 : start + end + limit
        store.get_history("M01", "2026-12-03",
                          start="2026-12-03T09:00:00Z",
                          end="2026-12-03T10:00:00Z", limit=5)
        query, params = _last_query(session)
        assert query == ("SELECT * FROM measurements_by_machine_day "
                         "WHERE machine_id = ? AND day = ? "
                         "AND measured_at >= ? AND measured_at <= ? LIMIT ?")
        assert params == ("M01", date(2026, 12, 3), UTC_9H,
                          datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc), 5)

        # Cas 2 : uniquement start -> pas de condition "<="
        store.get_history("M01", "2026-12-03", start="2026-12-03T09:00:00Z", limit=1)
        query, params = _last_query(session)
        assert "measured_at >= ?" in query
        assert "measured_at <= ?" not in query
        assert params == ("M01", date(2026, 12, 3), UTC_9H, 1)


def test_measurement_idempotence_parameters():
    """
    Vérifie les paramètres de clé primaire (machine_id, day, measured_at, stream_id).
    L'idempotence réelle (upsert) est garantie par Cassandra : ce test vérifie
    seulement que notre code envoie des clés stables et discriminantes.
    """
    session = _fake_session()
    p_conn, p_prep = _patch_cassandra(session)
    m = Measurement("M01", "2026-12-03T09:00:00Z", 70.0, 5.0, 2.0, "RUNNING")

    with p_conn, p_prep:
        store = CassandraHistoryStore()
        store.save_measurement(m, "1000-0")   # premier traitement
        store.save_measurement(m, "1000-0")   # rejeu après crash
        store.save_measurement(m, "1000-1")   # autre événement, même timestamp

    first, replay, other = [c.args[1] for c in session.execute.call_args_list]

    # Rejeu identique -> exactement les mêmes paramètres (même ligne réécrite)
    assert first == replay

    # Même timestamp mais stream_id différent -> clé primaire différente
    assert first[:3] == other[:3]          # machine_id, day, measured_at
    assert first[3] == "1000-0"
    assert other[3] == "1000-1"
    assert first[:4] != other[:4]
