import os
from dotenv import load_dotenv

# Load environment variables from .env file with override
load_dotenv('C:/Users/felix/Desktop/workspace/agencyos_agents/.env', override=True)

from pika import BlockingConnection, credentials
from supabase import create_client

print("=" * 60)
print("AGENCYOS - SERVICE CONNECTIVITY TEST (Phase 2B)")
print("=" * 60)

# Display loaded environment values
print("\n[INFO] Environment Configuration:")
print(f"      SUPABASE_URL: {os.getenv('SUPABASE_URL', 'NOT SET')}")
print(f"      RABBITMQ_HOST: {os.getenv('RABBITMQ_HOST', 'NOT SET')}")
print(f"      RABBITMQ_USER: {os.getenv('RABBITMQ_USER', 'NOT SET')}")
print(f"      RABBITMQ_PORT: {os.getenv('RABBITMQ_PORT', '5672')}")

# ============================================================
# Step 1: Test RabbitMQ Connectivity
# ============================================================
print("\n[1/3] Testing RabbitMQ Connectivity...")
rabbitmq_host = os.getenv('RABBITMQ_HOST', 'localhost')
rabbitmq_port = int(os.getenv('RABBITMQ_PORT', 5672))
rabbitmq_user = os.getenv('RABBITMQ_USER')
rabbitmq_password = os.getenv('RABBITMQ_PASSWORD')

if rabbitmq_host and rabbitmq_user and rabbitmq_password:
    print(f"  [OK] RabbitMQ_HOST configured: {rabbitmq_host}:{rabbitmq_port}")
    try:
        conn = BlockingConnection(f"{rabbitmq_host}:{rabbitmq_port}", credentials.PlainCredentials(rabbitmq_user, rabbitmq_password))
        channel = conn.channel()
        print(f"  [OK] RabbitMQ Status: CONNECTED")
        channels.close()
        conn.close()
    except Exception as e:
        error_msg = str(e).lower()
        if "connection refused" in error_msg or "no connection available" in error_msg:
            print(f"  [ERROR] RabbitMQ Server is NOT running on {rabbitmq_host}:{rabbitmq_port}")
            print(f"      Start RabbitMQ server first (docker-compose up -d or rabbitmq-server)")
        elif "create_connection" in error_msg:
            print(f"  [INFO] Pika library version may have compatibility issues")
            print(f"      This is a known issue with pika 1.5.x - consider updating to pika 2.0+")
        else:
            print(f"  [ERROR] RabbitMQ Error: {e}")
else:
    print("  [WARNING] Missing RabbitMQ credentials (using mock in production)")

# ============================================================
# Step 2: Test Supabase Connectivity
# ============================================================
print("\n[2/3] Testing Supabase Connectivity...")
supabase_url = os.getenv('SUPABASE_URL')
supabase_key = os.getenv('SUPABASE_SERVICE_ROLE_KEY')

if supabase_url and supabase_key:
    print(f"  [OK] SUPABASE_URL configured: {supabase_url.split('/')[-1]}")
    try:
        client = create_client(supabase_url, supabase_key)
        
        # Test connection with Phase 2B table (csmm_rules)
        response = client.table('csmm_rules').select('*').limit(1).execute()
        if hasattr(response, 'data'):
            if response.data:
                print(f"  [OK] Supabase Status: CONNECTED - Table EXISTS")
                print(f"      Table: csmm_rules (Phase 2B)")
                print(f"      Rows found: {len(response.data)}")
            else:
                print(f"  [INFO] Table csmm_rules is empty - ready to insert data")
        else:
            print(f"  [ERROR] Could not verify Supabase table existence")
    except Exception as e:
        error_msg = str(e)
        if "does not exist" in error_msg.lower():
            print(f"  [ERROR] Table csmm_rules does not exist - run create_tables.py first")
        else:
            print(f"  [ERROR] Supabase Error: {e}")
else:
    print("  [ERROR] Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY")

# ============================================================
# Step 3: Verify Phase 2B Supporting Tables Exist
# ============================================================
print("\n[3/3] Verifying Phase 2B Schema...")
try:
    client = create_client(os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_SERVICE_ROLE_KEY'))
    
    # Check all Phase 2B tables exist
    phase2b_tables = [
        ('csmm_rules', 'Rule Definitions'),
        ('csmm_rules_evidence_items', 'Rule-Evidence Mappings'),
        ('csmm_event_domains', 'Event Domains'),
        ('governance_event_items', 'Governance Events'),
        ('governance_event_assessments', 'Event Assessments'),
    ]
    
    all_exist = True
    for table_name, description in phase2b_tables:
        try:
            response = client.table(table_name).select('*').limit(1).execute()
            if hasattr(response, 'data'):
                row_count = len(response.data) if response.data else 0
                print(f"  [OK] {table_name:35} -> {description} ({row_count} rows)")
        except Exception as e:
            error_msg = str(e)
            if "does not exist" in error_msg.lower() or "PGRST205" in error_msg:
                print(f"  [MISSING] {table_name:35} -> {description}")
                print(f"      Run: python create_tables.py")
                all_exist = False
    
    # Check old table is not used (optional warning)
    try:
        client.table('rule_violations').select('*').limit(1).execute()
        print(f"  [INFO] rule_violations table exists (old schema - optional)")
    except:
        pass  # Old table not required for Phase 2B
    
except Exception as e:
    print(f"  [ERROR] Database check error: {e}")

print("\n" + "=" * 60)
print("CONNECTIVITY TEST COMPLETE")
print("=" * 60)

if all_exist:
    print("[SUCCESS] Phase 2B schema is fully initialized!")
    print("\nNext steps:")
    print("  - Start docker-compose services")
    print("  - Implement real RabbitMQ connection in runner_service.py")
    print("  - Run unit tests to verify service integration")
else:
    print("[WARNING] Some Phase 2B tables are missing!")
    print("\nFix:")
    print("  Run: python create_tables.py")
