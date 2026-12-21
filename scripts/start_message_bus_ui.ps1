# Start Message Bus UI Service
# Opens a browser-based interface for testing agent-to-agent communication through RabbitMQ

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  START MESSAGE BUS UI SERVICE" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

$uiPort = 5000
$uiUrl = "http://localhost:$uiPort"

Write-Host "`n🚀 Starting Message Bus UI Server..." -ForegroundColor Yellow
Write-Host "   This will serve the web UI at: $uiUrl" -ForegroundColor Gray

# Check if pika is installed
try {
    import-module pika
    Write-Host "   ✅ pika is installed" -ForegroundColor Green
} catch {
    Write-Host "   ⚠️  pika not found, but UI can still run in browser mode" -ForegroundColor Yellow
}

Write-Host "`n📋 Starting HTTP server on port $uiPort..." -ForegroundColor Cyan

# Start the Python server in background
Start-Process python -ArgumentList "examples/run_ui.py"

# Wait for server to start
Write-Host "   Waiting for server to be ready..." -ForegroundColor Gray
Start-Sleep -Seconds 3

# Open browser
$browser = Get-ChildItem WinPath*.exe | Where-Object { $_.Name -like '*edge*' -or $_.Name -like '*chrome*' -or $_.Name -like '*firefox*' } | Select-Object -First 1

if ($browser) {
    Write-Host "   Opening browser..." -ForegroundColor Gray
    Start-Process $browser.FullName -ArgumentList "$uiUrl"
} else {
    Write-Host "   Opening default browser..." -ForegroundColor Gray
    Start-Process "iexplore.exe" -ArgumentList "$uiUrl"
}

Write-Host "`n✅ Server started successfully!" -ForegroundColor Green
Write-Host "   URL: $uiUrl" -ForegroundColor White
Write-Host "`n🎯 Try this workflow:" -ForegroundColor Cyan
Write-Host "  1. Open TWO browser windows" -ForegroundColor White
Write-Host "  2. Log in as different scoped users (e.g., agent_alpha, agent_beta)" -ForegroundColor White
Write-Host "  3. Send messages between them!" -ForegroundColor White
Write-Host "`n📚 Documentation: docs/reports/MESSAGE_BUS_UI_INTEGRATION.md" -ForegroundColor Yellow
Write-Host "`nPress Ctrl+C in a new terminal to stop the server." -ForegroundColor Yellow