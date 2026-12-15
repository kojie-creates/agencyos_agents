# 🔐 Authorization Engine Configuration Guide

**Created:** December 14, 2026  
**Document Version:** 1.0  
**Status:** Pending Human Approval (Section 3 of ADR-020)

---

## 📋 Overview

This guide walks you through configuring the three **human-involvement settings** required by the ADR-020 authorization engine:

1. **Approver Roster** — Who approves privileged operations
2. **Retention Values** — How long to keep audit and authorization logs
3. **Identity Provider (IdP) Config** — Which IdP issues credentials

These configurations are stored in `.env.authorization_engine` and loaded by `authorization_engine_entry.py`.

---

## 1️⃣ Approver Roster Configuration

### Purpose
Defines which users/roles can approve privileged operations that require human approval (when PDP returns `require_approval`).

### Current Settings:
```bash
APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com
APPROVAL_RISK_THRESHOLD=3
```

### What These Mean:
- **`APPROVERS`**: List of email addresses (or role names) authorized to approve decisions
- **`APPROVAL_RISK_THRESHOLD`**: Risk level (1-5) above which manual approval is required
  - Levels 1-2: Auto-approved by system
  - Level 3+: Requires human approver from the roster

### Recommended for Production:
```bash
# Primary approvers
APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com

# Add secondary approvers for redundancy
# APPROVERS=security.oncall@agencyos.com,compliance.officer@agencyos.com,security.manager@agencyos.com

# Risk threshold of 3 balances automation with oversight
APPROVAL_RISK_THRESHOLD=3
```

### Approval Workflow:
When a PDP decision requires approval (`require_approval`):
1. User submits privileged operation (e.g., write to customer data)
2. System routes request to `human_approval_gate.py`
3. Available approvers from roster receive notification
4. Approver reviews and approves/rejects
5. Decision logged in `authority_decisions` ledger

---

## 2️⃣ Retention Values (TTL per Ledger)

### Purpose
Configures how long data is retained in the two authorization ledgers before automatic deletion (per retention policy).

**Current Settings:**
```bash
# Authority decisions ledger (primary authorization logs)
RETENTION_AUTHORITY_DECISIONS_DAYS=2555    # 7 years (GDPR maximum for sensitive data)
RETENTION_AUTHORITY_DECISIONS_ANONYMIZE=true

# Audit events ledger (system logs, access patterns)
RETENTION_AUDIT_EVENTS_DAYS=365            # 1 year (standard audit log retention)
RETENTION_AUDIT_EVENTS_ANONYMIZE=false
```

### Compliance Requirements Reference:

| Ledger | Current Retention | Rationale |
|--------|-------------------|-----------|
| **authority_decisions** | 7 years (2555 days) | GDPR Art. 17 right to erasure after retention; sensitive auth data requires long-term audit trail |
| **audit_events** | 1 year (365 days) | Standard log rotation; security incident investigation window |
| **compliance_decisions** | 3 years (1095 days) | Regulatory compliance requirement for approval workflows |
| **token_logs** | 2 years (730 days) | Token issuance patterns, revocation history |

### Adjusting Retention Periods:

#### GDPR/CCPA Requirements:
- **GDPR**: Minimum 6-year retention for personal data that includes identifiers (Art. 17)
- **CCPA**: Data must be kept no longer than necessary; consent withdrawal triggers deletion
- **HIPAA**: Audit logs minimum 6 years (45 CFR 164.312(b))

#### Recommended Configuration:

```bash
# For EU data center (GDPR jurisdiction)
RETENTION_AUTHORITY_DECISIONS_DAYS=2190    # 7 years (2190 days = max GDPR for sensitive auth data)
RETENTION_AUDIT_EVENTS_DAYS=730             # 2 years (sufficient for incident response)

# For US-only (CCPA jurisdiction)
RETENTION_AUTHORITY_DECISIONS_DAYS=1826     # 5 years (CCPA typical audit retention)
RETENTION_AUDIT_EVENTS_DAYS=365             # 1 year (standard security logs)

# For HIPAA environment
RETENTION_AUTHORITY_DECISIONS_DAYS=2190     # 7 years minimum per HIPAA
RETENTION_AUDIT_EVENTS_DAYS=2190            # 7 years minimum per 45 CFR 164.312(b)(2)
```

### Anonymization Settings:
```bash
# When anonymize=true, PII fields are masked before deletion
# Examples: emails → "__MASKED__", names → "__ANONYMIZED__"
RETENTION_AUTHORITY_DECISIONS_ANONYMIZE=true
RETENTION_AUDIT_EVENTS_ANONYMIZE=false    # Keep full audit trail for security investigations
```

---

## 3️⃣ Identity Provider (IdP) Configuration

### Purpose
Configures which IdP issues JWT credentials and how they reconcile with the 5-minute token lifespan.

**Current Settings:**
```bash
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
IDP_API_KEY=your_supabase_auth_api_key_here
```

### IdP Provider Options:

| Provider | Use Case | Configuration Complexity |
|----------|----------|-------------------------|
| **supabase** | ✅ Recommended for most deployments; already integrated with auth tables | Low |
| **custom_jwt** | Custom JWKS endpoint; you control key rotation | Medium |
| **okta_aws_saml** | Enterprise SSO integration | High |

### Supabase Configuration (Recommended):

```bash
# Minimal Supabase setup
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
IDP_API_KEY=<your_supabase_auth_api_key>
```

