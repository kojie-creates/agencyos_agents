#!/bin/bash
# ============================================================================
# Merge Authorization Engine Configuration into Main .env File
# ============================================================================
# This script merges settings from .env.authorization_engine (human-involvement
# boundary configurations) into the main .env file, following ADR-020 guidance.
# 
# Usage: ./scripts/merge-authorization-config.sh
# ============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"
AUTH_ENV_FILE="$PROJECT_ROOT/.env.authorization_engine"

echo "=========================================="
echo "Authorization Engine Configuration Merge"
echo "=========================================="
echo ""

# Check if .env.authorization_engine exists
if [ ! -f "$AUTH_ENV_FILE" ]; then
    echo "[ERROR] Authorization configuration file not found: $AUTH_ENV_FILE"
    exit 1
fi

echo "[INFO] Reading authorization engine configuration from: $AUTH_ENV_FILE"
echo ""

# Create backup of current .env
BACKUP_FILE="$PROJECT_ROOT/.env.backup.$(date +%Y%m%d-%H%M%S)"
if [ -f "$ENV_FILE" ]; then
    echo "[INFO] Creating backup: $BACKUP_FILE"
    cp "$ENV_FILE" "$BACKUP_FILE"
fi

# Extract only key=value lines (skip comments, blank lines, and section markers)
echo "Extracting authorization configuration variables..."
grep -E "^[A-Z_]+=" "$AUTH_ENV_FILE" | while IFS='=' read -r key value; do
    # Skip lines with trailing comments (strip the comment part)
    clean_value=$(echo "$value" | sed 's/#.*//')
    
    # Check if this key already exists in .env
    if grep -q "^${key}=" "$ENV_FILE"; then
        echo "  [UPDATE] $key=$clean_value (overwriting existing value)"
        # Overwrite in-place using '|' delimiter (safe for values containing '/')
        sed -i "s|^${key}=.*|${key}=${clean_value}|" "$ENV_FILE"
    else
        echo "  [ADD] $key=$clean_value"
        echo "${key}=${clean_value}" >> "$ENV_FILE"
    fi
done

echo ""
echo "[INFO] Authorization configuration merged into $ENV_FILE"

# Remove the temporary authorization env file (optional - keep for reference)
rm -f "$AUTH_ENV_FILE" 2>/dev/null || true

echo ""
echo "=========================================="
echo "Configuration Merge Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Review the merged configuration in $ENV_FILE"
echo "  2. Rebuild authorization engine image if needed: docker-compose build authorization_engine"
echo "  3. Restart services: docker-compose up -d"
echo ""
