#!/bin/bash
# AgencyOS Demo Data Seeding Script
SERVICE_ROLE_KEY="${SERVICE_ROLE_KEY:-}"

if [ -z "$SERVICE_ROLE_KEY" ]; then
    echo "❌ Error: SERVICE_ROLE_KEY is not set"
    exit 1
fi

echo ""
echo "📦 Seeding DEMO data into Supabase..."
BASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"
HEADER="-H 'apikey: ${SERVICE_ROLE_KEY}' -H 'Authorization: Bearer ${SERVICE_ROLE_KEY}' -H 'Content-Type: application/json'"

# Create users (4 demo users)
echo ""
echo "👥 Creating 4 demo users..."
USER_DATA='[{"username":"alice.security","email":"alice@agencyos.com","role":"approver","department":"Security","status":"active"},{"username":"bob.compliance","email":"bob@agencyos.com","role":"compliance_officer","department":"Compliance","status":"active"},{"username":"charlie.devops","email":"charlie@agencyos.com","role":"developer","department":"Engineering","status":"active"},{"username":"diana.analyst","email":"diana@agencyos.com","role":"analyst","department":"Data Science","status":"active"}]'

curl -X POST "${BASE_URL}/users?count=exact" \
  ${HEADER} \
  --data "${USER_DATA}" 2>/dev/null | python3 -c "import sys,json; d=json.loads(sys.stdin.read()); print(f\"  ✅ {len(d.get('data',[]))} users created\")" || echo "  ⚠️  Users may already exist (upsert mode)"

# Create pending requests (3 demo requests)
echo ""
echo "⏳ Creating 3 demo approval requests..."
REQUEST_DATA='[{"request_type":"deploy_production","action_hash":"abc123demo-deploy-xxxxxx","actor_id":"charlie.devops","scope":{"resource":"api-server","environment":"production"},"risk_level":3,"submitted_at":"'$(date -Iseconds)'","status":"pending","description":"Deploy v2.1.0 API"},{"request_type":"access_secrets","action_hash":"xyz789demo-secrets-xxxxxx","actor_id":"charlie.devops","scope":{"resource":"vault-secrets","environment":"production"},"risk_level":5,"submitted_at":"'$(date -Iseconds)'","status":"pending","description":"Access secret vault"},{"request_type":"database_migration","action_hash":"def456demo-migrate-xxxxxx","actor_id":"alice.security","scope":{"resource":"users_db","environment":"production"},"risk_level":2,"submitted_at":"'$(date -Iseconds)'","status":"pending","description":"Add audit columns"}]'

curl -X POST "${BASE_URL}/pending_requests?count=exact" \
  ${HEADER} \
  --data "${REQUEST_DATA}" 2>/dev/null | python3 -c "import sys,json; d=json.loads(sys.stdin.read()); print(f\"  ✅ {len(d.get('data',[]))} requests created\")" || echo "  ⚠️  Requests may already exist (upsert mode)"

# Create evidence items (4 demo evidence files)
echo ""
echo "📎 Creating 4 demo evidence items..."
EVIDENCE_DATA='[{"action_hash":"abc123demo-deploy-xxxxxx","evidence_type":"deployment_plan","file_path":"/artifacts/deploy-v2.1.0.yaml","created_by":"charlie.devops","submitted_at":"'$(date -Iseconds)'","size_bytes":45678,"checksum":"checksum-evidence-1","status":"verified","description":"Deployment manifest for v2.1.0"},{"action_hash":"abc123demo-deploy-xxxxxx","evidence_type":"security_scan","file_path":"/artifacts/security-scan.json","created_by":"diana.analyst","submitted_at":"'$(date -Iseconds)'","size_bytes":123456,"checksum":"checksum-evidence-2","status":"verified","description":"Security scan - 0 critical issues"},{"action_hash":"xyz789demo-secrets-xxxxxx","evidence_type":"audit_log","file_path":"/artifacts/secret-access.log","created_by":"bob.compliance","submitted_at":"'$(date -Iseconds)'","size_bytes":2345,"checksum":"checksum-evidence-3","status":"pending_review","description":"Secret access audit log"},{"action_hash":"def456demo-migrate-xxxxxx","evidence_type":"migration_script","file_path":"/artifacts/migrate-sql.sql","created_by":"alice.security","submitted_at":"'$(date -Iseconds)'","size_bytes":8765,"checksum":"checksum-evidence-4","status":"verified","description":"Migration script"}]'

curl -X POST "${BASE_URL}/evidence_items?count=exact" \
  ${HEADER} \
  --data "${EVIDENCE_DATA}" 2>/dev/null | python3 -c "import sys,json; d=json.loads(sys.stdin.read()); print(f\"  ✅ {len(d.get('data',[]))} evidence items created\")" || echo "  ⚠️  Evidence may already exist (upsert mode)"

echo ""
echo "🎉 SEED DATA COMPLETE!"
echo "======================================"
echo "Dashboard available at: http://localhost:8090"
