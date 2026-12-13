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

* **Redis (le présent & le transport) :**
  * `stream:sensor_data` : file d'attente persistante découpant le simulateur du consumer.
  * `ingestion_group` : consumer group assurant le suivi de lecture (`XACK`) et la reprise après crash (`XAUTOCLAIM`).
  * `machine:M01`..`M20` (Hash), `machines:alert` (Set), `stats` (Hash), `stream:alerts` (Stream) : accès instantané à l'état courant.
* **Cassandra (le passé) :**
  * `measurements_by_machine_day` : historique partitionné par `(machine_id, day)` et trié par `measured_at DESC`.
  * `alerts_by_day` : historique des alertes partitionné par `(day)`.

---

## 2. Structure du dépôt

~~~text
p14-industrial-iot/
├── common/          # Contrats partagés (config, seuils, modèles, interfaces)
├── simulator/       # Générateur de mesures M01..M20 (Étudiant A)
├── ingestion/       # Validation, moteur d'alertes, consumer & XAUTOCLAIM (Étudiant A)
├── storage/         # FakeHistoryStore (A), RedisStateStore & CassandraHistoryStore (B)
├── db/              # Schéma CQL Cassandra (Étudiant B)
├── api/             # API REST FastAPI à 6 routes (Étudiant A)
├── dashboard/       # Interface graphique Streamlit (Étudiant B)
├── scripts/         # Scripts de reset et validation 5 000 mesures (Étudiant B)
├── tests/           # Suite de tests automatisés pytest
└── docs/            # Contrats d'interface et documentation
~~~

---

## 3. Installation et configuration

~~~bash
# 1. Créer et activer l'environnement virtuel
python3 -m venv venv
source venv/bin/activate

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. Configurer les variables d'environnement locales (ne jamais commiter .env)
cp .env.example .env
~~~

Exemple de contenu du fichier `.env` :
~~~env
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=marwa
CASSANDRA_HOSTS=127.0.0.1
CASSANDRA_KEYSPACE=industrial_iot
HISTORY_BACKEND=fake   # Passer à "cassandra" une fois la base Cassandra prête
~~~

---

## 4. Lancement des composants (dans des terminaux séparés)

1. **Initialiser la base (lorsque Cassandra est branchée) :**
   ~~~bash
   python3 scripts/reset.py
   cqlsh -f db/schema.cql
   ~~~
2. **Démarrer le Consumer :**
   ~~~bash
   python3 -m ingestion.consumer
   ~~~
3. **Lancer le Simulateur :**
   ~~~bash
   python3 -m simulator.producer --count 100
   # Options disponibles : --inject-anomaly M05 | --inject-invalid | --interval 0.1
   ~~~
4. **Démarrer l'API FastAPI :**
   ~~~bash
   uvicorn api.main:app --host 127.0.0.1 --port 8000
   ~~~
5. **Démarrer le Dashboard Streamlit :**
   ~~~bash
   streamlit run dashboard/app.py
   ~~~

---

## 5. Endpoints de l'API FastAPI

* `GET /health` : État de santé de l'API et de la connexion Redis (`200` ou `503`).
* `GET /machines` : État courant de toutes les machines actives.
* `GET /machines/{machine_id}` : État courant d'une machine (`404` si inconnue).
* `GET /history/{machine_id}?day=YYYY-MM-DD&start=...&end=...&limit=100` : Historique journalier d'une machine.
* `GET /alerts?day=YYYY-MM-DD&limit=20` : Alertes récentes ou historiques et liste `machines:alert`.
* `GET /stats` : Compteurs globaux (`processed`, `rejected`, `alerts`, `machines_in_alert`).

---

## 6. Tests automatisés

~~~bash
pytest -v
~~~
