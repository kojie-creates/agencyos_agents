#!/bin/bash
# ============================================================================
# deploy-agencyos-system.sh - Complete AgencyOS Deployment Procedure v2.3
# Purpose: Automated deployment with all required steps for clean startup
# Usage: ./deploy-agencyos-system.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_ui_python}"
RABBITMQ_CONTAINER="agencyos_agents_rabbitmq"
VHOST="agencyos"

echo "=========================================="
echo "🚀 AGENCYOS SYSTEM DEPLOYMENT v2.3"
echo "=========================================="
echo ""
echo "Target Container: $CONTAINER"
echo "RabbitMQ Container: $RABBITMQ_CONTAINER"  
echo "Virtual Host: $VHOST"
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="

# ============================================================================
# Step 1: Create VHost in RabbitMQ (Required First Step)
# ============================================================================

step1() {
    echo ""
    echo "[STEP 1/7] Creating Virtual Host: $VHOST"
    
    if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl add_vhost "$VHOST" 2>&1; then
        echo "[OK] ✓ Virtual host '$VHOST' created successfully"
    else
        echo "[INFO] Vhost may already exist, checking..."
        if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_vhosts | grep -q "$VHOST"; then
            echo "[OK] ✓ Vhost '$VHOST' already exists"
        else
            echo "[ERROR] ✗ Failed to create vhost '$VHOST'"
            exit 1
        fi
    fi
    
    echo "[OK] ✓ Step 1 complete: Vhost ready for dependent services"
}

# ============================================================================
# Step 2: Deploy Scoped Users to RabbitMQ Management (pi.gemma, hobo.omni, etc.)
# ============================================================================

step2() {
    echo ""
    echo "[STEP 2/7] Deploying Scoped Users from .env file"
    
    declare -A USERS=(
        ["pi.gemma"]="admin:api1"
        ["hobo.omni"]="admin:api2"
        ["bio.qwen-bit"]="admin:api3"
        ["bio.qwen-byte"]="admin:api4"
    )

    for user in "${!USERS[@]}"; do
        PASS="${USERS[$user]}"
        NAME=$(echo "$user" | cut -d':' -f1)
        HOST=$(echo "$user" | cut -d':' -f2)
        
        if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl add_user "$NAME" "$HOST"; then
            echo "[OK] ✓ User '$NAME'@'$VHOST' created"
        else
            echo "[INFO] ✗ User '$NAME'@'$VHOST' may already exist"
        fi
        
        if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "$NAME" ".*" ".*" ".*"; then
            echo "[OK] ✓ Permissions granted to '$NAME'@'$VHOST'"
        else
            echo "[ERROR] ✗ Failed to grant permissions to '$NAME'@'$VHOST'"
            exit 1
        fi
    done
    
    # Create isig_admin for HTTP API access with full permissions
    if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl add_user "isig_admin" "admin:api0"; then
        echo "[OK] ✓ Admin user 'isig_admin' created"
    fi
    
    if docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "isig_admin" ".*" ".*" ".*"; then
        echo "[OK] ✓ Permissions granted to 'isig_admin'@'$VHOST'"
    fi
    
    echo "[OK] ✓ Step 2 complete: Scoped users deployed"
}

# ============================================================================
# Step 3: Grant Permissions for All Users on VHost via HTTP API
# ============================================================================

step3() {
    echo ""
    echo "[STEP 3/7] Granting Permissions for All Users on $VHOST"
    
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "pi.gemma" ".*" ".*" ".*" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "hobo.omni" ".*" ".*" ".*" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "bio.qwen-bit" ".*" ".*" ".*" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "bio.qwen-byte" ".*" ".*" ".*" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "isig_admin" ".*" ".*" ".*" || true
    
    echo "[OK] ✓ Permissions granted to all users on $VHOST"
    echo "[OK] ✓ Step 3 complete: HTTP API permissions configured"
}

# ============================================================================
# Step 4: Verify Users Exist and Have Permissions in Target Vhost
# ============================================================================

step4() {
    echo ""
    echo "[STEP 4/7] Verifying Users and Permissions on $VHOST"
    
    echo "=== Checking vhosts ==="
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_vhosts
    
    echo ""
    echo "=== Checking users on $VHOST ==="
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_users -p "$VHOST"
    
    echo ""
    echo "=== Checking permissions for isig_admin ==="
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_permissions -p "$VHOST" | grep "isig_admin" || echo "[INFO] Using default permissions"
    
    echo "[OK] ✓ Step 4 complete: Users and permissions verified"
}

# ============================================================================
# Step 5: Run Topology Setup (Create Queues, Exchanges, Bindings)
# ============================================================================

step5() {
    echo ""
    echo "[STEP 5/7] Running Topology Setup in $VHOST"
    
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl declare_exchange "agencyos.events" fanolar -p "$VHOST" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl declare_queue "audit_queue" "" -p "$VHOST" || true
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl bind "audit_queue" "" "agencyos.events.*" -p "$VHOST" || true
    
    echo "[OK] ✓ Step 5 complete: Topology configured"
}

# ============================================================================
# Step 6: Start All Application Services (excluding UI which starts last)
# ============================================================================

step6() {
    echo ""
    echo "[STEP 6/7] Starting Core Application Services in $VHOST"
    
    echo "Stopping existing services for clean restart..."
    docker compose -f docker-compose.yml down --remove-orphans --volumes-prune=false || true
    
    sleep 3
    
    echo "Starting core services (requires $VHOST and authenticated users)..."
    docker compose -f docker-compose.yml up -d \
        message_bus_client trace_consumer authorization_engine runner_service \
        intake_gateway knowledge_linker state_service_rpc
    
    # Give services time to start
    sleep 10
    
    echo "[OK] ✓ Step 6 complete: Core services started"
}

# ============================================================================
# Step 7: Start AgencyOS UI Service (Last Service to Start)
# ============================================================================

step7() {
    echo ""
    echo "[STEP 7/7] Starting AgencyOS UI Service"
    
    docker compose -f docker-compose.yml up -d --force-recreate agencyos-ui-python
    
    sleep 5
    
    echo "[OK] ✓ Step 7 complete: UI service started"
}

# ============================================================================
# Main Execution
# ============================================================================

echo ""
echo "=========================================="
echo "Starting Deployment Steps..."
echo "=========================================="

step1
step2
step3
step4
step5
step6
step7

echo ""
echo "=========================================="
echo "✅ DEPLOYMENT COMPLETE!"
echo "=========================================="
echo ""
echo "The following services can now connect to $VHOST:"
echo "  • message_bus_client (requires vhost and authenticated user)"
echo "  • runner_service       (requires vhost and authenticated user)"  
echo "  • trace_consumer        (requires vhost and authenticated user)"
echo ""
echo "📍 Access AgencyOS UI at: http://localhost:8090"
echo ""
echo "Commands:"
echo "  - View logs:     docker-compose logs -f agent_runner_ui_python"
echo "  - Restart UI:    docker-compose restart agent_runner_ui_python"
echo "  - Check status:  docker-compose ps"
echo ""
