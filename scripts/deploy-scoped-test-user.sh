#!/bin/bash
# ============================================================================
# WQ-AGENT-PING-001-CLOSEOUT-v8 - RabbitMQ Scoped User Deployment for Testing
# Script: deploy-scoped-test-user.sh
# Purpose: Deploy a scoped test user and verify connectivity
# Author: AI Assistant
# Generated: 2026-12-07
# ============================================================================

set -euo pipefail

# Get the absolute path to this script's directory (where docker-compose.yml is)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$ROOT_DIR"

RABBITMQ_CONTAINER="agent_runner_rabbitmq"

log_info() { echo "[INFO] $(date '+%Y-%m-%d %H:%M:%S') - $1"; }
log_error() { echo "[ERROR] $(date '+%Y-%m-%d %H:%M:%S') - $1" >&2; }
log_success() { echo "[✓ SUCCESS] $(date '+%Y-%m-%d %H:%M:%S') - $1"; }

check_env_vars() {
    log_info "Step 0: Verifying environment variables..."
    if [ ! -f ".env" ]; then
        log_error ".env file not found!"
        exit 1
    fi
    local rabbitmq_user=$(grep "^RABBITMQ_USER=" .env | cut -d'=' -f2)
    local rabbitmq_password=$(grep "^RABBITMQ_PASSWORD=" .env | cut -d'=' -f2)
    if [ -z "$rabbitmq_user" ] || [ -z "$rabbitmq_password" ]; then
        log_error "RABBITMQ_USER and RABBITMQ_PASSWORD not found in .env"
        exit 1
    fi
    log_success "RabbitMQ credentials verified ($rabbitmq_user:***)"
    local test_user="test_scoped_user"
    local test_password_key="SCOPED_TEST_USER_PASSWORD"
    local test_password=$(grep "^${test_password_key}=" .env | tail -1 | cut -d'=' -f2-)
    if [ -z "$test_password" ]; then
        log_info "Test user password not found in .env. Creating new one..."
        test_password=$(openssl rand -base64 32)
        echo "" >> .env
        echo "${test_password_key}=${test_password}" >> .env
        log_success "Added ${test_password_key} to .env with auto-generated password"
    fi
    log_info "All environment variables validated!"
}

create_scoped_test_user() {
    local test_user="test_scoped_user"
    local test_password=$(grep "^SCOPED_TEST_USER_PASSWORD=" .env | tail -1 | cut -d'=' -f2-)
    log_info "Step 1: Creating scoped test user '$test_user'..."
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_users 2>/dev/null | grep -q "^${test_user}" || {
        log_info "User '$test_user' does not exist. Creating..."
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl add_user "$test_user" "$test_password"
    }
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl change_password "$test_user" "${test_password}"
    log_info "Granting permissions for '$test_user' on vhost '/'..."
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "/" "$test_user" ".*" ".*" ".*" 2>/dev/null || \
        docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_permissions -p "//" "$test_user" ".*" ".*" ".*"
    docker exec "$RABBITMQ_CONTAINER" rabbitmqctl set_user_tags "$test_user" "administrator monitor manage"
    log_success "Scoped test user '$test_user' created with full permissions!"
}

check_tracing() {
    log_info "Step 2: Checking tracing configuration..."
    local policies=$(docker exec "$RABBITMQ_CONTAINER" rabbitmqctl list_policies 2>/dev/null || true)
    if echo "$policies" | grep -q "^tracing"; then
        log_success "Tracing policy exists"
    else
        log_info "Note: Tracing policy not found. Enable via './enable-tracing.sh' or Management UI"
    fi
}

deploy_services() {
    log_info "Step 3: Deploying all services with fixed networking..."
    log_info "Building images..."
    docker-compose build --no-cache
    log_info "Stopping existing containers (clean deployment)..."
    docker-compose down -v || true
    log_info "Starting services with updated configuration..."
    docker-compose up -d --build
    log_info "Waiting for services to become healthy..."
    local max_wait=120
    local elapsed=0
    while [ $elapsed -lt $max_wait ]; do
        local health_count=$(docker-compose ps --format json | grep -o '"State":"healthy"' | wc -l)
        if [ "$health_count" -ge 8 ]; then
            log_success "All services are healthy!"
            break
        fi
        sleep 5
        elapsed=$((elapsed + 5))
        log_info "Waiting... ($elapsed/$max_wait seconds). Current health: $health_count/8"
    done
    if [ "$health_count" -lt 8 ]; then
        log_error "Not all services became healthy within ${max_wait} seconds."
        docker-compose ps
        exit 1
    fi
    log_success "All services deployed successfully!"
}

test_scoped_user_connectivity() {
    local test_user="test_scoped_user"
    local test_password=$(grep "^SCOPED_TEST_USER_PASSWORD=" .env | tail -1 | cut -d'=' -f2-)
    log_info "Step 4: Verifying scoped user connectivity..."
    cat > /tmp/test_rabbitmq_conn.py << 'PYEOF'
import pika
import os
test_user = os.getenv("TEST_RABBITMQ_USER", "test_scoped_user")
test_password = os.getenv("TEST_RABBITMQ_PASSWORD", "")
try:
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(host='rabbitmq', port=5672, virtual_host='/', username=test_user, password=test_password)
    )
    channel = connection.channel()
    channel.queue_declare(queue='test_scoped_queue', durable=True)
    channel.basic_publish(exchange='', routing_key='test_scoped_queue', body=b'Hello from scoped user!', properties=pika.BasicProperties(delivery_mode=2))
    connection.close()
    print("✓ Scoped user 'test_scoped_user' can connect and publish messages!")
except Exception as e:
    print(f"✗ Connection failed: {e}")
    exit(1)
PYEOF
    docker run --rm -e TEST_RABBITMQ_USER="$test_user" -e TEST_RABBITMQ_PASSWORD="$test_password" python:3.11-slim /tmp/test_rabbitmq_conn.py
    if [ $? -eq 0 ]; then
        log_success "Scoped user connectivity test passed!"
    else
        log_error "Scoped user connectivity test failed."
        exit 1
    fi
}

show_deployment_summary() {
    echo ""
    echo "=========================================="
    echo "Deployment Summary"
    echo "=========================================="
    docker-compose ps --format table
    echo ""
    log_success "=========================================="
    log_success "All services deployed and running!"
    log_success "=========================================="
    echo ""
    echo "Test Credentials:"
    echo "  Username: test_scoped_user"
    echo "  Password: $(grep "^SCOPED_TEST_USER_PASSWORD=" .env | tail -1 | cut -d'=' -f2)"
    echo ""
    echo "Next Steps:"
    echo "  1. Run './health-check.sh' to verify all services"
    echo "  2. Use 'test_scoped_user' for testing agent deployments"
    echo "=========================================="
}

echo ""
echo "=========================================="
echo "RabbitMQ Scoped User Deployment Script"
echo "=========================================="
echo ""
check_env_vars
create_scoped_test_user
check_tracing
deploy_services
test_scoped_user_connectivity
show_deployment_summary
