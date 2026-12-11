#!/bin/bash
# =============================================================================
# WQ-AGENT-PING-001-IMPL - Run Health Check F3 via CLI
# =============================================================================
# Usage: ./healthcheck-f3-run.sh [OPTIONS]
# Examples:
#   ./healthcheck-f3-run.sh           # Use environment variables
#   ./healthcheck-f3-run.sh --host my-rabbitmq.local
# =============================================================================

set -e

# Default values (can be overridden via command line or .env file)
RABBITMQ_HOST="${RABBITMQ_HOST:-localhost}"
RABBITMQ_PORT="${RABBITMQ_PORT:-5672}"
RABBITMQ_USER="${RABBITMQ_USER:-isig_admin}"
RABBITMQ_PASSWORD="${RABBITMQ_PASSWORD:}"
RABBITMQ_VHOST="${RABBITMQ_VHOST:-/}"

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --host) RABBITMQ_HOST="$2"; shift 2;;
        --port) RABBITMQ_PORT="$2"; shift 2;;
        --user) RABBITMQ_USER="$2"; shift 2;;
        --password) RABBITMQ_PASSWORD="$2"; shift 2;;
        --vhost) RABBITMQ_VHOST="$2"; shift 2;;
        *) echo "Unknown option: $1"; exit 1;;
    esac
done

# Validate password is set
if [ -z "$RABBITMQ_PASSWORD" ]; then
    read -sp "Enter RabbitMQ password for ${RABBITMQ_USER}: " RABBITMQ_PASSWORD
    echo ""
fi

echo "=========================================="
echo "WQ-AGENT-PING-001-IMPL Health Check F3"
echo "=========================================="
echo "Host: ${RABBITMQ_HOST}:${RABBITMQ_PORT}"
echo "Vhost: ${RABBITMQ_VHOST}"
echo ""

# Run health check using Python module (if available) or REST API calls
python3 << EOF
import os
os.environ['RABBITMQ_HOST'] = '${RABBITMQ_HOST}'
os.environ['RABBITMQ_PORT'] = '${RABBITMQ_PORT}'
os.environ['RABBITMQ_USER'] = '${RABBITMQ_USER}'
os.environ['RABBITMQ_PASSWORD'] = '${RABBITMQ_PASSWORD}'
os.environ['RABBITMQ_VHOST'] = '${RABBITMQ_VHOST}'

from topology_health_check import HealthCheck

try:
    hc = HealthCheck()
    results = hc.comprehensive_health_check()

    print(f"\n{'='*60}")
    print(f"Health Check F3 - Overall Status: {results['overall_status'].upper()}")
    print(f"Timestamp: {results['timestamp']}")
    print('='*60)

    for check_name, result in results['results'].items():
        status = result['status']
        emoji = "✅" if status == 'ok' else ("⚠️" if status == 'warning' else "❌")

        print(f"\n{emoji} {check_name.replace('_', ' ').title()}")
        for key, value in result.items()::
            if key not in ['status', 'timestamp']:
                print(f"   - {key}: {value}")

except Exception as e:
    print(f"\n❌ Health Check Failed: {str(e)}")
EOF

echo ""
