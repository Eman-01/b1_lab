
                    TELEMETRY INGESTION SYSTEM
                    =========================

  DATA SOURCES
  ------------

  +-------------------+       +----------------------+
  | Local C Sensor    |       | Remote REST API      |
  | Daemon             |       | (HTTP / JSON)        |
  +---------+---------+       +----------+-----------+
            |                            |
            v                            v
  +-------------------+       +----------------------+
  | daemon_burst.csv  |       | api_harvester.py     |
  | (Semicolon CSV)   |       | Bearer Authentication|
  +---------+---------+       +----------+-----------+
            |                            |
            |                            v
            |                 +----------------------+
            |                 | harvested_api.json   |
            |                 | (Raw API Payloads)    |
            |                 +----------+-----------+
            |                            |
            +-------------+--------------+
                          |
                          v
              ===== TRUST BOUNDARY 1 =====
              |  UNTRUSTED RAW INPUTS     |
                          |
                          v
              +--------------------------+
              |     quality_gate.py      |
              |                          |
              | CSV / JSON Validation    |
              | Schema Normalization     |
              | Type & Range Checks      |
              | Duplicate Detection      |
              +------------+-------------+
                           |
                 +---------+---------+
                 |                   |
                 v                   v
        +----------------+  +-------------------+
        | clean_records  |  | rejected.jsonl    |
        | .jsonl         |  | Quarantine        |
        +--------+-------+  +-------------------+
                 |
                 v
          ===== TRUST BOUNDARY 2 =====
          | VALIDATED INTERNAL DATA |
                 |
                 v
        +--------------------------+
        |      db_loader.py        |
        | Transaction Management   |
        | UPSERT / Idempotency     |
        +------------+-------------+
                     |
                     v
        +--------------------------+
        |       SQLite DB          |
        | devices                  |
        | telemetry_readings       |
        | ingestion_runs           |
        +------------+-------------+
                     |
                     v
        +--------------------------+
        |      analytics.sql       |
        | Anomaly Detection        |
        | Thermal Spikes           |
        | Time Aggregation         |
        +--------------------------+


  FAILURE DOMAINS & BACKPRESSURE
  ------------------------------

  API 429 / 503  ---> Retry-After / Exponential Backoff
  Malformed JSON ---> Quarantine / Strict Retry
  Invalid CSV    ---> Quarantine / Quality Gate
  Disk Full      ---> Stop Writes / Report Failure
  SQLite Lock    ---> Transaction Failure / Retry
  Duplicate Data ---> SHA-256 Deduplication
