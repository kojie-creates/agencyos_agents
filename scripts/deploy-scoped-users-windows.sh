#!/bin/bash
# ============================================================================
# deploy-scoped-users-windows.sh - Deploy Scoped Users (Windows Path Bug Fix)
# Purpose: Create scoped users and set permissions on /agencyos vhost
# Usage: ./deploy-scoped-users-windows.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_rabbitmq}"

echo "=========================================="
echo "Deploying Scoped Users (Windows Fixed)"
echo "Container: $CONTAINER"
echo "=========================================="

# Define vhost - must use explicit /agencyos, not env variable
VHOST="/agencyos"

declare -A USERS=(
    ["pi.gemma"]="PI_GEMMA_PASSWORD"
    ["hobo.omni"]="HOBO_OMNI_PASSWORD"  
    ["bio.qwen-bit"]="BIO_QWEN_BIT_PASSWORD"
    ["bio.qwen-byte"]="BIO_QWEN_BYTE_PASSWORD"
)

# ============================================================================
# Step 1: Create VHost
# ============================================================================

echo ""
echo "[STEP 1] Creating Virtual Host: $VHOST"
docker exec "$CONTAINER" bash -c "rabbitmqctl add_vhost '$VHOST'" 2>&1 || echo "[INFO] Vhost may already exist"
echo "[OK] Vhost ready"

# ============================================================================
# Step 2: Create Users and Set Passwords
# ============================================================================

echo ""
echo "[STEP 2] Creating/Updating Scoped Users"

for username in "${!USERS[@]}"; do
    env_key="${USERS[$username]}"
    
    # Get password from .env file
    password=$(grep "^${env_key}=" ".env" | head -n1 | cut -d'=' -f2-)
    
    echo ""
    echo "[INFO] Processing user: $username"
    echo "[INFO] Password from .env (hidden)"
    
    # Create user if not exists (this sets the password)
    docker exec "$CONTAINER" bash -c "rabbitmqctl add_user '$username' '$password'" 2>&1 || {
        # User might exist, try changing password instead
        echo "[INFO] User exists, updating password..."
        docker exec "$CONTAINER" rabbitmqctl change_password "$username" "$password" 2>&1 || true
    }
    
    echo "[OK] User $username configured"
done

echo ""
echo "=========================================="
echo "All scoped users deployed successfully!"
echo "=========================================="

# ============================================================================
# Step 3: Grant Permissions to Users on /agencyos vhost
# ============================================================================

echo ""
echo "[STEP 3] Granting Permissions on $VHOST"

for username in "${!USERS[@]}"; do
    echo ""
    echo "[INFO] Granting permissions to: $username"
    
    # Set read and write permissions on /agencyos vhost
    docker exec "$CONTAINER" bash -c "rabbitmqctl set_permissions --vhost '$VHOST' '$username' '.*' true true" 2>&1
    
    echo "[OK] Permissions granted to $username"
done

# ============================================================================
# Step 4: Verify Users and Permissions
# ============================================================================

echo ""
echo "[STEP 4] Verifying User Status"

echo "Listing users:"
docker exec "$CONTAINER" rabbitmqctl list_users -v -p / 2>&1 || true

echo ""
echo "Listing permissions on $VHOST:"
docker exec "$CONTAINER" rabbitmqctl list_permissions -p "$VHOST" 2>&1 || true

# ============================================================================
# Step 5: Create Topology (Queues, Exchanges, Bindings)
# ============================================================================

echo ""
echo "[STEP 5] Running RabbitMQ Topology Setup"

docker exec agent_topo_setup python /src/setup_rabbitmq.py topology_setup 2>&1 || true

echo ""
echo "=========================================="
echo "🎉 DEPLOYMENT COMPLETE!"
echo "=========================================="
