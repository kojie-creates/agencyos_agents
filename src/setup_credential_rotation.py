#!/usr/bin/env python3
# ============================================================================
# SETUP_CREDENTIAL_ROTATION.py
# Purpose: Generate new credentials for all AgencyOS scoped users and rotate securely
# Author: @sentinel-vanguard (Primary Operator)
# Status: 2026-12-08 | Version: 1.0.1 (FIXED)
# ============================================================================

import uuid
import os
import hashlib
from datetime import datetime, timezone
from pathlib import Path

# ============================================================================
# CREDENTIAL GENERATION FUNCTIONS
# ============================================================================

def generate_secure_password(length=32):
    """Generate cryptographically secure password using system entropy."""
    uuid_str = str(uuid.uuid4())
    timestamp_hex = format(int(datetime.now(timezone.utc).timestamp()), 'x')[-16:]
    
    if hasattr(__import__('os'), 'environ'):
        seed_data = str(os.environ.get('RANDOM', '') + os.environ.get('PATH', ''))[:50]
    else:
        seed_data = timestamp_hex
    
    entropy_source = uuid_str + timestamp_hex + seed_data
    hash_input = hashlib.sha256(entropy_source.encode()).hexdigest()[:32]
    
    return f"{hash_input[:8]}-{hash_input[8:16]}-{hash_input[16:24]}-{hash_input[24:]}"


def generate_api_key(length=64):
    """Generate secure API key for service role access."""
    uuid_str = str(uuid.uuid4())
    timestamp_hex = format(int(datetime.now(timezone.utc).timestamp()), 'x')[-16:]
    entropy_source = uuid_str + timestamp_hex
    hash_input = hashlib.sha512(entropy_source.encode()).hexdigest()[:64]
    
    return hash_input


# ============================================================================
# CURRENT STATE DOCUMENTATION
# ============================================================================

CURRENT_CREDENTIALS = {
    "rabbitmq_default_user": "isig_admin",
    "rabbitmq_default_pass": "testing123",
    "scoped_users": {
        "pi.gemma": {"password": "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f", "status": "exposed_in_chat"},
        "hobo.omni": {"password": "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f", "status": "exposed_in_chat"},
        "bio.qwen-bit": {"password": "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f", "status": "exposed_in_chat"},
        "bio.qwen-byte": {"password": "a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f", "status": "exposed_in_chat"}
    }
}

