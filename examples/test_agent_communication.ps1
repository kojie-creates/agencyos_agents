# Test Agent Communication through RabbitMQ
# Opens a browser-based UI for testing agent-to-agent communication

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  AGENT COMMUNICATION TESTER" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

$uiPort = 5000
$uiUrl = "http://localhost:$uiPort"

Write-Host "`n🚀 Starting Message Bus UI Server..." -ForegroundColor Yellow
Write-Host "   Opening browser automatically..." -ForegroundColor Gray

# Start the Python server in background
Start-Process python -ArgumentList "-m", "http.server", "$uiPort"

# Wait for server to start
Write-Host "   Waiting for server to be ready..." -ForegroundColor Gray
Start-Sleep -Seconds 3

# Open browser
$browser = Get-ChildItem WinPath*.exe | Where-Object { $_.Name -like '*edge*' -or $_.Name -like '*chrome*' -or $_.Name -like '*firefox*' } | Select-Object -First 1

if ($browser) {
    Start-Process $browser.FullName -ArgumentList "$uiUrl"
} else {
    Start-Process "explorer.exe" -ArgumentList "iexplore.exe", "$uiUrl"
}

Write-Host "`n✅ Server started at: $uiUrl" -ForegroundColor Green
Write-Host "   Browser should have opened automatically." -ForegroundColor Gray
Write-Host "`nTry this workflow:" -ForegroundColor Cyan
Write-Host "  1. Open TWO browser windows" -ForegroundColor White
Write-Host "  2. Log in as different scoped users (e.g., agent_alpha, agent_beta)" -ForegroundColor White
Write-Host "  3. Send messages between them!" -ForegroundColor White
Write-Host "`nPress Ctrl+C in this terminal to stop the server." -ForegroundColor Yellow