import os
from dotenv import load_dotenv

# Charge les variables secrètes depuis le fichier .env s'il existe
load_dotenv()

# --- Configuration Redis ---
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

# --- Clés Redis partagées par tous les composants ---
STREAM_SENSOR_DATA = "stream:sensor_data"      # Stream des mesures brutes
CONSUMER_GROUP = "ingestion_group"             # Consumer group (suivi des lectures et XACK)
CONSUMER_NAME = "worker-1"                     # Nom du consumer dans le groupe

MACHINE_KEY_PREFIX = "machine:"                # Hash machine:M01 .. machine:M20 (état courant)
MACHINES_ALERT_SET = "machines:alert"          # Set des machines en alerte
STATS_HASH = "stats"                           # Hash des compteurs processed, rejected, alerts
STREAM_ALERTS = "stream:alerts"                # Stream des alertes récentes

# --- Configuration Cassandra & Stockage ---
CASSANDRA_HOSTS = os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",")
CASSANDRA_KEYSPACE = os.getenv("CASSANDRA_KEYSPACE", "industrial_iot")

# --- Liste officielle des 20 machines : M01 à M20 ---
MACHINE_IDS = [f"M{i:02d}" for i in range(1, 21)]

