#!/bin/bash
# AgencyOS Compliance Dashboard - Demo Data Seeder (Single Record POST)

SERVICE_ROLE_KEY="sb_secret_y4N2R_sESeO_EXHxTP-hlw_gSTrlZBP"
BASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"

echo "📦 Seeding DEMO data into Supabase..."
echo "   API Key: ${SERVICE_ROLE_KEY:0:40}..."
echo ""

# ============================================
# 1. SEED USERS - Scoped Agent Users (Single Record POST)
# ============================================
echo "👥 Inserting 4 Scoped User Accounts..."

curl -sS -X POST "$BASE_URL/users" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"username":"bio.qwen-byte","email":"bio.qwen-byte@agencyos.com","role":"system_actor","department":"Byte Model","status":"active"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/users" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"username":"bio.qwen-bit","email":"bio.qwen-bit@agencyos.com","role":"system_actor","department":"Bit Model","status":"active"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/users" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"username":"pi.gemma","email":"pi.gemma@agencyos.com","role":"system_actor","department":"Gemma Model","status":"active"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/users" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"username":"hobo.omni","email":"hobo.omni@agencyos.com","role":"system_actor","department":"Omni Model","status":"active"}' | python3 -m json.tool

# ============================================
# 2. SEED PENDING REQUESTS (Single Record POST)
# ============================================
echo ""
echo "⏳ Inserting 3 Demo Requests..."

curl -sS -X POST "$BASE_URL/pending_requests" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"request_type":"deploy_production","action_hash":"abc123demo-deploy-xxxxxx","actor_id":"charlie.devops","scope":{"resource":"api-server","environment":"production"},"risk_level":3,"submitted_at":"2026-12-17T00:00:00Z","status":"pending","description":"Deploy v2.1.0 API"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/pending_requests" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"request_type":"access_secrets","action_hash":"xyz789demo-secrets-xxxxxx","actor_id":"charlie.devops","scope":{"resource":"vault-secrets","environment":"production"},"risk_level":5,"submitted_at":"2026-12-17T00:00:00Z","status":"pending","description":"Access secret vault"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/pending_requests" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"request_type":"database_migration","action_hash":"def456demo-migrate-xxxxxx","actor_id":"alice.security","scope":{"resource":"users_db","environment":"production"},"risk_level":2,"submitted_at":"2026-12-17T00:00:00Z","status":"pending","description":"Add audit columns"}' | python3 -m json.tool

# ============================================
# 3. SEED EVIDENCE ITEMS (Single Record POST)
# ============================================
echo ""
echo "📎 Inserting 4 Demo Evidence Items..."

curl -sS -X POST "$BASE_URL/evidence_items" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action_hash":"abc123demo-deploy-xxxxxx","evidence_type":"deployment_plan","file_path":"/artifacts/deploy-v2.1.0.yaml","created_by":"charlie.devops","submitted_at":"2026-12-17T00:00:00Z","size_bytes":45678,"checksum":"checksum-evidence-1","status":"verified"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/evidence_items" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action_hash":"abc123demo-deploy-xxxxxx","evidence_type":"security_scan","file_path":"/artifacts/security-scan.json","created_by":"diana.analyst","submitted_at":"2026-12-17T00:00:00Z","size_bytes":123456,"checksum":"checksum-evidence-2","status":"verified"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/evidence_items" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action_hash":"xyz789demo-secrets-xxxxxx","evidence_type":"audit_log","file_path":"/artifacts/secret-access.log","created_by":"bob.compliance","submitted_at":"2026-12-17T00:00:00Z","size_bytes":2345,"checksum":"checksum-evidence-3","status":"pending_review"}' | python3 -m json.tool

curl -sS -X POST "$BASE_URL/evidence_items" \
  -H "apikey: $SERVICE_ROLE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"action_hash":"def456demo-migrate-xxxxxx","evidence_type":"migration_script","file_path":"/artifacts/migrate-sql.sql","created_by":"alice.security","submitted_at":"2026-12-17T00:00:00Z","size_bytes":8765,"checksum":"checksum-evidence-4","status":"verified"}' | python3 -m json.tool

echo ""
echo "=========================================="
echo "  🎉 SEED DATA COMPLETE!"
echo "=========================================="
echo ""
echo "📋 Dashboard available at: http://localhost:8090"
echo ""
echo "📊 Demo data:"
echo "   • Users: 4 scoped agents (bio.qwen-byte, bio.qwen-bit, pi.gemma, hobo.omni)"
echo "   • Requests: 3 pending approvals for review"  
echo "   • Evidence: 4 items for compliance audit"
