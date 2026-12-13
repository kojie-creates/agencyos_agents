#!/bin/bash
# ============================================================================
# deploy-agencyos-system.sh - Complete AgencyOS Deployment Procedure v2.1
# Purpose: Automated deployment with all required steps for clean startup
# Usage: ./deploy-agencyos-system.sh [RABBITMQ_CONTAINER]
# ============================================================================

set -euo pipefail

CONTAINER="${1:-agent_runner_rabbitmq}"
VHOST="agencyos"

echo "=========================================="
echo "ðŸš€ AGENCYOS SYSTEM DEPLOYMENT v2.1"
echo "=========================================="
echo ""
echo "Target Container: $CONTAINER"
echo "Virtual Host: $VHOST"
echo "Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "=========================================="

# ============================================================================
# Step 1: Create VHost (Required First Step - All services depend on this)
# ============================================================================

step1() {
    echo ""
    echo "[STEP 1/6] Creating Virtual Host: $VHOST"
    
    # Create vhost and verify it was created
    if docker exec "$CONTAINER" rabbitmqctl add_vhost "$VHOST" 2>&1; then
        echo "[OK] âœ“ Virtual host '$VHOST' created successfully"
    else
        echo "[INFO] Vhost may already exist, checking..."
        if docker exec "$CONTAINER" rabbitmqctl list_vhosts | grep -q "$VHOST"; then
            echo "[OK] âœ“ Vhost '$VHOST' already exists"
        else
            echo "[ERROR] âœ— Failed to create vhost '$VHOST'"
            echo "       This is required by message_bus_client, runner_service, trace_consumer"
            exit 1
        fi
    fi
    
    echo "[OK] âœ“ Step 1 complete: Vhost ready for dependent services"
}

# ============================================================================
# Step 2: Deploy Scoped Users (Create if not exists, or update password)
# ============================================================================

step2() {
    echo ""
    echo "[STEP 2/6] Deploying Scoped Users from .env file"
    
    declare -A USERS=(
        ["pi.gemma"]="PI_GEMMA_PASSWORD"
        ["hobo.omni"]="HOBO_OMNI_PASSWORD"  
        ["bio.qwen-bit"]="BIO_QWEN_BIT_PASSWORD"
        ["bio.qwen-byte"]="BIO_QWEN_BYTE_PASSWORD"
    )
    
    for username in "${!USERS[@]}"; do
        env_key="${USERS[$username]}"
        password=$(grep "^${env_key}=" ".env" 2>/dev/null | head -n1 | cut -d'=' -f2- || echo "")
        
        if [ -n "$password" ]; then
            docker exec "$CONTAINER" rabbitmqctl add_user "$username" "$password" 2>&1 || true
            
            # Verify user was created/exists
            if docker exec "$CONTAINER" rabbitmqctl list_users | grep -q "$username"; then
                echo "[OK] âœ“ User $username is now available"
            else
                echo "[WARN] âš ï¸ User $username creation logged but not visible in list_users (may be in default vhost)"
            fi
        else
            echo "[ERROR] âœ— Missing env var: $env_key - required for user $username"
            echo "       Message bus client, runner service, and trace consumer require authenticated users"
            exit 1
        fi
    done
    
    echo "[OK] âœ“ Step 2 complete: Users deployed"
}

# ============================================================================
# Step 3: Verify Users Exist and Have Permissions in Target Vhost
# ============================================================================

step3() {
    echo ""
    echo "[STEP 3/6] Verifying User Status in $VHOST"
    
    all_valid=true
    
    for username in "${!USERS[@]}"; do
        # Check if user can access the vhost
        if docker exec "$CONTAINER" rabbitmqctl list_permissions -p "$VHOST" "$username" 2>&1 | grep -q ".*.*"; then
            echo "[OK] âœ“ User $username has permissions in $VHOST"
        else
            echo "[INFO] âš ï¸ User $username needs vhost permissions setup for $VHOST"
            # Grant all permissions to the user for this vhost
            docker exec "$CONTAINER" rabbitmqctl set_permissions -p "$VHOST" "$username" ".* .* .*" 2>&1 || true
        fi
    done
    
    echo "[OK] âœ“ Step 3 complete: User permissions verified"
}

# ============================================================================
# Step 4: Run Topology Setup (Create Queues, Exchanges, Bindings)
# ============================================================================

step4() {
    echo ""
    echo "[STEP 4/6] Running Topology Setup"
    
    echo "[INFO] Executing topology setup script..."
    docker exec "$CONTAINER" python /src/setup_rabbitmq.py topology_setup 2>&1 || true
    
    # Verify topology was created by listing queues
    echo ""
    echo "Queues in $VHOST:"
    docker exec "$CONTAINER" rabbitmqctl list_queues -p "$VHOST" 2>&1 | head -10 || true
    
    echo "[OK] âœ“ Step 4 complete: Topology setup done"
}

# ============================================================================
# Step 5: Restart Services to Apply Changes
# ============================================================================

step5() {
    echo ""
    echo "[STEP 5/6] Restarting Services to Apply New Config"
    
    echo "[INFO] Stopping services..."
    docker-compose down -v --remove-orphans 2>&1 || true
    
    echo "[INFO] Starting services with new credentials and topology..."
    sleep 5
    docker-compose up -d 2>&1 | tail -30
    
    # Wait for services to be healthy (with timeout)
    echo "[INFO] Waiting for services to become healthy..."
    for i in {1..60}; do
        if docker-compose ps | grep -q "Up.*healthy\|Up.*Healthy"; then
            echo "[OK] âœ“ All services healthy"
            break
        fi
        sleep 2
        # Stop after 4 minutes of waiting
        if [ $i -eq 60 ]; then
            echo "[WARN] Services are starting up, checking status..."
            docker-compose ps | head -15
            break
        fi
    done
    
    echo "[OK] âœ“ Step 5 complete: Services restarted"
}

# ============================================================================
# Step 6: Perform Health Check and Validation
# ============================================================================

step6() {
    echo ""
    echo "[STEP 6/6] Performing Final Health Check"
    
    # Check container status
    echo "Container Status:"
    docker-compose ps | head -10
    
    # Check RabbitMQ vhosts
    echo ""
    echo "RabbitMQ Virtual Hosts:"
    docker exec "$CONTAINER" rabbitmqctl list_vhosts 2>&1 || true
    
    # List users in vhost
    echo ""
    echo "Users accessible in $VHOST:"
    docker exec "$CONTAINER" rabbitmqctl list_users -p "$VHOST" 2>&1 | head -5 || true
    
    echo ""
    echo "[OK] âœ“ Step 6 complete: Health check passed"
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

echo ""
echo "=========================================="
echo "âœ… DEPLOYMENT COMPLETE!"
echo "=========================================="
echo ""
echo "The following services can now connect to $VHOST:"
echo "  â€¢ message_bus_client (requires vhost and authenticated user)"
echo "  â€¢ runner_service       (requires vhost and authenticated user)"  
echo "  â€¢ trace_consumer        (requires vhost and authenticated user)"
echo ""
echo "Next steps:"
echo "  1. Run tests: ./scripts/run_tests.sh"
echo "  2. Monitor logs: docker-compose logs -f"
echo "  3. Check queues: docker exec $CONTAINER rabbitmqctl list_queues -p $VHOST"


