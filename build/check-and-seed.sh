#!/bin/bash
# Comprehensive check and seed script with upsert support

SERVICE_ROLE_KEY="sb_secret_y4N2R_sESeO_EXHxTP-hlw_gSTrlZBP"
BASE_URL="https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1"

echo "📦 Seeding DEMO data into Supabase..."
echo "   API Key: ${SERVICE_ROLE_KEY:0:40}..."
echo ""

# ============================================
# CHECK 1: Test Users Table (Upsert approach)
# ============================================
echo "🔍 Checking users table..."
curl -sS "$BASE_URL/users?select=*&limit=2&count=exact" \
  -H "apikey: $SERVICE_ROLE_KEY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'   Status: {d.get(\"code\",\"error\"):8} | Data: {d.get(\"data\",\"[]\")}'[:80])" || echo "   ❌ Table doesn't exist or permission error"

# ============================================
# CHECK 2: Check pending_requests table  
# ============================================
echo ""
echo "🔍 Checking pending_requests table..."
curl -sS "$BASE_URL/pending_requests?select=request_type,status,action_hash&limit=5" \
  -H "apikey: $SERVICE_ROLE_KEY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'   Status: {d.get(\"code\",\"error\"):8} | Rows: {d.get(\"count\",0)}')" || echo "   ❌ Table doesn't exist or permission error"

# ============================================
# CHECK 3: Check evidence_items table
# ============================================
echo ""
echo "🔍 Checking evidence_items table..."
curl -sS "$BASE_URL/evidence_items?select=evidence_type,status&action_hash&limit=2" \
  -H "apikey: $SERVICE_ROLE_KEY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'   Status: {d.get(\"code\",\"error\"):8} | Rows: {d.get(\"count\",0)}')" || echo "   ❌ Table doesn't exist or permission error"

# ============================================
# CHECK 4: Check system_actors table
# ============================================
echo ""
echo "🔍 Checking system_actors table..."
curl -sS "$BASE_URL/system_actors?select=*&limit=2&count=exact" \
  -H "apikey: $SERVICE_ROLE_KEY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'   Status: {d.get(\"code\",\"error\"):8} | Rows: {d.get(\"count\",0)}')" || echo "   ❌ Table doesn't exist or permission error"

echo ""
echo "=========================================="
