#!/bin/bash
# ============================================================================
# AGENCYOS SYSTEM DEPLOYMENT SCRIPT
# ============================================================================
# This script deploys all AgencyOS services with proper environment configuration.
# Includes RabbitMQ topology setup, compliance engine connection, and health checks.
# ============================================================================

set -e  # Exit on error

echo "=========================================="
echo "  AGENCYOS SYSTEM DEPLOYMENT"
echo "=========================================="

cd "$(dirname "$0")/.."

# Load environment variables from .env file
if [ -f .env ]; then
    export $(cat .env | grep -v '^#' | xargs)
fi

echo ""
echo "[1/6] Starting RabbitMQ broker..."
docker-compose up -d agent_runner_rabbitmq
echo "      Waiting for RabbitMQ to initialize..."
sleep 15

echo ""
echo "[2/6] Creating RabbitMQ vhost 'agencyos' and configuring user..."
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost agencyos 2>/dev/null || true
docker exec agent_runner_rabbitmq rabbitmqctl set_user_tags admin_1796787645 administrator 2>/dev/null || true
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p agencyos admin_1796787645 ".*" ".*" ".*"
echo "      RabbitMQ vhost configured successfully."

echo ""
echo "[3/6] Applying ADR-016 compliant topology setup..."
docker-compose up -d rabbitmq-topology-setup
sleep 10

echo ""
echo "[4/6] Building and starting application services..."
docker-compose build --no-cache runner_service intake_gateway trace_consumer message_bus_client knowledge_linker
echo "      All images built."

echo ""
echo "[5/6] Starting all application containers..."
docker-compose up -d runner_service intake_gateway trace_consumer message_bus_client knowledge_linker agent_intake_gateway
sleep 10

echo ""
echo "[6/6] Verifying service health..."
echo "      ================================================="
docker-compose ps --all | grep -E "healthy|Starting|Started" || true
echo "      ================================================="

echo ""
echo "=========================================="
echo "  DEPLOYMENT COMPLETE!"
echo "=========================================="
echo ""
echo "Running Services:"
docker-compose ps | grep -B1 "healthy" | grep -v "^--$" | head -20 || true
echo ""
echo "To monitor logs:"
echo "  docker-compose logs -f runner_service"
echo "  docker-compose logs -f intake_gateway"
echo ""
echo "=========================================="
