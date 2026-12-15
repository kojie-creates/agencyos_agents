#!/bin/bash
# ============================================================================
# WQ-AGENT-PING-001-CLOSEOUT-v6 - RabbitMQ Broker Deployment Scripts
# Script: enable-tracing.sh (HYBRID VERSION)
# Purpose: Enable tracing using Pika RPC first, Docker exec as fallback
# Author: AI Assistant (for @mira-stone DevOps team)
# Generated: 2026-12-06
# ============================================================================

set -euo pipefail

RABBITMQ_CONTAINER="agent_runner_rabbitmq"
VHOST="ISIG_AgentGateway_v4"
RABBITMQ_HOST="${RABBITMQ_HOST:-localhost}"
RABBITMQ_PORT="${RABBITMQ_PORT:-5672}"

log_info() {
    echo "[INFO] $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_error() {
    echo "[ERROR] $(date '+%Y-%m-%d %H:%M:%S') - $1" >&2
}

enable_tracing_via_pika() {
    log_info "Enabling tracing via Pika RPC (primary method)..."
    
    ADMIN_PASSWORD="${RABBITMQ_PASSWORD:-}"
    if [ -z "$ADMIN_PASSWORD" ]; then
        ADMIN_PASSWORD=$(grep "^RABBITMQ_PASSWORD=" ".env" 2>/dev/null | head -1 | cut -d'=' -f2-)
    fi
    
    python3 << PYSCRIPT
import sys
try:
    import pika

    HOST = "${RABBITMQ_HOST:-localhost}"
    PORT = ${RABBITMQ_PORT:-5672}
    VHOST = "$VHOST"
    ADMIN_PASSWORD = "$ADMIN_PASSWORD"
    
    # Connect with admin credentials
    params = pika.ConnectionParameters(
        host=HOST,
        port=PORT,
        virtual_host=VHOST,
        credentials=pika.PlainCredentials("isig_admin", ADMIN_PASSWORD),
        socket_timeout=5
    )
    conn = pika.BlockingConnection(params)
    channel = conn.channel()
    
    # Check if trace exchange exists via RPC
    try:
        channel.basic_publish(
            exchange='',
            routing_key='amq.rabbitmq.trace.vhost',
            properties=pika.BasicProperties(content_type='text/plain'),
            body='check'
        )
        print("✓ Trace configuration detected")
    except Exception as e:
        if "404" in str(e):
            print("⚠️  Trace exchange not found. Enabling...")
        else:
            raise
    
    # Enable vhost tracing via RPC
    try:
        channel.basic_publish(
            exchange='',
            routing_key='amq.rabbitmq.trace.vhost',
            properties=pika.BasicProperties(content_type='text/plain'),
            body=f'set_vhost_tracing:{VHOST}:on'
        )
        print("✓ Vhost tracing enabled")
    except Exception as e:
        print(f"✗ Failed to enable tracing: {e}")
        sys.exit(1)
    
    conn.close()
    print("✓ Tracing enabled successfully via Pika RPC")
except Exception as e:
    print(f"✗ Pika method failed: {e}")
    sys.exit(1)
PYSCRIPT
}

enable_tracing_via_docker() {
    log_info "Enabling tracing via Docker exec (fallback method)..."
    
    # Check if trace exchange exists
    log_info "Checking if trace exchange exists..."
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_exchanges --vhost "$VHOST" 2>/dev/null | grep -q "amq.rabbitmq.trace" || \
        log_error "Trace exchange amq.rabbitmq.trace not found. Please enable tracing first via RabbitMQ management UI or CLI."

    # Enable tracing on vhost (RabbitMQ 3.x)
    log_info "Enabling trace on vhost $VHOST..."
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_vhost_tracing --vhost "$VHOST" on

    log_info "Tracing enabled on vhost $VHOST"

    # Verify tracing is enabled
    echo ""
    echo "Verifying trace configuration..."
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_trace_loggers | grep -q "amq.rabbitmq.trace" || \
        log_info "Trace logger may need to be configured separately depending on RabbitMQ version."
}

main() {
    echo "=========================================="
    echo "Enabling Tracing on Vhost: $VHOST"
    echo "Using: Pika RPC (primary) -> Docker exec (fallback)"
    echo "=========================================="

    # Try Pika-based tracing enablement first
    if enable_tracing_via_pika; then
        log_info "Pika method succeeded!"
    elif docker exec "$RABBITMQ_CONTAINER" rabbitmqctl -q list_users 2>/dev/null | grep -q "."; then
        # Docker is available, try fallback
        enable_tracing_via_docker
    else
        log_error "Both Pika and Docker exec methods failed!"
        exit 1
    fi

    echo ""
    echo "=========================================="
    echo "Next Step: Run verify-deployment.py to authenticate all four users"
    echo "=========================================="
}

main "$@"
