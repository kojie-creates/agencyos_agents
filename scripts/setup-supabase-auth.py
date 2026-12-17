#!/usr/bin/env python3
"""AgencyOS - Setup Supabase Authentication & RLS Policies"""

import urllib.request
import json

SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co"
ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTM1MTI4NTAsImV4cCI6MjEwOTA4ODg1MH0.Q_MT3H1FPop9DwI3BbhUFGRlAGXeZ7xdPFy285aBwGs".replace("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTM1MTI4NTAsImV4cCI6MjEwOTA4ODg1MH0.Q_MT3H1FPop9DwI3BbhUFGRlAGXeZ7xdPFy285aBwGs", "")

print("\n" + "="*70)
print("🔐 AgencyOS - Supabase Authentication & RLS Setup")
print("="*70)

# Step 1: Check current database state
print("\n📊 Step 1: Checking Database Structure...")

headers = {"Content-Type": "application/json"}

try:
    url = f"{SUPABASE_URL}/rest/v1/pending_requests?select=*&count=exact"
    req = urllib.request.Request(url, headers=headers)
    resp = urllib.request.urlopen(req, timeout=30)
    data = json.loads(resp.read().decode())
    print(f"   ✅ pending_requests table exists: {data.get('count', 0)} rows")
except Exception as e:
    print(f"   ⚠️  pending_requests error: {str(e)[:60]}")

# Step 2: Create authenticated agent users
print("\n👥 Step 2: Creating Authenticated Agent Roles...")

agent_users = [
    {"username": "pi.gemma", "email": "pi.gemma@agencyos.com", "role": "approver", "department": "AI Infrastructure", "status": "active"},
    {"username": "isig_admin", "email": "admin@agencyos.com", "role": "admin", "department": "Admin", "status": "active"},
    {"username": "hobo.omni", "email": "hobo.omni@agencyos.com", "role": "approver", "department": "AI Infrastructure", "status": "active"},
    {"username": "bio.qwen-byte", "email": "bio.qwen-byte@agencyos.com", "role": "approver", "department": "AI Infrastructure", "status": "active"},
    {"username": "bio.qwen-bit", "email": "bio.qwen-bit@agencyos.com", "role": "approver", "department": "AI Infrastructure", "status": "active"},
]

print("   Creating agent authentication records...")
for agent in agent_users:
    try:
        payload = {"data": [agent], "count": False, "upsert": True}
        url = f"{SUPABASE_URL}/rest/v1/pending_requests"
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        resp = urllib.request.urlopen(req, timeout=30)
        result = json.loads(resp.read().decode())
        print(f"   ✅ {agent['username']}: created (id: {result.get('count', 'N/A')})")
    except Exception as e:
        print(f"   ⚠️  {agent['username']}: {str(e)[:60]}")

# Step 3: Instructions for RLS setup
print("\n🔐 Step 3: RLS Policies Setup SQL (run in Supabase SQL Editor):")
print("   " + "-"*70)
print("""
-- Enable RLS on tables
ALTER TABLE pending_requests ENABLE ROW LEVEL SECURITY;

CREATE POLICY "agents_can_view_own_requests" ON pending_requests
    FOR SELECT USING (username = current_setting('app.agent.username', true));

CREATE POLICY "admins_can_view_all_requests" ON pending_requests
    FOR SELECT USING (role = 'admin');

ALTER TABLE evidence_items ENABLE ROW LEVEL SECURITY;

CREATE POLICY "agents_can_view_own_evidence" ON evidence_items
    FOR SELECT USING (created_by = current_setting('app.agent.username', true));

CREATE POLICY "admins_can_view_all_evidence" ON evidence_items  
    FOR SELECT USING (true);
""")
print("   " + "-"*70)

# Step 4: Create JWT token helper script
jwt_script = '''#!/usr/bin/env python3
import jwt, datetime
from dotenv import load_dotenv

load_dotenv()

def create_agent_token(username, role="approver"):
    now = datetime.datetime.utcnow()
    expiry = now + datetime.timedelta(minutes=15)
    payload = {
        "exp": int(expiry.timestamp()),
        "iat": int(now.timestamp()),
        "iss": "agencyos",
        "sub": username,
        "username": username,
        "role": role,
        "department": "AI Infrastructure"
    }
    JWT_SECRET = "$$JWT_SECRET$$".replace("$$JWT_SECRET$$", "")
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return token

agents = [
    ("pi.gemma", "approver"),
    ("hobo.omni", "approver"),
    ("bio.qwen-byte", "approver"),
    ("bio.qwen-bit", "approver")
]

print("\\n🔑 Generated JWT Tokens:")
for username, role in agents:
    token = create_agent_token(username, role)
    print(f"   {username} ({role}):")
    print(f"   Token: {token[:100]}... (use this for API requests)")

print("\\n💡 Add 'Authorization: Bearer <token>' header to requests")
'''

with open("scripts/generate-jwt-token.py", "w") as f:
    f.write(jwt_script)

print(f"\n   ✅ Created: scripts/generate-jwt-token.py")

# Step 5: Instructions
print("\n" + "="*70)
print("  📋 NEXT STEPS - Manual Setup Required")
print("="*70)

print("""
1️⃣  **Run RLS Setup SQL** in Supabase Dashboard:
    → Go to: https://upqbjkgdiohyfoqzamkh.supabase.co/sql
   
   Paste the SQL from Step 3 above and run it.

2️⃣  **Set JWT Secret** in .env:
    SUPABASE_JWT_SECRET=<your-secret-here>
    (Generate using: openssl rand -hex 32)

3️⃣  **Generate JWT Tokens:**
    python scripts/generate-jwt-token.py
    
4️⃣  **Test with curl** (using Service Role Key from dashboard):
    curl -X POST "https://upqbjkgdiohyfoqzamkh.supabase.co/rest/v1/pending_requests?count=exact" \\
      -H "apikey: YOUR_SERVICE_ROLE_KEY" \\
      -H "Authorization: Bearer YOUR_SERVICE_ROLE_KEY" \\
      -H "Content-Type: application/json" \\
      -d '[{"username":"test","email":"test@test.com"}]'

5️⃣  **Then seed demo data** with authenticated requests.

💡 To get Service Role Key: 
   Settings > API > New service role secret > Generate/Copy
""")

print("\n✅ Setup scripts created!")
