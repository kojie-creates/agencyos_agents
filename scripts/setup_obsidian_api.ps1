# Obsidian API Server Setup Script
# This script helps set up the REST API for Obsidian

param(
    $ObsidianInstallDir = "C:\Program Files\Obsidian",
    $ApiPort = 3000,
    $VaultPath = (Get-Location).Path
)

Write-Host "=== Obsidian API Server Setup ===`n"

# Check if Obsidian is installed
$obsidianExe = Join-Path $ObsidianInstallDir "Obsidian.exe"
if (-not (Test-Path $obsidianExe)) {
    Write-Host "Warning: Obsidian not found at: $obsidianExe`n"
    Write-Host "You need to install Obsidian first from https://obsidian.md/" -ForegroundColor Yellow
}

# Method 1: Using Community Plugins (Recommended)
Write-Host "`n--- Method 1: REST API Plugin (Community Plugin) ---`n"
Write-Host "1. Open Obsidian"
Write-Host "2. Go to Settings > Community Plugins"
Write-Host "3. Enable 'Developer Mode'"
Write-Host "4. Click 'Browse' and search for 'REST API'"
Write-Host "5. Install the 'Obsidian REST API' plugin by davidthebuilder"
Write-Host "6. Configure the plugin:"
Write-Host "   - Set a password (optional but recommended)"
Write-Host "   - Choose which vaults to expose"
Write-Host "7. Start Obsidian - it will listen on port 3000 by default"
Write-Host "`nAPI URL: http://localhost:3000/"

# Method 2: Using Official API (Requires Obsidian build with API)
Write-Host "`n--- Method 2: Headless Mode with API ---`n"
Write-Host "This requires building Obsidian with API support or using a pre-built version."
Write-Host "The official community plugins provide the easiest setup.`n"

# Create configuration file for your client
$envFile = Join-Path $PSScriptRoot ".env"
if (-not (Test-Path $envFile)) {
    Write-Host "`n--- Updating .env with Obsidian API config ---`n"
    
    # Read existing env file and add/update Obsidian settings
    $content = Get-Content $envFile -Raw -ErrorAction SilentlyContinue
    
    # Add or update OBSIDIAN configuration
    if ($content -notmatch "OBSIDIAN_API_URL") {
        $newLine = "`n# ============================================================================`n" +
                    "# OBSIDIAN API CONFIGURATION`n" +
                    "# ============================================================================`n" +
                    "OBSIDIAN_API_URL=http://127.0.0.1:3000/`n" +
                    "OBSIDIAN_PORT=3000`n"
        $content = $content -replace "`nEOF$?", ""  # Remove EOF if present
        $content += $newLine
    }
    
    Set-Content -Path $envFile -Value $content -NoNewline
    Write-Host "Updated .env with Obsidian API configuration`n"
}

# Create a startup script for when Obsidian is running
$startupScript = @'
# Start Obsidian API Client
param($vaultName)

$envFile = Join-Path "$PSScriptRoot..\agencyos_agents\.env"
$client = "src\obsidian_service.py"

# Run the client with vault name if provided
if ($vaultName) {
    python $client --vault $vaultName
} else {
    python $client
}
'@

Set-Content -Path (Join-Path $PSScriptRoot "start_obsidian_client.ps1") -Value $startupScript
Write-Host "Created start_obsidian_client.ps1`n"

Write-Host "=== Next Steps ===`n"
Write-Host "1. Install and configure the REST API community plugin in Obsidian`n"
Write-Host "2. Start Obsidian (it will run on port 3000)`n"
Write-Host "3. Run your client:"
Write-Host "   python src\obsidian_service.py`n"
Write-Host "4. Or use the Python API directly in your code`n"

Write-Host "`n=== Quick Test ===`n"
Write-Host "Once Obsidian is running, you can test with:"
Write-Host "curl http://localhost:3000/api/v1/vaults`n"
