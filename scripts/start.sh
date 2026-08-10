#!/bin/bash
set -euo pipefail
SERVICE_TYPE="${SERVICE_TYPE:-dashboard}"

echo "╔══════════════════════════════════════════════════╗"
echo "║          DriftGuard - Starting Service           ║"
echo "╠══════════════════════════════════════════════════╣"
echo "║  Service: ${SERVICE_TYPE}"
echo "║  Python:  $(python --version)"
echo "║  Time:    $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "╚══════════════════════════════════════════════════╝"

case "$SERVICE_TYPE" in
    api)
        echo "[INFO] Starting FastAPI server on port 8000..."
        exec uvicorn driftguard.main:app \
            --host 0.0.0.0 \
            --port 8000 \
            --workers "${UVICORN_WORKERS:-1}" \
            --log-level "${LOG_LEVEL:-info}" \
            --access-log
        ;;
    dashboard)
        echo "[INFO] Starting Streamlit dashboard on port 8501..."
        exec streamlit run dashboard/app.py \
            --server.port 8501 \
            --server.address 0.0.0.0 \
            --server.headless true \
            --server.runOnSave false \
            --server.fileWatcherType none \
            --server.maxMessageSize 200 \
            --browser.gatherUsageStats false
        ;;
    *)
        echo "[ERROR] Unknown SERVICE_TYPE: ${SERVICE_TYPE}"
        exit 1
        ;;
esac
