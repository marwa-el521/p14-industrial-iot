import os
from dotenv import load_dotenv

# Charge les variables secrètes depuis le fichier .env s'il existe
load_dotenv()

# --- Configuration Redis ---
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

# --- Clés Redis officielles (Contrat Section 3.C) ---
STREAM_SENSOR_DATA = "stream:sensor_data"      # Stream des mesures (A)
CONSUMER_GROUP = "ingestion_group"             # Consumer group (A)
CONSUMER_NAME = "worker-1"                     # Nom du consumer (A)

MACHINE_KEY_PREFIX = "machine:"                # Hash machine:M01 .. machine:M20 (B)
MACHINES_ALERT_SET = "machines:alert"          # Set des machines en alerte (B)
STATS_HASH = "stats"                           # Hash processed, rejected, alerts (B)
STREAM_ALERTS = "stream:alerts"                # Stream des alertes récentes (B)

# --- Configuration Cassandra & Stockage ---
CASSANDRA_HOSTS = os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",")
CASSANDRA_KEYSPACE = os.getenv("CASSANDRA_KEYSPACE", "industrial_iot")

# Choix du backend d'historique : "fake" (jours 3 à 7) ou "cassandra" (à partir du 8)
HISTORY_BACKEND = os.getenv("HISTORY_BACKEND", "fake")

# --- Liste officielle des 20 machines : M01 à M20 ---
MACHINE_IDS = [f"M{i:02d}" for i in range(1, 21)]

