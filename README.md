# P14 — Plateforme de supervision IoT industrielle

Plateforme de collecte, validation, détection d'anomalies et visualisation en temps réel et historique pour un parc de **20 machines industrielles (`M01` à `M20`)**.

---

## 1. Architecture du système

~~~text
[Simulateur Python] --(XADD)--> [Redis Stream: stream:sensor_data]
                                        |
                             (XREADGROUP: ingestion_group)
                                        v
                               [Consumer Python]
                          (Validation + Alert Engine)
                             /                  \
                            v                    v
               [Redis Hashes & Sets]        [Cassandra]
               (État actuel + Stats)        (Historique)
                            \                    /
                             +--------+---------+
                                      v
                                [API FastAPI]
                                      ^
                                      | (HTTP REST)
                            [Dashboard Streamlit]
~~~

* **Redis (le présent et le transport) :**
  * `stream:sensor_data` (Stream) : file de messages découplant le simulateur du consumer.
  * `ingestion_group` : consumer group assurant le suivi de lecture (`XACK`) et la reprise après un arrêt brutal du consumer (`XAUTOCLAIM`).
  * `machine:M01`..`machine:M20` (Hash), `machines:alert` (Set), `stats` (Hash), `stream:alerts` (Stream) : état courant, compteurs et alertes récentes.
* **Cassandra (le passé) :**
  * `measurements_by_machine_day` : historique partitionné par `(machine_id, day)` et trié par `measured_at DESC`.
  * `alerts_by_day` : historique des alertes partitionné par `(day)`.

**Durabilité de Redis.** Un Stream survit à l'arrêt du consumer, mais sa conservation sur disque dépend de la configuration du serveur (snapshots RDB, journal AOF). Avec les seuls snapshots RDB, les écritures postérieures au dernier snapshot peuvent être perdues si Redis s'arrête brutalement. `XACK` et `XAUTOCLAIM` permettent de retraiter un message non acquitté ; ils ne garantissent pas sa présence sur disque.

---

## 2. Structure du dépôt

~~~text
p14-industrial-iot/
├── common/          # Configuration, seuils, modèles et interfaces partagés
├── simulator/       # Générateur de mesures M01..M20
├── ingestion/       # Validation, moteur d'alertes, consumer et XAUTOCLAIM
├── storage/         # RedisStateStore et CassandraHistoryStore
├── db/              # Schéma CQL Cassandra
├── api/             # API REST FastAPI (6 routes)
├── dashboard/       # Interface graphique Streamlit
├── tests/           # Tests automatisés pytest et stockage en mémoire FakeHistoryStore
└── docs/            # Format des mesures
~~~

---

## 3. Installation et configuration

### Prérequis

* Linux Ubuntu, natif ou sous Windows avec WSL2 (projet exécuté sous Ubuntu 24.04 / WSL2).
* Python **3.11 ou plus récent**, avec le module `venv` (`sudo apt install python3-venv`).
* Un serveur Redis **6.2 ou plus récent** (commande `XAUTOCLAIM`), avec `redis-cli`.
* Un serveur Apache Cassandra, avec `cqlsh`. Le schéma suppose que le datacenter s'appelle `datacenter1` (valeur par défaut).

### Environnement Python

Depuis la racine du dépôt :

~~~bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
~~~

### Variables d'environnement

~~~bash
cp .env.example .env
~~~

Adapter ensuite `.env`. Ce fichier est ignoré par Git et ne doit jamais être commité.

| Variable | Rôle | Valeur si absente |
|---|---|---|
| `REDIS_HOST` | Adresse de Redis | `127.0.0.1` |
| `REDIS_PORT` | Port de Redis | `6379` |
| `REDIS_PASSWORD` | Mot de passe Redis (vide si aucun) | aucun |
| `CASSANDRA_HOSTS` | Adresses Cassandra, séparées par des virgules | `127.0.0.1` |
| `CASSANDRA_KEYSPACE` | Keyspace utilisé | `industrial_iot` |

L'historique est toujours enregistré dans Cassandra : le consumer et les routes d'historique de l'API ont besoin d'un serveur Cassandra démarré. Le fichier `.env` est lu par le consumer, l'API et le simulateur ; une variable déjà exportée dans le terminal reste prioritaire. Redémarrer ces composants après toute modification.

### Vérification des services

~~~bash
systemctl is-active redis-server cassandra   # si les services sont gérés par systemd
redis-cli ping                               # réponse attendue : PONG
cqlsh -e "DESCRIBE CLUSTER"
~~~

Si un service est arrêté : `sudo systemctl start redis-server` ou `sudo systemctl start cassandra`. Cassandra peut mettre un certain temps à accepter les connexions.

Si Redis exige un mot de passe, `redis-cli --askpass` le demande sans l'afficher.

### Initialisation du schéma Cassandra

~~~bash
cqlsh -f db/schema.cql
~~~

Le script utilise `IF NOT EXISTS` : il conserve les tables et les données existantes.

---

## 4. Lancement des composants

Ouvrir un terminal par composant, se placer à la racine du dépôt et activer l'environnement (`source venv/bin/activate`).

**Terminal 1 — Consumer**

~~~bash
python -m ingestion.consumer
~~~

