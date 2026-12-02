PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    source TEXT NOT NULL,
    records_loaded INTEGER DEFAULT 0,
    records_rejected INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS telemetry_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    temp_c REAL NOT NULL CHECK(temp_c BETWEEN -40 AND 85),
    humidity REAL NOT NULL CHECK(humidity BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('OK', 'WARN', 'ERR')),
    record_hash TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    run_id INTEGER,
    FOREIGN KEY(device_id) REFERENCES devices(device_id),
    FOREIGN KEY(run_id) REFERENCES ingestion_runs(run_id)
);

CREATE INDEX IF NOT EXISTS idx_readings_device_time
ON telemetry_readings(device_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_readings_timestamp
ON telemetry_readings(timestamp);
