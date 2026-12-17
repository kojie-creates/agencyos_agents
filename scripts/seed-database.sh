#!/bin/bash
# AgencyOS Compliance Dashboard - Demo Data Seeder (via curl)
# Uses Supabase REST API to insert demo data

set -e

SUPABASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co"
API_KEY="${SUPABASE_SERVICE_ROLE_KEY:-}"

if [ -z "$API_KEY" ]; then
    echo "❌ SUPABASE_SERVICE_ROLE_KEY not set - skip seeding"
    exit 0
fi

echo ""
echo "📦 Seeding DEMO data into Supabase via REST API..."
echo ""

# Users demo data
USERS_JSON=$(cat <<EOF
[
  {"username": "alice.security", "email": "alice@agencyos.com", "role": "approver", "department": "Security", "status": "active"},
  {"username": "bob.compliance", "email": "bob@agencyos.com", "role": "compliance_officer", "department": "Compliance", "status": "active"},
  {"username": "charlie.devops", "email": "charlie@agencyos.com", "role": "developer", "department": "Engineering", "status": "active"},
  {"username": "diana.analyst", "email": "diana@agencyos.com", "role": "analyst", "department": "Data Science", "status": "active"}
]
EOF
)

echo "  Inserting users..."
curl -s -X POST "$SUPABASE_URL/rest/v1/users?count=exact" \
  -H "apikey: $API_KEY" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"data\":$USERS_JSON}" | jq -r '.count' && echo "    ✅ Users seeded"

# Pending requests demo data  
REQUESTS_HASH1="abc123demo-deploy-xxxxxx"
REQUESTS_HASH2="xyz789demo-secrets-xxxxxx" 
REQUESTS_HASH3="def456demo-migrate-xxxxxx"

REQUESTS_JSON=$(cat <<EOF
[
  {
    "request_type": "deploy_production",
    "action_hash": "$REQUESTS_HASH1",
    "actor_id": "charlie.devops",
    "scope": {"resource": "api-server", "environment": "production", "operation": "deploy"},
    "risk_level": 3,
    "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"',
    "status": "pending",
    "description": "Deploy v2.1.0 API"
  },
  {
    "request_type": "access_secrets",
    "action_hash": "$REQUESTS_HASH2", 
    "actor_id": "charlie.devops",
    "scope": {"resource": "vault-secrets", "environment": "production", "operation": "read_write"},
    "risk_level": 5,
    "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"',
    "status": "pending", 
    "description": "Access secret vault"
  },
  {
    "request_type": "database_migration",
    "action_hash": "$REQUESTS_HASH3",
    "actor_id": "alice.security", 
    "scope": {"resource": "users_db", "environment": "production", "operation": "schema_migration"},
    "risk_level": 2,
    "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"',
    "status": "pending",
    "description": "Add audit columns"
  }
]
EOF
)

echo "  Inserting pending_requests..."
curl -s -X POST "$SUPABASE_URL/rest/v1/pending_requests?count=exact" \
  -H "apikey: $API_KEY" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"data\":$REQUESTS_JSON}" | jq -r '.count' && echo "    ✅ Pending requests seeded"

# Evidence items demo data
echo "  Inserting evidence_items..."
curl -s -X POST "$SUPABASE_URL/rest/v1/evidence_items?count=exact" \
  -H "apikey: $API_KEY" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"data":[
    {"action_hash": "'"$REQUESTS_HASH1"'", "evidence_type": "deployment_plan", "file_path": "/artifacts/deploy-v2.1.0.yaml", "created_by": "charlie.devops", "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"', "size_bytes": 45678, "checksum": "checksum-1", "status": "verified", "description": "Deployment manifest"},
    {"action_hash": "'"$REQUESTS_HASH1"'", "evidence_type": "security_scan", "file_path": "/artifacts/security-scan.json", "created_by": "diana.analyst", "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"', "size_bytes": 123456, "checksum": "checksum-2", "status": "verified", "description": "Security scan"},
    {"action_hash": "'"$REQUESTS_HASH2"'", "evidence_type": "audit_log", "file_path": "/artifacts/secret-access.log", "created_by": "bob.compliance", "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"', "size_bytes": 2345, "checksum": "checksum-3", "status": "pending_review", "description": "Secret access audit"},
    {"action_hash": "'"$REQUESTS_HASH3"'", "evidence_type": "migration_script", "file_path": "/artifacts/migrate-sql.sql", "created_by": "alice.security", "submitted_at": '"$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"', "size_bytes": 8765, "checksum": "checksum-4", "status": "verified", "description": "Migration script"}
  ]}' | jq -r '.count' && echo "    ✅ Evidence items seeded"

echo ""
echo "=============================================="
echo "  🎉 SEED DATA COMPLETE!"
echo "=============================================="
echo ""
echo "📋 Dashboard available at: http://localhost:8090"
echo "👥 Users visible in Dashboard view"
echo "⏳ Pending requests in Approvals tab"  
echo "📎 Evidence items in Evidence Viewer"
