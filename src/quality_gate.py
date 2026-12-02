
import csv
import json
import hashlib
import math
import sys
from pathlib import Path
from datetime import datetime, timezone

RAW = Path("data/raw")
CLEAN = Path("data/clean/clean_telemetry.jsonl")
QUARANTINE = Path("data/quarantine/rejected.jsonl")

START_DATE = datetime(2026, 1, 1, tzinfo=timezone.utc)
END_DATE = datetime.now(timezone.utc)

VALID_STATUS = {"OK", "WARN", "ERR"}


def parse_number(value):
    if value is None or isinstance(value, bool):
        raise ValueError("MISSING_OR_INVALID_NUMBER")

    value = str(value).strip().replace(",", ".")
    number = float(value)

    if not math.isfinite(number):
        raise ValueError("NON_FINITE_NUMBER")

    return number


def validate(record):
    device_id = str(record.get("device_id") or "").strip()
    if not device_id:
        raise ValueError("MISSING_DEVICE_ID")

    timestamp = str(record.get("timestamp") or "").strip()

    if not timestamp.endswith("Z"):
        raise ValueError("TIMESTAMP_NOT_UTC")

    try:
        parsed_time = datetime.fromisoformat(
            timestamp.replace("Z", "+00:00")
        )
    except ValueError:
        raise ValueError("INVALID_TIMESTAMP")

    if parsed_time < START_DATE or parsed_time > END_DATE:
        raise ValueError("TIMESTAMP_OUT_OF_RANGE")

    temp = parse_number(record.get("temp_c"))
    humidity = parse_number(record.get("humidity"))

    if not -40 <= temp <= 85:
        raise ValueError("TEMPERATURE_OUT_OF_RANGE")

    if not 0 <= humidity <= 100:
        raise ValueError("HUMIDITY_OUT_OF_RANGE")

    status = str(record.get("status") or "").strip().upper()

    if status not in VALID_STATUS:
        raise ValueError("INVALID_STATUS")

    normalized = {
        "device_id": device_id,
        "timestamp": parsed_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "temp_c": temp,
        "humidity": humidity,
        "status": status,
    }

    fingerprint = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    normalized["record_hash"] = hashlib.sha256(
        fingerprint
    ).hexdigest()

    return normalized


def csv_records(path):
    records = []

    with path.open("r", encoding="utf-8", newline="") as file:
        first_line = file.readline()
        delimiter = (
            ";" if first_line.count(";") > first_line.count(",")
            else ","
        )
        file.seek(0)

        if path.name == "raw_telemetry.csv":
            reader = csv.DictReader(file, delimiter=delimiter)

            for line_number, row in enumerate(reader, start=2):
                record = {
                    "device_id": row.get("sensor_id"),
                    "timestamp": row.get("timestamp"),
                    "temp_c": row.get("temp_c"),
                    "humidity": row.get("humidity"),
                    "status": row.get("status"),
                }

                records.append((line_number, record, row))

        else:
            reader = csv.reader(file, delimiter=delimiter)

            for line_number, row in enumerate(reader, start=1):
                record = {
                    "device_id": row[0] if len(row) > 0 else "",
                    "timestamp": row[1] if len(row) > 1 else "",
                    "temp_c": row[2] if len(row) > 2 else "",
                    "humidity": row[3] if len(row) > 3 else "",
                    "status": row[4] if len(row) > 4 else "",
                }

                records.append((
                    line_number,
                    record,
                    delimiter.join(row)
                ))

    return records


def api_records(path):
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    events = data if isinstance(data, list) else data.get("events", [])
    records = []

    for line_number, event in enumerate(events, start=1):
        readings = event.get("readings", [])
        values = {}

        for reading in readings:
            if not isinstance(reading, dict):
                continue

            metric = str(reading.get("metric", "")).strip().lower()
            value = reading.get("val")

            if metric in ("temp", "temperature"):
                values["temp_c"] = value

            elif metric in ("humidity", "rh"):
                values["humidity"] = value

        status = event.get("status")

        if not status:
            if event.get("last_error"):
                status = "ERR"
            else:
                status = "OK" if event.get("active") is True else "WARN"

        record = {
            "device_id": event.get("device_id"),
            "timestamp": event.get("timestamp"),
            "temp_c": values.get("temp_c"),
            "humidity": values.get("humidity"),
            "status": status,
        }

        records.append((line_number, record, event))

    return records


def process_source(source_name, records, clean_file,
                   quarantine_file, seen):

    total = 0
    rejected = 0
    accepted = 0

    for line_number, record, raw in records:
        total += 1

        try:
            normalized = validate(record)

            if normalized["record_hash"] in seen:
                raise ValueError("DUPLICATE_RECORD")

            seen.add(normalized["record_hash"])
            normalized["source"] = source_name

            clean_file.write(
                json.dumps(normalized) + "\n"
            )

            accepted += 1

        except (ValueError, TypeError, KeyError) as error:
            rejected += 1

            quarantine_file.write(json.dumps({
                "quarantined_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "source": source_name,
                "line": line_number,
                "error_code": str(error),
                "raw_payload": raw,
            }, default=str) + "\n")

    rejection_rate = (
        rejected / total * 100 if total else 0
    )

    print(
        f"{source_name}: total={total}, "
        f"accepted={accepted}, rejected={rejected}, "
        f"rejection_rate={rejection_rate:.1f}%"
    )

    return rejection_rate


def main():
    CLEAN.parent.mkdir(parents=True, exist_ok=True)
    QUARANTINE.parent.mkdir(parents=True, exist_ok=True)

    seen = set()
    rejection_rates = []

    sources = [
        (
            "raw_telemetry.csv",
            lambda: csv_records(RAW / "raw_telemetry.csv")
        ),
        (
            "daemon_burst.csv",
            lambda: csv_records(RAW / "daemon_burst.csv")
        ),
        (
            "harvested_api.json",
            lambda: api_records(RAW / "harvested_api.json")
        ),
    ]

    try:
        with CLEAN.open("w", encoding="utf-8") as clean_file, \
             QUARANTINE.open("w", encoding="utf-8") as quarantine_file:

            for source_name, loader in sources:
                path = RAW / source_name

                if not path.exists():
                    print(f"ERROR: Missing input file: {path}")
                    return 2

                records = loader()

                rate = process_source(
                    source_name,
                    records,
                    clean_file,
                    quarantine_file,
                    seen
                )

                rejection_rates.append(rate)

    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}")
        return 2

    with CLEAN.open(encoding="utf-8") as file:
        clean_count = sum(1 for _ in file)

    with QUARANTINE.open(encoding="utf-8") as file:
        quarantine_count = sum(1 for _ in file)

    print("\nQuality gate summary")
    print(f"Clean records: {clean_count}")
    print(f"Quarantined records: {quarantine_count}")
    print(f"Clean output: {CLEAN}")
    print(f"Quarantine output: {QUARANTINE}")

    if any(rate > 25 for rate in rejection_rates):
        print("QUALITY GATE FAILED: rejection rate exceeded 25%.")
        return 5

    print("QUALITY GATE PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
