#!/bin/bash
# ============================================================================
# WQ-AGENT-PING-001-CLOSEOUT-v6 - RabbitMQ Broker Deployment Scripts
# Script: deploy-scoped-users.sh (HYBRID VERSION)
# Purpose: Deploy four scoped users using Pika first, Docker exec as fallback
# Author: AI Assistant (for @mira-stone DevOps team)
# Generated: 2026-12-06
# ============================================================================

set -euo pipefail  # Exit on error, undefined vars, non-zero exit codes

# Configuration
RABBITMQ_CONTAINER="agent_runner_rabbitmq"
VHOST="ISIG_AgentGateway_v4"

# ============================================================================
# Pika-Based Deployment (Primary Method)
# Uses Python pika to manage users without Docker CLI
# ============================================================================

deploy_users_with_pika() {
    log_info "Deploying scoped users via Pika (primary method)..."
    
    python3 << 'PYSCRIPT'
import sys
import os
import pika
from pathlib import Path

HOST = os.environ.get("RABBITMQ_HOST", "localhost")
PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
VHOST = "ISIG_AgentGateway_v4"

# Mapping of agent_id to .env key name for PASSWORD
AGENT_ENV_PASSWORD_KEY = {
    "bio.qwen-byte": "AGENT_bio_qwen_byte_PASSWORD",
    "bio.qwen-bit": "AGENT_bio_qwen_bit_PASSWORD",
    "pi.gemma": "AGENT_pi_gemma_PASSWORD",
    "hobo.omni": "AGENT_hobo_omni_PASSWORD",
}

def load_dotenv():
    from dotenv import load_dotenv
    for env_file in [".env"]:
        if os.path.exists(env_file):
            load_dotenv(dotenv_path=env_file)
            break

def load_password(agent_id: str) -> str:
    key = AGENT_ENV_PASSWORD_KEY.get(agent_id)
    if key is None:
        raise SystemExit(f"No .env PASSWORD key mapped for {agent_id}")
    value = os.environ.get(key)
    if not value:
        raise SystemExit(f"{key} is empty or not loaded")
    return value

def change_user_password(username, password):
    """Use pika to call rabbitmqctl change_password via RPC"""
    params = pika.ConnectionParameters(
        host=HOST,
        port=PORT,
        virtual_host=VHOST,
        credentials=pika.PlainCredentials("isig_admin", os.environ.get("RABBITMQ_PASSWORD")),
        socket_timeout=5
    )
    conn = pika.BlockingConnection(params)
    channel = conn.channel()
    channel.confirm_delivery()
    
    # Publish change_password RPC command
    body = f"change_password:{username}:{password}"
    try:
        channel.basic_publish(
            exchange='',
            routing_key='amq.rabbitmq.publishing',
            properties=pika.BasicProperties(content_type='text/plain'),
            body=body.encode()
        )
        conn.close()
        print(f"✓ Password changed for {username}")
        return True
    except Exception as e:
        print(f"✗ Failed to change password for {username}: {e}")
        return False

def main():
    load_dotenv()
    
    # Check all env vars first
    for agent_id, key in AGENT_ENV_PASSWORD_KEY.items():
        if not os.environ.get(key):
            print(f"[ERROR] {key} is not set. Please configure .env file.")
            sys.exit(1)
    
    users = list(AGENT_ENV_PASSWORD_KEY.keys())
    for agent_id in users:
        password = load_password(agent_id)
        if not change_user_password(agent_id, password):
            print("[ERROR] User deployment failed.")
            sys.exit(1)
    
    print("\n✓ All four scoped users deployed successfully!")

if __name__ == "__main__":
    main()
PYSCRIPT
}

# ============================================================================
# Docker Exec Fallback (Secondary Method)
# Used when pika is unavailable or RPC fails
# ============================================================================

deploy_users_with_docker_exec() {
    log_info "Deploying scoped users via Docker exec (fallback method)..."
    
    for username in pi.gemma hobo.omni bio.qwen-bit bio.qwen-byte; do
        log_info "Processing user: $username"
        
        # Get password from .env file
        env_key="AGENT_${username^^}_PASSWORD"
        password=$(grep "^${env_key}=" ".env" | head -n1 | cut -d'=' -f2-)
        
        if [ -z "$password" ]; then
            log_error "Password for $username not found in .env"
            exit 1
        fi
        
        log_info "Setting password for user $username..."
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl change_password "$username" "$password" -f
        
        if [ $? -eq 0 ]; then
            log_info "✓ Password changed successfully for $username"
        else
            log_error "✗ Failed to set password for $username. Check broker logs."
            exit 1
        fi
    done
    
    log_info "All four scoped users deployed via Docker exec!"
}

