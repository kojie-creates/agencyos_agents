# Quick Intake Gateway Test - PowerShell Native
Write-Host "============================================================"
Write-Host "  TESTING INTAKE GATEWAY - POWERSHELL NATIVE"
Write-Host "============================================================" -ForegroundColor Cyan

$testCases = @(
    @{
        Name = "Simple Query (Worker Model)"
        Event = "query-classification-test-simple"
        PayloadQuery = "What is the capital of France?"
        ComplexityHint = "simple"
        CorrelationId = "corr-simple-001"
    },
    @{
        Name = "Complex Query (Orchestrator Model)"
        Event = "query-classification-test-complex"
        PayloadQuery = "Analyze the impact of climate change on global ocean ecosystems and their carbon sequestration capabilities"
        ComplexityHint = "complex"
        CorrelationId = "corr-complex-001"
    },
    @{
        Name = "Agent Login Test"
        Event = "agent-login"
        PayloadQuery = ""
        ComplexityHint = ""
        CorrelationId = "corr-agent-login-001"
    }
)

foreach ($test in $testCases) {
    Write-Host "`n--- Testing: $($test.Name) ---" -ForegroundColor Yellow
    
    try {
        $body = @{
            event_type = $test.Event
            payload = @{
                query = if ($test.PayloadQuery) { $test.PayloadQuery } else { "Agent login test" }
                complexity_hint = if ($test.ComplexityHint) { $test.ComplexityHint } else { "" }
            }
            correlation_id = $test.CorrelationId
        } | ConvertTo-Json -Compress
        
        $response = Invoke-RestMethod -Uri "http://localhost:8080/events" `
                                      -Method Post `
                                      -ContentType "application/json" `
                                      -Body $body
        
        Write-Host "✅ SUCCESS: $($test.Name)" -ForegroundColor Green
        Write-Host "   Response: $($response.message)" -ForegroundColor Gray
    } catch {
        Write-Host "❌ FAILED: $($test.Name)" -ForegroundColor Red
        Write-Host "   Error: $($_.Exception.Message)" -ForegroundColor Gray
    }
}

Write-Host "`n============================================================" -ForegroundColor Cyan
Write-Host "  ALL TESTS COMPLETE!" -ForegroundColor Cyan
Write-Host "============================================================"
