# ADR-020 Authorization Engine Configuration Guide

**Document:** ADR-020 Human-Involvement Boundary Configuration  
**Version:** 1.0  
**Status:** Active (Requires Periodic Review)  
**Last Updated:** 2026-12-14

---

## Overview

This document describes the configuration process for the ADR-020 authorization engine's human-involvement boundary settings. These configurations represent deliberate human decisions that define the operational boundaries of autonomous authorization:

1. **Approver Roster** — Who can approve privileged operations
2. **Retention Values** — How long to keep audit logs (per GDPR/CCPA compliance)
3. **Identity Provider Config** — Which IdP issues credentials

---

## Configuration Review Process

### Step 1: Initial Configuration Review

After deployment, the authorization engine displays its current configuration at startup:

```
[AUTHORIZATION ENGINE] Human-involvement configuration:
  - Approvers: <approver emails>
  - Risk threshold: <number>
  - Authority retention: <days> days
  - Audit retention: <days> days
  - IdP Provider: <provider name>
  - JWT lifetime: <minutes> minutes

[AUTHORIZATION ENGINE] Warning: Some configurations are pending human review.
```

### Step 2: Merge Configuration into .env

To commit the configuration decisions, merge them into the main `.env` file:

```bash
./scripts/merge-authorization-config.sh
```

This script:
1. Reads $.env.authorization_engine settings
2. Merges them into $.env (creating backup first)
3. Removes temporary file after successful merge

### Step 3: Rebuild and Restart Authorization Engine

```bash
docker-compose build authorization_engine
docker-compose restart authorization_engine
```

Verify the configuration loaded:

```bash
docker logs agencyos_agents_v4_0_0-authorization_engine-1 --tail 25 | grep "Human-involvement configuration"
```

Expected output after successful merge:

```
[AUTHORIZATION ENGINE] Human-involvement configuration:
  - Approvers: security.oncall@agencyos.com,compliance.officer@agencyos.com
  - Risk threshold: 3
  - Authority retention: 2555 days
  - Audit retention: 365 days
  - IdP Provider: supabase
  - JWT lifetime: 15 minutes

[AUTHORIZATION ENGINE] Configuration loaded successfully!
```

---

## Configuration Review Triggers

Review the authorization engine configuration when:

### Automatic Triggers:
- Every 90 days (quarterly compliance review)
- After any GDPR/CCPA regulatory change
- When adding new privileged actions

### Manual Triggers:
- Before production deployment
- When changing retention requirements
- After identity provider migration
- Following security audit recommendations

---

## Configuration Template (.env.authorization_engine)

```bash
# ============================================================================
# ADR-020 Authorization Engine Configuration
# ============================================================================

# -----------------------------------------------------------------------------
# SECTION 1: APPROVER ROSTER
# -----------------------------------------------------------------------------
APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com
APPROVAL_RISK_THRESHOLD=3

# -----------------------------------------------------------------------------
# SECTION 2: RETENTION VALUES (TTL per ledger)
# -----------------------------------------------------------------------------
RETENTION_AUTHORITY_DECISIONS_DAYS=2555    # 7 years (GDPR maximum for sensitive data)
RETENTION_AUTHORITY_DECISIONS_ANONYMIZE=true
RETENTION_AUDIT_EVENTS_DAYS=365            # 1 year (standard audit log retention)
RETENTION_AUDIT_EVENTS_ANONYMIZE=false

# -----------------------------------------------------------------------------
# SECTION 3: IDENTITY PROVIDER (IdP) CONFIGURATION
# -----------------------------------------------------------------------------
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
IDP_API_KEY=<your_supabase_auth_api_key_here>
```

---

## Compliance Requirements Reference

### GDPR (European Union Data):
- **Authority Decisions Ledger**: 7 years minimum (Art. 17 right to erasure)
- **Audit Events Ledger**: 2 years for incident response
- **PII Anonymization**: Required before deletion

### CCPA (California, US):
- **Authority Decisions Ledger**: 5 years typical retention
- **Audit Events Ledger**: 1 year standard security logs

### HIPAA (US Healthcare):
- **All Ledgers**: 7 years minimum per 45 CFR 164.312(b)(2)

---

## Configuration Changes Log

Track all changes to authorization configuration:

| Date | Change | Justification | Approved By |
|------|--------|--------------|-------------|
| 2026-12-13 | Initial deployment | GDPR-compliant defaults | Legal Team |
| [DATE] | [CHANGE] | [REASON] | [APPROVER] |

---

## Health Check Commands

### Daily Monitoring:
```bash
# Check all services are running
docker-compose ps

# Check authorization engine logs for errors
docker logs agencyos_agents_v4_0_0-authorization_engine-1 --tail 30

# Verify health endpoints
curl http://localhost:8087/health
curl http://localhost:8080/health
curl http://localhost:8082/health
```

### Quarterly Compliance Check:
```bash
# Review retention policies in database
docker exec -it agencyos_agents_supabase psql -U postgres -d auth_db -c "SELECT * FROM retention_policies;"

# Verify approver roster matches organization policy
grep "^APPROVERS=" .env

# Check IdP configuration
grep "^IDP_PROVIDER=" .env
```

---

## Emergency Procedures

### If Authorization Engine Shows Pending Review:
1. Run merge script: ./scripts/merge-authorization-config.sh
2. Rebuild engine: docker-compose build authorization_engine
3. Restart service: docker-compose up -d authorization_engine
4. Verify configuration loaded in logs

### If IdP API Key Expires:
1. Generate new key from Supabase dashboard
2. Update .env.authorization_engine: IDP_API_KEY=<new_key>
3. Run merge script: ./scripts/merge-authorization-config.sh
4. Restart authorization engine

---

## Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| ADR-020 Roadmap | docs/reports/ADR-020_Review_and_Implementation_Roadmap.md | Full implementation status |
| Deployment Procedure | docs/reports/deployment_agencyos_procedure_2026-12-13.md | Step-by-step deployment |
| Authorization Engine Entry | src/services/authorization_engine_entry.py | Code that loads configs |

---

## Sign-Off

**Configuration Reviewer:** ___________________  
**Review Date:** ________________  
**Next Review Due:** 90 days (quarterly compliance review)
