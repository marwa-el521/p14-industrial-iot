CREATE KEYSPACE IF NOT EXISTS industrial_iot
WITH replication = {
    'class': 'NetworkTopologyStrategy',
    'datacenter1': 1
};

USE industrial_iot;



CREATE TABLE IF NOT EXISTS measurements_by_machine_day (
    machine_id text,
    day date,
    measured_at timestamp,
    stream_id text,
    temperature double,
    pressure double,
    vibration double,
    status text,

    PRIMARY KEY ((machine_id, day), measured_at, stream_id)
) WITH CLUSTERING ORDER BY (
    measured_at DESC,
    stream_id DESC
);


CREATE TABLE IF NOT EXISTS alerts_by_day (
    day date,
    alert_time timestamp,
    alert_id text,
    machine_id text,
    sensor_type text,
    value double,
    threshold double,
    stream_id text,

    PRIMARY KEY ((day), alert_time, alert_id)
) WITH CLUSTERING ORDER BY (
    alert_time DESC,
    alert_id DESC
);