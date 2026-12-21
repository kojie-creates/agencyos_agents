# Verify Message Bus Integration
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  MESSAGE BUS INTEGRATION VERIFICATION"
Write-Host "============================================================" -ForegroundColor Cyan

$testCases = @(
    @{
        Name = "Simple Query (Worker Model)"
        Event = "query-classification-test-simple"
        PayloadQuery = "What is the capital of France?"
        ComplexityHint = "simple"
        CorrelationId = "corr-verify-msgbus-001"
    },
    @{
        Name = "Complex Query (Orchestrator Model)"
        Event = "query-classification-test-complex"
        PayloadQuery = "Analyze the impact of climate change on global ocean ecosystems and their carbon sequestration capabilities"
        ComplexityHint = "complex"
        CorrelationId = "corr-verify-msgbus-002"
    }
)

foreach ($test in $testCases) {
    Write-Host "`n--- Sending: $($test.Name) ---" -ForegroundColor Yellow
    
    try {
        $body = @{
            event_type = $test.Event
            payload = @{
                query = $test.PayloadQuery
                complexity_hint = $test.ComplexityHint
            }
            correlation_id = $test.CorrelationId
        } | ConvertTo-Json -Compress
        
        $response = Invoke-RestMethod -Uri "http://localhost:8080/events" `
                                      -Method Post `
                                      -ContentType "application/json" `
                                      -Body $body
        
        Write-Host "✅ Event sent successfully!" -ForegroundColor Green
        Write-Host "   Response: $($response.message)" -ForegroundColor Gray
        Write-Host "   This event should be received by your message bus listener" -ForegroundColor Gray
    } catch {
        Write-Host "❌ FAILED to send event:" -ForegroundColor Red
        Write-Host "   Error: $($_.Exception.Message)" -ForegroundColor Gray
    }
}

Write-Host "`n============================================================" -ForegroundColor Cyan
Write-Host "  VERIFICATION COMPLETE!" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "`nTo verify message bus is listening, run in a NEW terminal:" -ForegroundColor Yellow
Write-Host "  cd C:/Users/felix/Desktop/workspace/agencyos_agents_new" -ForegroundColor White
Write-Host "  python scripts/connect_to_dual_model.py --mode messagebus" -ForegroundColor White
Write-Host "`nYou should see routing decisions appear in that terminal." -ForegroundColor Cyan
