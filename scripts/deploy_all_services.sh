#!/bin/bash
# ============================================================================
# AUTONOMOUS DEPLOYMENT SCRIPT
# Starts ALL AgencyOS services including the Message Bus UI Service
# ============================================================================

set -e  # Exit on error

echo "============================================================"
echo "  AGENCYOS AUTONOMOUS DEPLOYMENT"
echo "============================================================"
echo ""

# Step 1: Build all images
echo "📦 STEP 1: Building Docker images..."
echo "   This may take a few minutes for the first build."
echo ""
docker-compose build --no-cache rabbitmq supabase message_bus_client runner_service trace_consumer knowledge_linker intake_gateway state_service_rpc authorization_engine prometheus grafana message_bus_ui_service dual_model_orchestrator_service dual_model_orchestrator_consumer
echo ""

# Step 2: Stop and remove existing containers (clean slate)
echo "🧹 STEP 2: Cleaning up existing containers..."
echo "   This ensures a fresh start with all new images."
echo ""
docker-compose down -v --remove-orphans
echo ""

# Step 3: Start all services including Message Bus UI
echo "🚀 STEP 3: Starting ALL services (including Message Bus UI)..."
echo ""
echo "   Services to be started:"
echo "     • rabbitmq               - Message broker"
echo "     • supabase               - PostgreSQL database"
echo "     • message_bus_client     - Client service"
echo "     • runner_service         - Main agent runner"
echo "     • trace_consumer         - Audit trail consumer"
echo "     • knowledge_linker       - Knowledge base linking"
echo "     • intake_gateway         - Intake gateway"
echo "     • state_service_rpc      - State service RPC"
echo "     • authorization_engine   - Auth/governance stack"
echo "     • prometheus             - Metrics collection"
echo "     • grafana                - Monitoring UI"
echo "     • message_bus_ui_service - Message Bus Testing Interface (NEW!)"
echo "     • dual_model_orchestrator_* - Dual model routing"
echo ""

docker-compose -f docker-compose.yml up -d rabbitmq supabase message_bus_client runner_service trace_consumer knowledge_linker intake_gateway state_service_rpc authorization_engine prometheus grafana message_bus_ui_service dual_model_orchestrator_service dual_model_orchestrator_consumer
echo ""

# Step 4: Wait for services to be healthy
echo "⏳ STEP 4: Waiting for services to become healthy..."
echo ""
sleep 10

# Check health status
echo "📊 STEP 5: Checking service health..."
echo ""
docker-compose ps
echo ""

# Step 5: Show logs (last 20 lines for each service)
echo "📋 STEP 6: Recent logs from each service:"
echo ""
for service in rabbitmq supabase agent_runner_service message_bus_ui_service; do
    echo "--- $service ---"
    docker-compose logs --tail=10 "$service" 2>/dev/null || echo "   No logs yet (service just started)"
    echo ""
done

echo "============================================================"
echo "✅ DEPLOYMENT COMPLETE!"
echo "============================================================"
echo ""
echo "🎯 Services Running:"
docker-compose ps
echo ""
echo "🌐 Access Points:"
echo "   • AgencyOS UI:     http://localhost:8090"
echo "   • Message Bus UI:  http://localhost:5000"
echo "   • RabbitMQ Mgmt:   http://localhost:15672"
echo ""
echo "📚 Documentation:"
echo "   • Message Bus UI Guide: docs/reports/MESSAGE_BUS_UI_GUIDE.md"
echo "   • Docker Deployment:    docs/reports/MESSAGE_BUS_UI_DOCKER_DEPLOYMENT.md"
echo ""
echo "🎉 You can now test agent-to-agent communication!"
echo "============================================================"