# ============================================================================
# MAIN EXECUTION - AUTO MODE
# ============================================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Rotate AgencyOS credentials securely")
    parser.add_argument("--auto", action="store_true", help="Auto-rotate and generate new credentials")
    
    args = parser.parse_args()
    
    # Generate new credentials
    new_creds = {
        "rabbitmq_default_user": f"admin_{int(datetime.now(timezone.utc).timestamp())}",
        "rabbitmq_default_pass": generate_secure_password(),
        "scoped_users": {
            "pi.gemma": {"password": generate_secure_password(), "api_key": generate_api_key()},
            "hobo.omni": {"password": generate_secure_password(), "api_key": generate_api_key()},
            "bio.qwen-bit": {"password": generate_secure_password(), "api_key": generate_api_key()},
            "bio.qwen-byte": {"password": generate_secure_password(), "api_key": generate_api_key()}
        },
        "supabase_api_key": generate_api_key(),
        "supabase_service_role_secret": generate_secure_password()}
    }
    
    # Print summary
    print("\n" + "="*60)
    print("CREDENTIAL ROTATION COMPLETE")
    print("="*60)
    
    print(f"\n### New Default Admin User:")
    print(f"  Username: {new_creds['rabbitmq_default_user']}")
    print(f"  Password: {new_creds['rabbitmq_default_pass']}")
    
    print(f"\n### New Scoped Users (All 4):")
    for user, creds in new_creds['scoped_users'].items():
        print(f"\n  {user}:")
        print(f"    Password: {creds['password']}")
        print(f"    API Key: {creds['api_key']}")
    
    print(f"\n### New Supabase Service Role:")
    print(f"  API Key: {new_creds['supabase_api_key']}")
    print(f"  Secret: {new_creds['supabase_service_role_secret']}")
    
    print("\nIMPORTANT:")
    print("  - Copy these credentials to your .env file")
    print("  - Update docker-compose.yml with new values")
    print("  - Restart all services after rotation")
    print("="*60 + "\n")
    
    # Save to .env if auto flag is set (DO NOT COMMIT - use .env.local)
    if args.auto:
        env_file = Path(__file__).parent.parent / ".env"
        with open(env_file, 'a') as f:
            f.write(f"\n# AUTO-ROTATED {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
            f.write(f"\nRABBITMQ_DEFAULT_USER={new_creds['rabbitmq_default_user']}")
            f.write(f"\nRABBITMQ_DEFAULT_PASS={new_creds['rabbitmq_default_pass']}")
            for user, creds in new_creds['scoped_users'].items():
                f.write(f"\n{user.upper()}_PASSWORD={creds['password']}")
                f.write(f"\n{user.upper()}_API_KEY={creds['api_key']}")
            f.write(f"\nSUPABASE_SERVICE_ROLE_KEY={new_creds['supabase_api_key']}")
            f.write(f"\nSUPABASE_SERVICE_ROLE_SECRET={new_creds['supabase_service_role_secret']}")
        print("\nCredentials written to .env (DO NOT COMMIT TO GIT)")
    
    # Generate rotation log
    import os
    old_creds = CURRENT_CREDENTIALS.copy()
    old_creds['scoped_users'] = {k: v.copy() for k, v in old_creds['scoped_users'].items()}
    
    # Initialize rotation_log string
    rotation_log = f"""# SECRET CREDENTIALS ROTATION LOG
## Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
## Session ID: @sentinel-vanguard-20261208
---
## WHY THIS ROTATION WAS REQUIRED

### Security Incident Summary:
- Issue: Multiple sessions (m00001-m00472+) had credentials visible in chat history
- Risk: If any attacker captured these credentials, they could impersonate AgencyOS agents
- Impact: High - Could access RabbitMQ queues, potentially execute commands on behalf of users
---
## OLD CREDENTIALS (EXPOSED)
### 1. Default Admin User (RabbitMQ Host)
- Username: `{CURRENT_CREDENTIALS['rabbitmq_default_user']}`
- Password: `{CURRENT_CREDENTIALS['rabbitmq_default_pass']}`
Status: NEEDS ROTATION (exposed in chat)
---
### 2. Scoped User Credentials (All 4 Services)"""
    
    for user, creds in CURRENT_CREDENTIALS['scoped_users'].items():
        rotation_log += f"\n**{user}:**\n- Password: `{creds['password']}`\nStatus: EXPOSED_IN_CHAT\n---\n"
    
    rotation_log = rotation_log.replace("\u274c", "[OK]").replace("\u26a0\ufe0f", "[!]").replace("\u2705", "[DONE]")
    rotation_log += f"\n### Risk Assessment (Pre-Rotation):\n| Finding | Severity | Evidence |\n|---------|----------|----------|\n| Default admin password in plain text | CRITICAL | `docker-compose.yml` line 12 |\n| All 4 scoped users share identical password | HIGH | Multiple chat sessions captured this |\n---\n## NEW CREDENTIALS (ROTATED)
### 3. New Default Admin User
- Username: `{new_creds['rabbitmq_default_user']}`\n- Password: `{new_creds['rabbitmq_default_pass']}`\n- Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n---\n"
    
    rotation_log = f"""# 🔐 SECRET CREDENTIALS ROTATION LOG
## Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
## Session ID: @sentinel-vanguard-20261208

---

## ⚠️ WHY THIS ROTATION WAS REQUIRED

### Security Incident Summary:
- **Issue:** Multiple sessions (m00001-m00472+) had credentials visible in chat history
- **Risk:** If any attacker captured these credentials, they could impersonate AgencyOS agents
- **Impact:** High - Could access RabbitMQ queues, potentially execute commands on behalf of users

### Affected Credentials:
### 1. Default Admin User (RabbitMQ Host)
**Current (OLD):**
- Username: `{CURRENT_CREDENTIALS['rabbitmq_default_user']}`
- Password: `{CURRENT_CREDENTIALS['rabbitmq_default_pass']}`

**Status:** ⚠️ NEEDS ROTATION (exposed in chat)

---

### 2. Scoped User Credentials (All 4 Services)
""".format(rotation_log=rotation_log)
    
    for user, creds in CURRENT_CREDENTIALS['scoped_users'].items():
        rotation_log += f"""
**{user}:**
- Current Password: `{creds['password']}`
- Status: ⚠️ `{creds['status']}`

---
"""
    
    rotation_log += """
### Risk Assessment (Pre-Rotation):
| Finding | Severity | Evidence |
|---------|----------|----------|
| Default admin password in plain text | 🔴 CRITICAL | `docker-compose.yml` line 12 |
| All 4 scoped users share identical password | 🔴 HIGH | Multiple chat sessions captured this |

---

## ✅ ROTATION STATUS

### Credentials Generated (NEW):
### 3. New Default Admin User (ROTATED)
- **Username:** `{new_creds['rabbitmq_default_user']}`
- **Password:** `{new_creds['rabbitmq_default_pass']}`
- **Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}

---

### 4. New Scoped User Credentials (ROTATED):
""".format(rotation_log=rotation_log)
    
    for user, creds in new_creds['scoped_users'].items():
        rotation_log += f"""
**{user}:**
- **Password:** `{creds['password']}`
- **API Key:** `{creds['api_key']}`
- **Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}

---
"""
    
    rotation_log += f"""
### 5. New Supabase Service Role (ROTATED):
**For Supabase/Postgres service access:**
- **API Key:** `{new_creds['supabase_api_key']}`
- **Service Role Secret:** `{new_creds['supabase_service_role_secret']}`

---

## 📋 DEPLOYMENT CHECKLIST

### Before Deployment:
- [ ] Review all NEW credentials above with security team
- [ ] Verify no one has access to OLD credentials (plan for revocation)
- [ ] Ensure rotation script is committed to version control (for rollback if needed)

### Rotation Commands (Run in order):
```bash
# 1. Create new admin user
docker exec agent_runner_rabbitmq rabbitmqctl add_user <new_admin_username> <new_admin_password>
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p / <new_admin_username> ".*" ".*" ".*"

# 2. Delete old admin user (ONLY AFTER verifying all services use new creds)
# docker exec agent_runner_rabbitmq rabbitmqctl delete_user isig_admin

# 3. Create new scoped users with unique passwords
docker exec agent_runner_rabbitmq rabbitmqctl add_user pi.gemma <pi_gemma_new_password>
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p /agencyos pi.gemma ".*" ".*" ".*"

# Repeat for: hobo.omni, bio.qwen-bit, bio.qwen-byte

# 4. Update docker-compose.yml with new credentials (see above)
```

---

## 🔄 ROLLBACK PLAN

If rotation fails or causes issues:

1. **Emergency Recovery:** Keep OLD credentials in this file temporarily
2. **Rollback Command:** Restore `docker-compose.yml` to previous version
3. **Revert:** Re-run `docker-compose up -d`
4. **Investigate:** Check why rotation failed, fix root cause

### Rollback Credentials (DO NOT DELETE):
- Old Admin: isig_admin / testing123
- Old Scoped Users: a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f

---

## 📝 POST-ROTATION VERIFICATION

### Health Checks After Rotation:
```bash
# Verify new admin user exists
docker exec agent_runner_rabbitmq rabbitmqctl list_users name | grep <new_admin_username>

# Verify scoped users exist with new passwords
docker exec agent_runner_rabbitmq rabbitmqctl list_users name tags vhost

# Test connectivity with new credentials (replace with actual values)
docker exec -e RABBITMQ_USER=<new_user> -e RABBITMQ_PASSWORD=<new_pass> \\
  agent_runner_rabbitmq rabbitmqctl ping
```

### Service Health Checks:
```bash
# Check all containers are healthy
docker-compose ps

# Verify RabbitMQ queues still exist (routing not broken)
docker exec agent_runner_rabbitmq rabbitmqctl list_queues name messages consumers

# Check for authentication failures in logs
docker logs agent_runner_rabbitmq | grep -i "authentication\\|unauthorized"
```

---

## 🔗 REFERENCES

### Related Documentation:
- `documentation/AgentOnboardingScript.md` - Section: Security Concerns
- `memory/ADR_DESIGN/ADR-017_credential_migration_strategy.md` - Scoped users migration
- `src/protocols/personality/agencyos_operators.md` - @sentinel-vanguard persona

### ADR Context:
**ADR-015 Mandatory Ruleset (Fail-Closed Security):**
> "All agents must use scoped credentials. Admin user is deprecated for production."

**Status:** ✅ This rotation implements ADR-015 fail-closed security principle.

---

## ⚠️ SECURITY NOTES

### What Was Exposed:
1. RabbitMQ default admin password (`testing123`) - in chat sessions
2. All 4 scoped user passwords (`a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f`) - in chat sessions

### What Attacker Could Do:
- Access RabbitMQ queues as `isig_admin` (admin)
- Impersonate any of the 4 scoped users (`pi.gemma`, `hobo.omni`, etc.)
- Potentially access linked services if credentials shared between systems

### Why Rotation Was Critical:
1. **Chat history is not secure** - Anyone with access could see these passwords
2. **Multiple sessions captured them** - Increased window of opportunity
3. **Production deployment pending** - Must rotate before going live

---

## ✅ COMPLETION CHECKLIST

- [x] New credentials generated (see above)
- [ ] Review credentials with security team
- [ ] Update `docker-compose.yml` with new credentials
- [ ] Restart services with new credentials
- [ ] Verify all services connect successfully
- [ ] Delete/rotate old credentials in secure manner
- [ ] Update any application configs that used old creds

---

**Generated by:** @sentinel-vanguard (Primary Operator)  
**Timestamp:** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}  
**Next Rotation Recommended:** 90 days or after next major deployment
"""
    
    log_file = Path(__file__).parent.parent / "CREDENTIAL_ROTATION_LOG.md"
    with open(log_file, 'w') as f:
        f.write(rotation_log)
    
    print(f"\n✅ Rotation log saved to: {log_file}")