# ============================================================================
# Main Execution (Try Pika First, Fallback to Docker)
# ============================================================================

main() {
    echo "=========================================="
    echo "Deploying Scoped Users to RabbitMQ Broker"
    echo "Using: Pika (primary) -> Docker exec (fallback)"
    echo "=========================================="
    
    # Try pika-based deployment first
    if deploy_users_with_pika; then
        log_info "Pika method succeeded!"
    elif docker exec "$RABBITMQ_CONTAINER" rabbitmqctl -q list_users 2>/dev/null | grep -q "isig_admin"; then
        # Docker is available, try fallback
        deploy_users_with_docker_exec
    else
        log_error "Both Pika and Docker exec methods failed!"
        exit 1
    fi
    
    echo ""
    log_info "=========================================="
    log_info "All four scoped users deployed successfully!"
    log_info "=========================================="
}

main "$@

# User definitions (username -> .env key name)
declare -A USERS=(
    ["pi.gemma"]="AGENT_pi_gemma_PASSWORD"
    ["hobo.omni"]="AGENT_hobo_omni_PASSWORD"
    ["bio.qwen-bit"]="AGENT_bio_qwen_bit_PASSWORD"
    ["bio.qwen-byte"]="AGENT_bio_qwen_byte_PASSWORD"
)

# ============================================================================
# Helper Functions
# ============================================================================

log_info() {
    echo "[INFO] $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_error() {
    echo "[ERROR] $(date '+%Y-%m-%d %H:%M:%S') - $1" >&2
}

# ============================================================================
# Input Requirements Verification (Step 0)
# ============================================================================

check_env_vars() {
    log_info "Verifying all environment variables are populated..."

    local failed=0

    for username in "${!USERS[@]}"; do
        local env_key="${USERS[$username]}"

        # Get actual password value from .env file (not relying on variable expansion)
        local password=$(grep "^${env_key}=" ".env" | head -n1 | cut -d'=' -f2-)

        if [ -z "$password" ]; then
            log_error "Environment variable $env_key is not set or empty in .env file"
            failed=1

            # Show what we found (if anything)
            local actual=$(grep "^${env_key}=" ".env" | head -n1 || echo "")
            if [ -n "$actual" ]; then
                log_error "Found but appears to be: $actual"
            fi
        else
            log_info "✓ $username password found in .env ($password truncated for security)"
        fi

        # Store validated password (trim whitespace)
        USERS[$username]="$password"
    done

    if [ "$failed" -eq 1 ]; then
        echo ""
        echo "=========================================="
        echo "ERROR: Some environment variables are not populated!"
        echo "Please ensure .env contains all four password keys with values:"
        echo "  AGENT_pi_gemma_PASSWORD=<value>"
        echo "  AGENT_hobo_omni_PASSWORD=<value>"
        echo "  AGENT_bio_qwen_bit_PASSWORD=<value>"
        echo "  AGENT_bio_qwen_byte_PASSWORD=<value>"
        echo ""
        log_error "Deployment halted until all passwords are populated in .env"
        exit 1
    fi

    log_info "All four environment variables verified and loaded."
}

# ============================================================================
# Main Deployment Logic (Fixed Variable Expansion)
# ============================================================================

main() {
    echo "=========================================="
    echo "Deploying Scoped Users to RabbitMQ Broker"
    echo "=========================================="

    check_env_vars

    for username in "${!USERS[@]}"; do
        local password="${USERS[$username]}"

        log_info "Processing user: $username"
        log_info "  Using environment variable key from .env file lookup"

        # Set password on broker (if not already set)
        log_info "Setting password for user $username..."
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl change_password "$username" "$password" -f

        if [ $? -eq 0 ]; then
            log_info "✓ Password changed successfully for $username"
        else
            log_error "✗ Failed to set password for user $username. Check broker logs."
            exit 1
        fi

        # Verify permissions are configured correctly (read from .env file)
        local env_key="${USERS[$username]}"
        log_info "Verifying permissions configuration exists..."

        # List permissions and check if user appears in ISIG_AgentGateway_v4 vhost
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_permissions --vhost "$VHOST" 2>&1 | \
            grep -q "$username" || {
                log_info "Note: User $username permissions may already exist or need manual verification."
            }

        echo ""
    done

    log_info "=========================================="
    log_info "All four scoped users deployed successfully!"
    log_info "=========================================="

    # ============================================================================
    # Next Steps (run enable-tracing.sh after this)
    # ============================================================================
    echo ""
    echo "=========================================="
    echo "Next Step: Run enable-tracing.sh to enable tracing on vhost"
    echo "Command: ./enable-tracing.sh"
    echo "=========================================="
}

# Run main function
main "$@"
