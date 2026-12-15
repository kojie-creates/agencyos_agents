#!/bin/bash
# Direct service startup script for AgencyOS Compliance Engine

echo "Starting AgencyOS Compliance Services Directly..."

# Function to log with timestamp
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"
}

# Check Python path
if [ -z "$VIRTUAL_ENV" ]; then
    log "ERROR: Virtual environment not activated. Activating..."
    source .agencyos_virtenv/Scripts/Activate.ps1
fi

log "Checking Python..."
python --version || { log "Python not found"; exit 1; }

log "Loading environment variables from .env file..."
if [ -f .env ]; then
    set -a && source .env && set +a
else
    log "WARNING: .env file not found. Using default values."
fi

log "Starting Compliance Engine main.py..."
nohup python main.py > logs/compliance_engine.log 2>&1 &
ENGINE_PID=$!
echo $ENGINE_PID > logs/engine.pid

log "Compliance Engine started with PID: $ENGINE_PID"
log "Log output: logs/compliance_engine.log"

# Wait for startup and check health
sleep 5
log "Waiting for service to initialize..."

echo ""
echo "Service is starting. Check logs with:"
echo "  tail -f logs/compliance_engine.log"
echo ""
echo "Or monitor the process:"
echo "  ps aux | grep python"
