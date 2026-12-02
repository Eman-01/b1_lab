#!/bin/bash

set -e

echo "=================================="
echo " TELEMETRY INGESTION PIPELINE"
echo "=================================="

echo
echo "[1/3] Running API harvester..."
python3 src/api_harvester.py

echo
echo "[2/3] Running quality gate..."
python3 src/quality_gate.py

echo
echo "[3/3] Loading SQLite database..."
python3 src/db_loader.py

echo
echo "=================================="
echo " PIPELINE COMPLETED SUCCESSFULLY"
echo "=================================="