### Custom JWT Setup:

```bash
# Custom IdP with JWKS endpoint
IDP_PROVIDER=custom_jwt
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://your-idp.com/.well-known/jwks.json
IDP_API_KEY=<your_idp_api_key>
```

### JWT Lifetime Reconciliation:

**The Math:**
- Token lifespan: 5 minutes (ADR-020 Mandate 4)
- Buffer period: 10 minutes (for token revocation propagation)
- **JWT must live longer than token + buffer**: JWT lifetime ≥ 15 minutes

**Current config satisfies this requirement:**
```bash
JWT_LIFETIME_MINUTES=15    # ✅ 15 min >= 5 min token + 10 min buffer
```

### IdP API Key Setup:

To generate a Supabase auth API key:
1. Go to your Supabase project dashboard
2. Navigate to **Authentication → API**
3. Copy the **anon/public key** (for JWT verification)
4. OR create a **service role key** (requires admin access)

```bash
# Example production config with proper secret management
export IDP_API_KEY=$(cat ~/.supabase/auth_api_key)
```

---

## 📊 Complete Configuration Examples

### Example 1: GDPR-compliant EU Deployment

```bash
# Approver roster (EU legal team)
APPROVERS=security.oncall@eu.agencyos.com,compliance.officer@eu.agencyos.com
APPROVAL_RISK_THRESHOLD=3

# Retention (GDPR 7-year max for sensitive auth data)
RETENTION_AUTHORITY_DECISIONS_DAYS=2190
RETENTION_AUTHORITY_DECISIONS_ANONYMIZE=true
RETENTION_AUDIT_EVENTS_DAYS=730
RETENTION_AUDIT_EVENTS_ANONYMIZE=false

# IdP (Supabase EU region)
IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/eu/v1/credentials
IDP_API_KEY=<eu-region-auth-api-key>
```

### Example 2: CCPA-compliant US Deployment

```bash
APPROVERS=security.oncall@us.agencyos.com,compliance.officer@us.agencyos.com
APPROVAL_RISK_THRESHOLD=3

RETENTION_AUTHORITY_DECISIONS_DAYS=1826    # 5 years
RETENTION_AUDIT_EVENTS_DAYS=365            # 1 year

IDP_PROVIDER=supabase
JWT_LIFETIME_MINUTES=15
JWKS_ENDPOINT=https://auth.supabase.co/v1/credentials
```

### Example 3: Multi-Region Deployment

```bash
# Region-specific configuration via environment variable override
export REGION=eusouth

# Use region-specific retention rules
RETENTION_AUTHORITY_DECISIONS_DAYS=2190    # EU region
RETENTION_AUDIT_EVENTS_DAYS=730
IDP_API_KEY=<eu-region-auth-key>
```

---

## 🔧 Updating Configuration

### Step 1: Edit the Environment File

```bash
# Open the configuration file for editing
code .env.authorization_engine
```

### Step 2: Restart Authorization Engine

```bash
docker-compose restart authorization_engine
```

### Step 3: Verify Configuration Loaded

```bash
curl http://localhost:8087/health
# Should show authorization engine with new policies
```

---

## 📝 Validation Checklist

After updating configuration, verify:

- [ ] `.env.authorization_engine` has all three sections completed
- [ ] `authorization_engine` service is running
- [ ] Health endpoint returns `{\"status\":\"healthy\",...}`
- [ ] Retention policies registered in database (check via SQL)
- [ ] IdP credentials can be verified at JWKS endpoint

---

## 🚨 Common Issues & Solutions

### Issue: "Approver roster not configured"

**Symptom:** Engine exits with message about awaiting approver roster  
**Solution:** Ensure `APPROVERS` variable contains at least one valid email or role name.

```bash
# Fix: Add primary approver
APPROVERS=security.oncall@agencyos.com
```

### Issue: "JWT lifetime too short"

**Symptom:** Token revocation fails due to JWT expiration  
**Solution:** Set `JWT_LIFETIME_MINUTES>=15`

```bash
# Fix: Extend JWT lifetime
JWT_LIFETIME_MINUTES=30    # 30 minutes provides sufficient buffer
```

### Issue: "IdP API key invalid"

**Symptom:** Identity federation authentication fails  
**Solution:** Generate new Supabase auth API key from dashboard

---

## 📚 Related Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| ADR-020 Roadmap | `docs/reports/ADR-020_Review_and_Implementation_Roadmap.md` | Full implementation status |
| Authorization Engine Entry | `src/services/authorization_engine_entry.py` | Code that loads these configs |
| Human Approval Gate | `src/auth/human_approval_gate.py` | Approver roster logic |
| Retention Service | `src/auth/retention_service.py` | TTL purge logic |
| Identity Federation | `src/auth/identity_federation.py` | JWT verification logic |

---

## ✅ Sign-Off Required

These configurations represent a **human-involvement boundary** in ADR-020. Please review and sign off on:

1. [ ] Approver roster: `[security.oncall@agencyos.com, compliance.officer@agencyos.com]`
2. [ ] Retention periods: `7 years authority decisions`, `1 year audit events`
3. [ ] IdP choice: `Supabase Auth` with `15-minute JWT lifetime`

Once approved, the authorization engine can proceed autonomously within these boundaries.

**Sign-off Date:** ________________  
**Sign-off Authority:** ___________________
