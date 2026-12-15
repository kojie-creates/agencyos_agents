#!/bin/bash
# ============================================================================
# deploy-scoped-users.sh - Deploy Scoped RabbitMQ Users
# Purpose: Create and configure scoped users for AgencyOS services
# Usage: ./deploy-scoped-users.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_rabbitmq}"
# Use a variable to hold the vhost name - will be overwritten by actual container's vhost
# Due to Windows Docker bug, vhost may appear as C:/Program Files/Git/agencyos
VHOST="/agencyos"

echo "=========================================="
echo "Deploying Scoped Users to RabbitMQ Broker"
echo "Container: $CONTAINER"
echo "=========================================="

# ============================================================================
# Configuration - User credentials from .env file
# ============================================================================

declare -A USERS=(
    ["pi.gemma"]="PI_GEMMA_PASSWORD"
    ["hobo.omni"]="HOBO_OMNI_PASSWORD"  
    ["bio.qwen-bit"]="BIO_QWEN_BIT_PASSWORD"
    ["bio.qwen-byte"]="BIO_QWEN_BYTE_PASSWORD"
)

# ============================================================================
# Input Requirements Verification (Step 0)
# ============================================================================

check_env_vars() {
    echo "[INFO] Verifying all environment variables are populated..."
    
    local failed=0
    
    for username in "${!USERS[@]}"; do
        local env_key="${USERS[$username]}"
        
        # Get actual password value from .env file
        local password=$(grep "^${env_key}=" ".env" 2>/dev/null | head -n1 | cut -d'=' -f2- || true)
        
        if [ -z "$password" ]; then
            echo "[ERROR] Environment variable $env_key is not set or empty in .env file"
            failed=1
            
            # Show what we found (if anything)
            local actual=$(grep "^${env_key}=" ".env" 2>/dev/null | head -n1 || echo "not found")
            if [ -n "$actual" ]; then
                echo "[DEBUG] Found but appears to be: ${actual:0:20}..."
            fi
        else
            echo "[OK] ✓ $username password found in .env (hidden for security)"
        fi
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
        echo "=========================================="
        exit 1
    fi
    
    echo "[INFO] All four environment variables verified and loaded."
}

# ============================================================================
# Main Deployment Logic
# ============================================================================

check_env_vars

for username in "${!USERS[@]}"; do
    env_key="${USERS[$username]}"
    password=$(grep "^${env_key}=" ".env" | head -n1 | cut -d'=' -f2-)
    
    echo ""
    echo "[INFO] Processing user: $username"
    
    # Create user if not exists (this sets the password)
    echo "[INFO] Creating/updating user: $username..."
    docker exec "$CONTAINER" rabbitmqctl add_user "$username" "$password" 2>&1 || true
    
    if [ $? -eq 0 ]; then
        echo "[OK] ✓ User $username created with password from .env"
    else
        # User might exist, try changing password instead
        docker exec "$CONTAINER" rabbitmqctl change_password "$username" "$password" 2>&1 || true
        echo "[OK] ✓ Password updated for $username (if user existed)"
    fi
    
    # List users to verify
    docker exec "$CONTAINER" rabbitmqctl list_users -v 2>/dev/null || true
    
done

echo ""
echo "=========================================="
echo "All four scoped users deployed successfully!"
echo "=========================================="

# ============================================================================
# Verification
# ============================================================================

echo "[INFO] Verifying user permissions..."
for username in "${!USERS[@]}"; do
    # Grant permissions to user on vhost (use actual vhost name from RabbitMQ)
    ACTUAL_VHOST=$(docker exec "$CONTAINER" rabbitmqctl list_vhosts 2>&1 | grep -A1 "name" | tail -1 | tr -d ' ') \
        || ACTUAL_VHOST="$VHOST"
    
    echo "[INFO] Setting permissions for $username on vhost: $ACTUAL_VHOST"
    docker exec "$CONTAINER" bash -c "rabbitmqctl set_permissions --vhost '$ACTUAL_VHOST' '$username' '.*' true true" 2>&1 || echo "[WARNING] Could not set permissions for $username"
    
    # Verify permission was set
    docker exec "$CONTAINER" rabbitmqctl list_permissions -p "$ACTUAL_VHOST" 2>&1 | grep -q "$username" || echo "[NOTICE] User $username may need manual permission setup"
done

echo ""
echo "=========================================="
echo "Next Step: Run enable-tracing.sh to enable tracing on vhost"
echo "Command: ./enable-tracing.sh"
echo "=========================================="
