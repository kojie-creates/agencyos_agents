# Verify Message Bus Flow - Shows the complete path
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  MESSAGE BUS FLOW VERIFICATION"
Write-Host "============================================================" -ForegroundColor Cyan

Write-Host "`n📊 Your Current Architecture:" -ForegroundColor Yellow
Write-Host ""
Write-Host "  ┌─────────────────────────────────────────────┐" -ForegroundColor Gray
Write-Host "  │ External Event                              │" -ForegroundColor Gray
Write-Host "  └─────────────────────────────────────────────┘" -ForegroundColor Gray
Write-Host "               ↓ POST /events"
Write-Host "  ┌─────────────────────────────────────────────┐" -ForegroundColor Gray
Write-Host "  │ Intake Gateway (http://localhost:8080)      │" -ForegroundColor Gray
Write-Host "  └─────────────────────────────────────────────┘" -ForegroundColor Gray
Write-Host "               ↓ Routes to dual-model service"
Write-Host "  ┌─────────────────────────────────────────────┐" -ForegroundColor Gray
Write-Host "  │ Dual-Model Orchestration Service            │" -ForegroundColor Gray
Write-Host "  │ (dual_model_orchestrator_service container)│" -ForegroundColor Gray
Write-Host "  └─────────────────────────────────────────────┘" -ForegroundColor Gray
Write-Host "               ↓ Publishes routing decision"
Write-Host "  ┌─────────────────────────────────────────────┐" -ForegroundColor Gray
Write-Host "  │ RabbitMQ: agents.dual_model_orchestrator   │" -ForegroundColor Gray
Write-Host "  └─────────────────────────────────────────────┘" -ForegroundColor Gray
Write-Host "               ↓ Delivers to consumers"
Write-Host "  ┌─────────────────────────────────────────────┐" -ForegroundColor Gray
Write-Host "  │ Your Listener Script                        │" -ForegroundColor Gray
Write-Host "  └─────────────────────────────────────────────┘" -ForegroundColor Gray

Write-Host "`n📝 Steps to Verify:" -ForegroundColor Yellow
Write-Host ""
Write-Host "  1. Send event through intake gateway (already done ✅)"
Write-Host "  2. Event routes to dual-model orchestrator service"
Write-Host "  3. Service publishes routing decision to RabbitMQ"
Write-Host "  4. Your listener receives it from RabbitMQ"
Write-Host ""

Write-Host "🔍 Check if dual-model service is running:" -ForegroundColor Yellow
$running = docker-compose ps | Select-String "dual_model_orchestrator_service.*Up"
if ($running) {
    Write-Host "  ✅ dual_model_orchestrator_service is RUNNING" -ForegroundColor Green
} else {
    Write-Host "  ❌ dual_model_orchestrator_service is NOT running" -ForegroundColor Red
    Write-Host "     Start it with: docker-compose up -d dual_model_orchestrator_service" -ForegroundColor Yellow
}

Write-Host "`n📡 Check RabbitMQ queue:" -ForegroundColor Yellow
$rabbitmq = docker exec agent_runner_rabbitmq rabbitmqctl list_queues name messages consumers 2>&1 | Select-String "agents.dual_model_orchestrator"
if ($rabbitmq) {
    Write-Host "  ✅ Queue exists: agents.dual_model_orchestrator" -ForegroundColor Green
} else {
    Write-Host "  ❌ Queue not found" -ForegroundColor Red
}

Write-Host "`n🎯 To see routing decisions in your listener:" -ForegroundColor Yellow
Write-Host ""
Write-Host "  Terminal 1 (Listener):" -ForegroundColor Cyan
Write-Host "    cd C:/Users/felix/Desktop/workspace/agencyos_agents_new" -ForegroundColor White
Write-Host "    python scripts/connect_to_dual_model.py --mode messagebus" -ForegroundColor White
Write-Host ""
Write-Host "  Terminal 2 (Sender):" -ForegroundColor Cyan
Write-Host "    # Send a test event through intake gateway:" -ForegroundColor White
Write-Host "    powershell -ExecutionPolicy Bypass -File scripts/verify_message_bus.ps1" -ForegroundColor White

Write-Host "`n============================================================" -ForegroundColor Cyan
