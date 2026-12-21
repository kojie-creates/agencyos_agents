# Test Intake Gateway Events Endpoint
Write-Host "============================================================"
Write-Host "  TESTING INTAKE GATEWAY EVENTS ENDPOINT"
Write-Host "============================================================" -ForegroundColor Cyan

$testCases = @(
    @{
        Name = "Simple Query (Worker Model)"
        Event = "query-classification-test-simple"
        Payload = @{
            query = "What is the capital of France?"
            complexity_hint = "simple"
            metadata = @{
                test_id = "test-001"
                source = "ps-script-test"
            }
        }
        CorrelationId = "corr-simple-001"
    },
    @{
        Name = "Complex Query (Orchestrator Model)"
        Event = "query-classification-test-complex"
        Payload = @{
            query = "Analyze the impact of climate change on global ocean ecosystems and their carbon sequestration capabilities"
            complexity_hint = "complex"
            metadata = @{
                test_id = "test-002"
                source = "ps-script-test"
            }
        }
        CorrelationId = "corr-complex-001"
    },
    @{
        Name = "Agent Login Test"
        Event = "agent-login"
        Payload = @{
            agent_id = "bio.qwen-byte"
            username = "Qwen ByteSlayer"
            password = "same-same"
            model_version = "Qwen-3.5-9b"
            harness = "bio.harness"
            capabilities = @("code_analysis", "state_transitions")
        }
        CorrelationId = "corr-agent-login-001"
    }
)

foreach ($test in $testCases) {
    Write-Host "`n--- Testing: $($test.Name) ---" -ForegroundColor Yellow
    
    try {
        $jsonData = @{
            event_type = $test.Event
            payload = $test.Payload
            correlation_id = $test.CorrelationId
        } | ConvertTo-Json -Compress
        
        $response = Invoke-RestMethod -Uri "http://localhost:8080/events" `
                                      -Method Post `
                                      -ContentType "application/json" `
                                      -Body $jsonData
        
        Write-Host "✅ SUCCESS: $($test.Name)" -ForegroundColor Green
        Write-Host "   Response: $($response.message)"
    } catch {
        Write-Host "❌ FAILED: $($test.Name)" -ForegroundColor Red
        Write-Host "   Error: $($_.Exception.Message)"
    }
}

Write-Host "`n============================================================" -ForegroundColor Cyan
Write-Host "  ALL TESTS COMPLETE!" -ForegroundColor Cyan
Write-Host "============================================================"
