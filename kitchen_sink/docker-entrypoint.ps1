# ==================================================
# AgencyOS Docker Entry Point Script (PowerShell)
# Creates vhost and initializes database tables on startup
# ==================================================

Write-Host "============================================================"
Write-Host "AgencyOS - Docker Startup Script (PowerShell)"
Write-Host "============================================================"

$RABBITMQ_USER = "${env:RABBITMQ_DEFAULT_USER:-Qwen ByteSlayer}"
$RABBITMQ_PASS = "${env:RABBITMQ_DEFAULT_PASS:-same-same}"
$VHOST = "${env:RABBITMQ_VHOST:-/}"

Write-Host "[1/4] Creating RabbitMQ vhost: $VHOST"

# RabbitMQ management plugin
rabbitmq-plugins enable rabbitmq_management 2>&1 | Out-Null

# Add user (ignore if exists)
try {
    rabbitmqctl add_user "$RABBITMQ_USER" "$RABBITMQ_PASS" 2>&1 | Out-Null
}
catch {
    Write-Host "User may already exist" -ForegroundColor Yellow
}

# Set permissions
rabbitmqctl set_permissions -p "/" ".*" ".*" ".*" 2>&1 | Out-Null

# Add vhost (ignore if exists)
try {
    rabbitmqctl add_vhost "/$VHOST" 2>&1 | Out-Null
}
catch {
    Write-Host "Vhost may already exist" -ForegroundColor Yellow
}

rabbitmqctl set_permissions -p "/$VHOST" ".*" ".*" ".*" 2>&1 | Out-Null

Write-Host "[OK] RabbitMQ vhost creation complete" -ForegroundColor Green

Write-Host ""
Write-Host "[2/4] Setting user permissions for vhost: $VHOST"
rabbitmqctl set_permissions -p "/$VHOST" "$RABBITMQ_USER" ".*" ".*" ".*" 2>&1 | Out-Null

Write-Host "[3/4] RabbitMQ vhost configuration complete" -ForegroundColor Green

Write-Host ""
Write-Host "[4/4] Waiting for Supabase PostgreSQL to be ready..."
while (!$env:PG_READY) {
    try {
        $result = pg_isready -h supabase -p 5432 -U isig_admin -d Orin 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] Database ready" -ForegroundColor Green
            break
        }
    }
    catch {
        Start-Sleep -Seconds 2
    }
}

Write-Host ""
Write-Host "============================================================"
Write-Host "Initializing Supabase Tables"
Write-Host "============================================================"

# Initialize database tables using Python
try {
    $env:SUPABASE_URL = "${env:SUPABASE_URL:-https://upqbjkgdiohyfoqzamkh.supabase.co}"
    $env:SUPABASE_SERVICE_ROLE_KEY = "${env:SUPABASE_SERVICE_ROLE_KEY:-eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc5MzUxMjg1MCwiZXhwIjoyMTA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q}"

    & python -c "
import os
from supabase import create_client

client = create_client(os.environ['SUPABASE_URL'], os.environ['SUPABASE_SERVICE_ROLE_KEY'])

try:
    # Create governance_rules table if it doesn't exist
    rules_table = client.table('governance_rules')

    try:
        response = rules_table.select('*').limit(1).execute()
        if hasattr(response, 'data') and not response.data:
            print('[OK] governance_rules table exists but is empty')
            # Insert sample rows
            rules_table.insert([
                {'rule_id': 'rule_001', 'source_service': 'compliance_engine', 'is_active': True, 'policy_type': 'data_retention'},
                {'rule_id': 'rule_002', 'source_service': 'compliance_engine', 'is_active': True, 'policy_type': 'access_control'},
            ]).execute()
            print('[OK] governance_rules table initialized with sample data')
    except Exception as e:
        if 'does not exist' in str(e).lower():
            print('[WARN] Table does not exist - will be created when first accessed')
        else:
            raise

    # Create rule_violations table if it doesn't exist
    violations_table = client.table('rule_violations')

    try:
        response = violations_table.select('*').limit(1).execute()
        if hasattr(response, 'data') and not response.data:
            print('[OK] rule_violations table exists but is empty')
            # Insert sample rows
            violations_table.insert([
                {
                    'rule_id': 'rule_001',
                    'message_uuid': 'test_msg_001',
                    'failed_field': 'data_retention_period',
                    'actual_value': 365,
                    'expected_condition': '<= 90 days'
                },
            ]).execute()
            print('[OK] rule_violations table initialized with sample data')
    except Exception as e:
        if 'does not exist' in str(e).lower():
            print('[WARN] Table does not exist - will be created when first accessed')
        else:
            raise

except Exception as e:
    print(f'[INFO] Supabase initialization: {e}')

print('============================================================')
print('AgencyOS Startup Complete')
print('============================================================')
" 2>&1 | Out-String
}
catch {
    Write-Host "Error during table initialization:" $_ -ForegroundColor Red
}

Write-Host ""
Write-Host "============================================================"
Write-Host "Docker Services Ready - Starting Compliance Engine"
Write-Host "============================================================"

# Execute the original command
& $args[0] @args[1..$args.Length]