Le message de démarrage doit indiquer `historique=Cassandra`. Options : `--exit-when-empty` (arrêt lorsque le Stream est lu), `--claim-idle-ms 5000` (délai avant reprise d'un message non acquitté).

**Terminal 2 — API FastAPI**

~~~bash
uvicorn api.main:app --host 127.0.0.1 --port 8000
~~~

* Swagger : <http://127.0.0.1:8000/docs>
* État du service : <http://127.0.0.1:8000/health>, où `history_backend` indique le stockage utilisé (`cassandra`). Cette route teste Redis, pas la connexion à Cassandra ; pour vérifier Cassandra, appeler `/history/M05?day=YYYY-MM-DD`, qui répond `503` si la base est indisponible.

**Terminal 3 — Dashboard Streamlit**

~~~bash
streamlit run dashboard/app.py
~~~

Interface : <http://localhost:8501>. Le dashboard interroge l'API à l'adresse `http://127.0.0.1:8000`.

**Terminal 4 — Simulateur** : voir la section suivante.

---

## 5. Scénarios de simulation

Le simulateur parcourt les machines dans l'ordre `M01`, `M02`, ..., `M20`, puis recommence.

~~~bash
# Simulation normale : 100 mesures, une toutes les 0,1 s
python -m simulator.producer --count 100 --interval 0.1

# Anomalies : toutes les mesures de M05 passent à 95 °C (seuil : 85 °C)
python -m simulator.producer --count 20 --inject-anomaly M05

# Donnée invalide : le premier message n'a pas de machine_id et sa température est un texte
python -m simulator.producer --count 20 --inject-invalid

# Volume : 5 000 mesures, soit 250 par machine
python -m simulator.producer --count 5000
~~~

Un message invalide est rejeté et acquitté : il incrémente `stats.rejected`, sans modifier l'état des machines ni l'historique. Chaque exécution ajoute des données à celles déjà présentes.

---

## 6. Endpoints de l'API FastAPI

* `GET /health` : état de l'API et de la connexion Redis (`200` ou `503`).
* `GET /machines` : état courant de toutes les machines ayant envoyé des données.
* `GET /machines/{machine_id}` : état courant d'une machine (`404` si inconnue ou sans donnée).
* `GET /history/{machine_id}?day=YYYY-MM-DD&start=...&end=...&limit=100` : historique d'une machine pour un jour (UTC, jour courant par défaut).
* `GET /alerts?limit=20` : alertes récentes (Redis) et machines en alerte.
* `GET /alerts?day=YYYY-MM-DD` : alertes historiques d'un jour ; `limit` ne s'applique pas dans ce cas.
* `GET /stats` : compteurs globaux (`processed`, `rejected`, `alerts`, `machines_in_alert`).

---

## 7. Vérification des données

### Redis

~~~bash
redis-cli XLEN stream:sensor_data                     # messages présents dans le Stream
redis-cli XINFO GROUPS stream:sensor_data             # pending : non acquittés ; lag : non lus
redis-cli XPENDING stream:sensor_data ingestion_group
redis-cli HGETALL stats                               # compteurs
redis-cli HGETALL machine:M05                         # état courant de M05
redis-cli SMEMBERS machines:alert                     # machines en alerte
redis-cli XREVRANGE stream:alerts + - COUNT 5         # dernières alertes
redis-cli CONFIG GET appendonly                       # journal AOF actif ou non
redis-cli CONFIG GET save                             # règles des snapshots RDB
~~~

### Cassandra

Remplacer la date par le jour (UTC) à vérifier.

~~~bash
cqlsh -e "DESCRIBE TABLES" -k industrial_iot

cqlsh -k industrial_iot -e "SELECT measured_at, stream_id, temperature, status
  FROM measurements_by_machine_day
  WHERE machine_id = 'M05' AND day = '2026-12-15' LIMIT 5;"

cqlsh -k industrial_iot -e "SELECT COUNT(*) FROM measurements_by_machine_day
  WHERE machine_id = 'M05' AND day = '2026-12-15';"

cqlsh -k industrial_iot -e "SELECT alert_time, machine_id, sensor_type, value, threshold
  FROM alerts_by_day WHERE day = '2026-12-15' LIMIT 5;"
~~~

### Pourquoi les totaux Redis et Cassandra peuvent différer

* **Premier essai du projet.** Les 20 premières mesures, dont une anomalie, ont été traitées avec un stockage provisoire en mémoire, retiré depuis de l'application. Elles sont comptées dans `stats.processed`, mais absentes de Cassandra : c'est l'écart entre les 5 060 mesures de Redis et les 5 040 de Cassandra lors de la campagne initiale.
* **Rejeu après un arrêt brutal.** Un message traité mais non acquitté est retraité. Les clés primaires Cassandra évitent le doublon dans l'historique, mais les compteurs Redis et `stream:alerts` peuvent être incrémentés une seconde fois.
* **Périmètre.** Les compteurs Redis sont cumulatifs, alors qu'une requête Cassandra porte sur une partition : une machine et un jour, ou un jour pour les alertes.

Pour contrôler une simulation, comparer les valeurs **avant et après** son exécution plutôt que les totaux.

---

## 8. Tests automatisés

~~~bash
python -m pytest -q
~~~

Les tests utilisent des objets simulés (mocks) et `FakeHistoryStore`, un stockage en mémoire placé dans `tests/` et réservé aux tests unitaires. Ils ne nécessitent ni Redis ni Cassandra et ne modifient aucune donnée réelle.

---

## 9. Contributions

Répartition d'après l'historique Git :

* **marwa-el521** : modules partagés (`common/`), simulateur, validation, moteur d'alertes, consumer, `FakeHistoryStore`, API et tests associés.
* **EiritoIssam** : `RedisStateStore`, `CassandraHistoryStore`, schéma Cassandra, dashboard et tests de stockage.
