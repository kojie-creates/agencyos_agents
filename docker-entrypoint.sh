#!/bin/bash
# ==================================================
# AgencyOS Docker Entry Point Script
# Creates vhost and initializes database tables on startup
# Cross-platform compatible (bash for Linux/macOS)
# ==================================================

set -e  # Exit on error

echo "============================================================"
echo "AgencyOS - Docker Startup Script"
echo "============================================================"

# Load environment variables from .env file if present
if [ -f ".env" ]; then
    export $(grep -v '^#' .env | xargs -r)
fi

# Get environment variables with sensible defaults
RABBITMQ_USER="${RABBITMQ_DEFAULT_USER}"
RABBITMQ_PASS="${RABBITMQ_DEFAULT_PASS}"
VHOST="${RABBITMQ_VHOST}"

echo "[1/4] Creating RabbitMQ vhost: $VHOST"

# Enable management plugin (optional, only if needed)
rabbitmq-plugins enable rabbitmq_management 2>/dev/null || echo "Management plugin already enabled or not required"

# Add user and set permissions on root vhost
rabbitmqctl add_user "$RABBITMQ_USER" "$RABBITMQ_PASS" 2>&1 && echo "User created" || echo "User $RABBITMQ_USER may already exist"
rabbitmqctl set_permissions -p "/" ".*" ".*" ".*" 2>&1 || true

# Create vhost if it doesn't exist
VHOST_EXISTS=$(rabbitmqctl list_vhosts | grep -c "/$VHOST" 2>/dev/null || echo "0")
if [ "$VHOST_EXISTS" -eq "0" ]; then
    rabbitmqctl add_vhost "/$VHOST" && echo "Created vhost: $VHOST"
else
    echo "Vhost $VHOST already exists"
fi

# Set permissions for the vhost
rabbitmqctl set_permissions -p "/$VHOST" ".*" ".*" ".*" 2>&1 || true

echo "[2/4] RabbitMQ vhost creation complete"

echo "[3/4] Waiting for Supabase PostgreSQL to be ready..."

# Wait for PostgreSQL to be ready (use service name or hostname from env)
DB_HOST="${POSTGRES_HOST}"
DB_PORT="${POSTGRES_PORT}"
DB_USER="${POSTGRES_USER}"
DB_NAME="${POSTGRES_DB}"

pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" 2>/dev/null || \
until pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME"; do
  echo "    Waiting for database to be ready..."
  sleep 2
done && echo "[OK] Database ready at $DB_HOST:$DB_PORT/$DB_NAME"

# Initialize Supabase tables (one-time setup on first run)
echo ""
echo "============================================================"
echo "Initializing Supabase Tables"
echo "============================================================"

# Initialize database schema and sample data if needed
python << 'PYSCRIPT'
import os
import sys
from dotenv import load_dotenv
from supabase import create_client, Client

print("[INFO] Loading environment variables...")
load_dotenv()

SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_ROLE_KEY')
COMPLIANCE_ENGINE_MODE = os.getenv('COMPLIANCE_ENGINE_MODE', 'orchestrator')

print(f"[INFO] Compliance Engine Mode: {COMPLIANCE_ENGINE_MODE}")
print(f"[INFO] Supabase URL: {SUPABASE_URL}")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("[WARN] Supabase credentials not configured - skipping table initialization")
    sys.exit(0)

try:
    client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

    # Initialize governance_rules table
    print("[INFO] Checking governance_rules table...")
    rules_table = client.table('governance_rules')
    response = rules_table.select('*').limit(1).execute()

    if not hasattr(response, 'data') or len(response.get('data', [])) == 0:
        print("[OK] Initializing governance_rules table with sample data...")
        sample_rules = [
            {'rule_id': 'rule_001', 'source_service': 'compliance_engine', 'is_active': True, 'policy_type': 'data_retention'},
            {'rule_id': 'rule_002', 'source_service': 'compliance_engine', 'is_active': True, 'policy_type': 'access_control'},
        ]
        rules_table.insert(sample_rules).execute()
        print("[OK] governance_rules table initialized")
    else:
        print("[OK] governance_rules table already exists")

    # Initialize rule_violations table
    print("[INFO] Checking rule_violations table...")
    violations_table = client.table('rule_violations')
    response = violations_table.select('*').limit(1).execute()

    if not hasattr(response, 'data') or len(response.get('data', [])) == 0:
        print("[OK] Initializing rule_violations table with sample data...")
        sample_violation = {
            'rule_id': 'rule_001',
            'message_uuid': 'test_msg_001',
            'failed_field': 'data_retention_period',
            'actual_value': 365,
            'expected_condition': '<= 90 days'
        }
        violations_table.insert([sample_violation]).execute()
        print("[OK] rule_violations table initialized")
    else:
        print("[OK] rule_violations table already exists")

    print("[OK] Supabase tables initialized successfully")

except Exception as e:
    print(f"[WARN] Supabase initialization skipped: {e}")
    print("[INFO] Tables will be created when first accessed by application")
PYSCRIPT

echo ""
echo "============================================================"
echo "AgencyOS Docker Startup Complete"
echo "============================================================"

# Execute the main application entry point
if [ -f "main.py" ]; then
    echo "[INFO] Starting main.py..."
    exec python main.py
else
    echo "[WARN] main.py not found - container will exit"
fi
