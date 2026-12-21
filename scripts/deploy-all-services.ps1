# ============================================================================
# AUTONOMOUS DEPLOYMENT SCRIPT (PowerShell)
# Starts ALL AgencyOS services including the Message Bus UI Service
# ============================================================================

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  AGENCYOS AUTONOMOUS DEPLOYMENT" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Build all images
Write-Host "📦 STEP 1: Building Docker images..." -ForegroundColor Yellow
Write-Host "   This may take a few minutes for the first build." -ForegroundColor Gray
Write-Host ""

docker-compose build --no-cache rabbitmq supabase agent_runner_service message_bus_ui_service
Write-Host ""

# Step 2: Stop and remove existing containers (clean slate)
Write-Host "🧹 STEP 2: Cleaning up existing containers..." -ForegroundColor Yellow
Write-Host "   This ensures a fresh start with all new images." -ForegroundColor Gray
Write-Host ""

docker-compose down -v --remove-orphans
Write-Host ""

# Step 3: Start ALL services including Message Bus UI
Write-Host "🚀 STEP 3: Starting ALL services (including Message Bus UI)..." -ForegroundColor Yellow
Write-Host ""
Write-Host "   Services to be started:" -ForegroundColor White
Write-Host "     • rabbitmq               - Message broker" -ForegroundColor Cyan
Write-Host "     • supabase               - PostgreSQL database" -ForegroundColor Cyan
Write-Host "     • message_bus_client     - Client service" -ForegroundColor Cyan
Write-Host "     • runner_service         - Main agent runner" -ForegroundColor Cyan
Write-Host "     • trace_consumer         - Audit trail consumer" -ForegroundColor Cyan
Write-Host "     • knowledge_linker       - Knowledge base linking" -ForegroundColor Cyan
Write-Host "     • intake_gateway         - Intake gateway" -ForegroundColor Cyan
Write-Host "     • state_service_rpc      - State service RPC" -ForegroundColor Cyan
Write-Host "     • authorization_engine   - Auth/governance stack" -ForegroundColor Cyan
Write-Host "     • prometheus             - Metrics collection" -ForegroundColor Cyan
Write-Host "     • grafana                - Monitoring UI" -ForegroundColor Cyan
Write-Host "     • message_bus_ui_service - Message Bus Testing Interface (NEW!)" -ForegroundColor Green
Write-Host "     • dual_model_orchestrator_* - Dual model routing" -ForegroundColor Cyan
Write-Host ""

docker-compose -f docker-compose.yml up -d rabbitmq supabase message_bus_client runner_service trace_consumer knowledge_linker intake_gateway state_service_rpc authorization_engine prometheus grafana message_bus_ui_service dual_model_orchestrator_service dual_model_orchestrator_consumer
Write-Host ""

# Step 4: Wait for services to be healthy
Write-Host "⏳ STEP 4: Waiting for services to become healthy..." -ForegroundColor Yellow
Write-Host ""
Start-Sleep -Seconds 10

# Check health status
Write-Host "📊 STEP 5: Checking service health..." -ForegroundColor Yellow
Write-Host ""
docker-compose ps
Write-Host ""

# Step 5: Show logs (last 20 lines for each service)
Write-Host "📋 STEP 6: Recent logs from each service:" -ForegroundColor Yellow
Write-Host ""

$services = @('rabbitmq', 'supabase', 'agent_runner_service', 'message_bus_ui_service')
foreach ($service in $services) {
    Write-Host "--- $service ---" -ForegroundColor Cyan
    $logs = docker-compose logs --tail=10 "$service" 2>&1
    if ($?) {
        Write-Host $logs
    } else {
        Write-Host "   No logs yet (service just started)" -ForegroundColor Gray
    }
    Write-Host ""
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "✅ DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "🎯 Services Running:" -ForegroundColor Yellow
docker-compose ps
Write-Host ""
Write-Host "🌐 Access Points:" -ForegroundColor Yellow
Write-Host "   • AgencyOS UI:     http://localhost:8090" -ForegroundColor White
Write-Host "   • Message Bus UI:  http://localhost:5000" -ForegroundColor Green
Write-Host "   • RabbitMQ Mgmt:   http://localhost:15672" -ForegroundColor Cyan
Write-Host ""
Write-Host "📚 Documentation:" -ForegroundColor Yellow
Write-Host "   • Message Bus UI Guide: docs/reports/MESSAGE_BUS_UI_GUIDE.md" -ForegroundColor White
Write-Host "   • Docker Deployment:    docs/reports/MESSAGE_BUS_UI_DOCKER_DEPLOYMENT.md" -ForegroundColor White
Write-Host ""
Write-Host "🎉 You can now test agent-to-agent communication!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan