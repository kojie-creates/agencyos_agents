#!/bin/bash
# ============================================================================
# Run all SQL migrations in order against agencyos_auth database
# ============================================================================

cd "$(dirname "$0")"
ENV_FILE="${1:-./.env}"

source "$ENV_FILE"

# Load DB credentials from docker-compose.yml
DB_HOST=$(grep -E "^\s*DB_HOST=" docker-compose.yml | head -1 | cut -d'=' -f2 | tr -d '"')
DB_PORT=$(grep -E "^\s*DB_PORT=" docker-compose.yml | head -1 | cut -d'=' -f2 | tr -d ':"|'" )
DB_NAME=$(grep -E "^\s*DB_NAME=" docker-compose.yml | head -1 | cut -d'=' -f2 | tr -d '"')
DB_USER=$(grep -E "^\s*DB_USER=" docker-compose.yml | head -1 | cut -d'=' -f2 | tr -d '"')
DB_PASSWORD=$(grep -E "^\s*DB_PASSWORD=" docker-compose.yml | head -1 | cut -d'=' -f2 | tr -d '"' )

# Connect to supabase_v2 container and run migrations in order (000, 010, 10, 20, ...)
echo "=== Running SQL Migrations ==="
echo "Target: $DB_NAME database"
echo ""

# Create a temporary directory for migration state
mkdir -p /tmp/migrations
cd /tmp/migrations

# Process each migration file in order
for sql_file in ./sql/scripts/0*.sql ./sql/scripts/1*.sql ./sql/scripts/2*.sql; do
    if [ ! -f "$sql_file" ]; then
        continue
    fi
    
    echo "Running: $(basename $sql_file)"
    
    # Extract the migration number from filename
    num=$(echo "$sql_file" | grep -oE '^[0-9]+' || echo "99")
    
    docker exec --env-file="$ENV_FILE" supabase_v2 psql \
        -h "$DB_HOST" \
        -p "$DB_PORT" \
        -U "$DB_USER" \
        -d "$DB_NAME" \
        -f "$sql_file" 2>&1 | tee "/tmp/migrations/$num-$(basename $sql_file).log"
    
    echo ""
done

echo "=== Migration Complete ==="
