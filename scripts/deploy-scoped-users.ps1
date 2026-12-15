# ============================================================================
# Deploy Scoped Users - Simple PowerShell Version
# ============================================================================

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RABBITMQ_CONTAINER = "agent_runner_rabbitmq"
$userList = @("pi.gemma", "hobo.omni", "bio.qwen-bit", "bio.qwen-byte")

Write-Host "Deploying Scoped Users to RabbitMQ..." -ForegroundColor Cyan

foreach ($username in $userList) {
    # Read password from .env
    $passwordLine = Get-Content ".env" | Where-Object { $_ -match "^AGENT_${username}_PASSWORD=" }

    if (-not $passwordLine) {
        Write-Error "Password not found for user: $username"
        exit 1
    }

    # Extract password value
    $password = ($passwordLine -replace '^.+=', '').Trim()

    try {
        # Use docker exec directly
        $bashCommand = "rabbitmqctl change_password '$($username)' ''`"$password`'' -f"
        Write-Host "[CMD] docker exec $RABBITMQ_CONTAINER bash -c \"$bashCommand\"" -ForegroundColor Gray

        & docker exec --user=root $RABBITMQ_CONTAINER bash -c "$bashCommand"

        Write-Host ""
        Write-Host "[SUCCESS] Password set for: $username" -ForegroundColor Green

    }
    catch {
        Write-Error "Failed to set password for $username : $_"
        exit 1
    }
}

Write-Host ""
Write-Host "Verifying deployment..." -ForegroundColor Cyan

$dockerList = & docker exec $RABBITMQ_CONTAINER rabbitmqctl list_users 2>&1
foreach ($line in $dockerList -split "`n") {
    if ($line -match '^user\s+') {
        Write-Host "  $line" -ForegroundColor DarkGray
    }
}

Write-Host ""
Write-Host "[SUCCESS] All scoped users deployed successfully!" -ForegroundColor Green
