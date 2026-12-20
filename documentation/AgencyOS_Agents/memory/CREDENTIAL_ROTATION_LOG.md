# SECRET CREDENTIALS ROTATION LOG
## Generated: 2026-12-08T19:40:45Z
## Session ID: @sentinel-vanguard-20261208

---

## WHY THIS ROTATION WAS REQUIRED

### Security Incident Summary:
- **Issue:** Multiple sessions (m00001-m00472+) had credentials visible in chat history
- **Risk:** If any attacker captured these credentials, they could impersonate AgencyOS agents
- **Impact:** High - Could access RabbitMQ queues, potentially execute commands on behalf of users

---

## OLD CREDENTIALS (EXPOSED)

### 1. Default Admin User (RabbitMQ Host)
- Username: isig_admin
- Password: testing123
Status: NEEDS ROTATION (exposed in chat)

---

### 2. Scoped User Credentials (All 4 Services)

**pi.gemma:**
- Password: [REDACTED-T0-hex]
Status: EXPOSED_IN_CHAT

---

**hobo.omni:**
- Password: [REDACTED-T0-hex]
Status: EXPOSED_IN_CHAT

---

**bio.qwen-bit:**
- Password: [REDACTED-T0-hex]
Status: EXPOSED_IN_CHAT

---

**bio.qwen-byte:**
- Password: [REDACTED-T0-hex]
Status: EXPOSED_IN_CHAT

---

## Risk Assessment (Pre-Rotation):

| Finding | Severity | Evidence |
|---------|----------|----------|
| Default admin password in plain text | CRITICAL | `docker-compose.yml` line 12 |
| All 4 scoped users share identical password | HIGH | Multiple chat sessions captured this |

---

## NEW CREDENTIALS (ROTATED)

### 3. New Default Admin User
- Username: admin_1796787645
- Password: 8cfa3a8d-8d89bbab-37406b0b-980ab94a
- Generated: 2026-12-08T19:40:45Z

---

### 4. New Scoped User Credentials (ROTATED)

**pi.gemma:**
- Password: [REDACTED-T0-hex]
- API Key: [REDACTED-T0-key]

---

**hobo.omni:**
- Password: [REDACTED-T0-hex]
- API Key: [REDACTED-T0-key]

---

**bio.qwen-bit:**
- Password: [REDACTED-T0-hex]
- API Key: [REDACTED-T0-key]

---

**bio.qwen-byte:**
- Password: [REDACTED-T0-hex]
- API Key: [REDACTED-T0-key]

---

### 5. New Supabase Service Role (ROTATED)
- API Key: [REDACTED-T0-key]
- Secret: [REDACTED-T0-secret]

---

## DEPLOYMENT CHECKLIST

### Before Deployment:
- [ ] Review all NEW credentials above with security team
- [ ] Verify no one has access to OLD credentials (plan for revocation)
- [ ] Ensure rotation script is committed to version control (for rollback if needed)

### Rotation Commands (Run in order):

```bash
# 1. Create new admin user
docker exec agent_runner_rabbitmq rabbitmqctl add_user admin_1796787645 8cfa3a8d-8d89bbab-37406b0b-980ab94a
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p / admin_1796787645 ".*" ".*" ".*"

# 2. Delete old admin user (ONLY AFTER verifying all services use new creds)
# docker exec agent_runner_rabbitmq rabbitmqctl delete_user isig_admin

# 3. Create new scoped users with unique passwords
docker exec agent_runner_rabbitmq rabbitmqctl add_user pi.gemma e97fd52a-ee6f5d29-2f4c2e82-7a7ec5f1
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p /agencyos pi.gemma ".*" ".*" ".*"

# Repeat for: hobo.omni, bio.qwen-bit, bio.qwen-byte

# 4. Update docker-compose.yml with new credentials (see CREDENTIAL_ROTATION_PLAN.md)
```

---

## ROLLBACK PLAN

If rotation fails or causes issues:

1. **Emergency Recovery:** Keep OLD credentials in this file temporarily
2. **Rollback Command:** Restore `docker-compose.yml` to previous version  
3. **Revert:** Re-run `docker-compose up -d`
4. **Investigate:** Check why rotation failed, fix root cause

### Rollback Credentials (DO NOT DELETE):
- Old Admin: isig_admin / testing123
- Old Scoped Users: [REDACTED-T0-hex]

---

## POST-ROTATION VERIFICATION

### Health Checks After Rotation:

```bash
# Verify new admin user exists
docker exec agent_runner_rabbitmq rabbitmqctl list_users name | grep admin_1796787645

# Verify scoped users exist with new passwords
docker exec agent_runner_rabbitmq rabbitmqctl list_users name tags vhost

# Check for authentication failures in logs
docker logs agent_runner_rabbitmq | grep -i "authentication"
```

### Service Health Checks:

```bash
# Check all containers are healthy
docker-compose ps

# Verify RabbitMQ queues still exist (routing not broken)
docker exec agent_runner_rabbitmq rabbitmqctl list_queues name messages consumers
```

---

## REFERENCES

### Related Documentation:
- `documentation/AgentOnboardingScript.md` - Section: Security Concerns
- `memory/ADR_DESIGN/ADR-017_credential_migration_strategy.md` - Scoped users migration  
- `src/protocols/personality/agencyos_operators.md` - @sentinel-vanguard persona

### ADR Context:
**ADR-015 Mandatory Ruleset (Fail-Closed Security):**
> "All agents must use scoped credentials. Admin user is deprecated for production."

**Status:** This rotation implements ADR-015 fail-closed security principle.

---

## SECURITY NOTES

### What Was Exposed:
1. RabbitMQ default admin password (`testing123`) - in chat sessions
2. All 4 scoped user passwords (`[REDACTED-T0-hex]`) - in chat sessions

### What Attacker Could Do:
- Access RabbitMQ queues as `isig_admin` (admin)
- Impersonate any of the 4 scoped users (`pi.gemma`, `hobo.omni`, etc.)
- Potentially access linked services if credentials shared between systems

### Why Rotation Was Critical:
1. Chat history is not secure - Anyone with access could see these passwords
2. Multiple sessions captured them - Increased window of opportunity  
3. Production deployment pending - Must rotate before going live

---

## COMPLETION CHECKLIST

- [x] New credentials generated (see above)
- [ ] Review credentials with security team
- [ ] Update `docker-compose.yml` with new credentials
- [ ] Restart services with new credentials
- [ ] Verify all services connect successfully
- [ ] Delete/rotate old credentials in secure manner
- [ ] Update any application configs that used old creds

---

**Generated by:** @sentinel-vanguard (Primary Operator)  
**Timestamp:** 2026-12-08T19:40:45Z  
**Next Rotation Recommended:** 90 days or after next major deployment
