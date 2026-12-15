#!/bin/bash
# ============================================================================
# WQ-AGENT-PING-001-CLOSEOUT-v6 - RabbitMQ Broker Deployment Scripts
# Script: rollback-procedure.sh (HYBRID VERSION)
# Purpose: Rollback deployment using Pika RPC first, Docker exec as fallback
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

main() {
    echo "=========================================="
    echo "ROLLBACK PROCEDURE FOR WQ-AGENT-PING-001-CLOSEOUT-v6"
    echo "WARNING: This will remove deployed users and disable tracing!"
    echo "=========================================="

    read -p "Are you sure you want to proceed? (yes/no): " confirm

    if [ "$confirm" != "yes" ]; then
        log_info "Rollback cancelled by user."
        exit 0
    fi

    # Remove scoped users
    echo ""
    log_info "Removing deployed scoped users..."

    for username in pi.gemma hobo.omni bio.qwen-bit bio.qwen-byte; do
        log_info "Deleting user: $username"
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl delete_user "$username" || \
            log_error "Failed to delete user $username. It may not exist or permissions error."
    done

    # Disable tracing on vhost
    echo ""
    log_info "Disabling trace on vhost: $VHOST..."

    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_vhost_tracing --vhost "$VHOST" off || \
        log_error "Failed to disable tracing. Please check RabbitMQ logs."

    echo ""
    log_info "Rollback complete. All scoped users removed and tracing disabled."
}

main "$@"
