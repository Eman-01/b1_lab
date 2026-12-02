import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = "data/telemetry.db"
CLEAN_PATH = "data/clean/clean_telemetry.jsonl"
SCHEMA_PATH = "sql/schema.sql"


def main():
    if not Path(CLEAN_PATH).exists():
        print("ERROR: Clean telemetry file not found.")
        return 2

    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        with open(SCHEMA_PATH, encoding="utf-8") as schema:
            connection.executescript(schema.read())

        cursor = connection.cursor()

        started_at = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            INSERT INTO ingestion_runs
            (started_at, source)
            VALUES (?, ?)
        """, (started_at, "clean_telemetry.jsonl"))

        run_id = cursor.lastrowid

        connection.commit()

        loaded = 0
        rejected = 0

        cursor.execute("BEGIN IMMEDIATE")

        with open(CLEAN_PATH, encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                try:
                    record = json.loads(line)

                    device_id = record["device_id"]
                    timestamp = record["timestamp"]

                    cursor.execute("""
                        INSERT INTO devices
                        (device_id, first_seen, last_seen)
                        VALUES (?, ?, ?)
                        ON CONFLICT(device_id) DO UPDATE SET
                            first_seen = MIN(first_seen, excluded.first_seen),
                            last_seen = MAX(last_seen, excluded.last_seen)
                    """, (device_id, timestamp, timestamp))

                    cursor.execute("""
                        INSERT OR IGNORE INTO telemetry_readings
                        (device_id, timestamp, temp_c, humidity,
                         status, record_hash, source, run_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        device_id,
                        timestamp,
                        record["temp_c"],
                        record["humidity"],
                        record["status"],
                        record["record_hash"],
                        record["source"],
                        run_id
                    ))

                    if cursor.rowcount == 1:
                        loaded += 1

                except (ValueError, KeyError, TypeError) as error:
                    rejected += 1
                    print(f"Rejected line {line_number}: {error}")

        completed_at = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            UPDATE ingestion_runs
            SET completed_at = ?,
                records_loaded = ?,
                records_rejected = ?
            WHERE run_id = ?
        """, (completed_at, loaded, rejected, run_id))

        connection.commit()

        print("\nDatabase loading complete")
        print(f"Run ID: {run_id}")
        print(f"Records inserted: {loaded}")
        print(f"Records rejected: {rejected}")
        print(f"Database: {DB_PATH}")

    except Exception as error:
        connection.rollback()
        print(f"Database loading failed: {error}")
        return 1

    finally:
        connection.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
