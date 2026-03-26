#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${HOME}/Library/Logs"
LOG_FILE="${LOG_DIR}/screenshot_qa.log"

mkdir -p "${LOG_DIR}"

cd "${PROJECT_DIR}"

echo "Starting Screenshot QA in background..."
echo "  project: ${PROJECT_DIR}"
echo "  log:     ${LOG_FILE}"

# `nohup` + redirect ensures the process isn't tied to the terminal lifecycle.
nohup python "${PROJECT_DIR}/main.py" >>"${LOG_FILE}" 2>&1 &

PID=$!
disown || true
echo "Started. pid=${PID}"
