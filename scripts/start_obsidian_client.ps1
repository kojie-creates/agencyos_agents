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
