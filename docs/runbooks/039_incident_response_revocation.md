# Incident Response Runbook: Compromise and Token Revocation
**Per ADR-039: IncidentResponseRevocation**

## Overview

This runbook implements the incident response workflow for responding to compromised credentials and tokens. It provides a structured process for detection, containment, escalation, and post-incident review, integrated with ADR-020's Single-Use Token Engine revocation capability.

---

## Architecture Context

### Core Components
| Component | Function | Revocation Method |
|-----------|----------|-------------------|
| **Single-Use Token Engine** (`src/auth/token_engine.py`) | Generates, validates, revokes tokens | `revoke_token(token_id)` → sets status to `REVOKED` |
| **IntakeGatewayService** (`api/services/intake_gateway.py`) | Exposes revocation endpoint | `POST /v1/authorization/revoke` |
| **Audit Event System** (`src/core/audit_events.py`) | Logs all security actions | `EMERGENCY_REVOKED` status in audit trail |
| **Actor Registry** (`src/data/models/actor.py`) | Tracks actor credentials and status | Deactivation via token revocation |

---

## Emergency Revoke Workflow

### When to Use This Runbook

Trigger this workflow when you detect a compromised credential or token:

- **Credential Compromise**: Actor account accessed by unauthorized party
- **Token Misuse**: Token used outside of expected scope/timeframe
- **Data Breach Indicators**: Sensitive data exposed unexpectedly
- **Malware Detection**: Malicious behavior attributed to actor/token

### Step-by-Step Procedure

#### Step 1: Verify Compromise (Detection)
**Goal:** Confirm the compromise is real before taking action.

```bash
# Check for anomalous token activity
python scripts/verify_compromise.py --actor-id <ACTOR_ID> --evidence-file <EVIDENCE_PATH>

# Review recent audit events
python -m src.core.audit_event_monitor --actor-id <ACTOR_ID> --status-filter EMERGENCY_REVOKED
```

**Evidence to Collect:**
- Access logs showing unauthorized activity
- Token timestamps outside normal usage window
- Geolocation anomalies (IP, device mismatch)
- Data access patterns inconsistent with actor role

**Decision Point:** If evidence is ambiguous, escalate to Step 2 before revoking.

#### Step 2: Assess Impact Scope
**Goal:** Determine what needs to be revoked.

```python
# Query all active tokens for the compromised actor
from src.data.models.token import Token

tokens = Token.query(
    actor_id="<ACTOR_ID>",
    status=TokenStatus.ACTIVE,
    revocation_reason=RevokeReason.NEUTRAL  # Only neutral (not already revoked) tokens
)

print(f"Compromised actor has {len(tokens)} active tokens")
for token in tokens:
    print(f"  - Token {token.id}: issued {token.issued_at}, expires {token.expires_at}")
```

**Scope Assessment:**
- **Single Token**: Only one token compromised → revoke specific token ID
- **Multiple Tokens**: Multiple tokens active → revoke all tokens for the actor
- **All Credentials**: Actor account fully compromised → revoke + deactivate account

#### Step 3: Execute Emergency Revocation
**Goal:** Immediately contain the compromise.

**Option A: Programmatic Revocation (Recommended)**
```bash
# CLI tool for emergency revocation
python scripts/revoke_compromised_tokens.py --actor-id <ACTOR_ID> --reason EMERGENCY_REVOKED --evidence <PATH>

# Or revoke specific token
python scripts/revoke_compromised_tokens.py --token-id <TOKEN_ID> --reason EMERGENCY_REVOKED
```

**Option B: API Revocation (If CLI unavailable)**
```bash
curl -X POST "http://localhost:8080/v1/authorization/revoke" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <ADMIN_TOKEN>" \
  -d '{
    "token_id": "<TOKEN_ID>",
    "reason": "EMERGENCY_REVOKED",
    "evidence_file": "/path/to/evidence.json"
  }'
```

**Option C: Database Direct Revocation (Last Resort)**
```bash
# WARNING: Use only if API unavailable. Document this bypass decision.
python scripts/emergency_db_revoke.py --actor-id <ACTOR_ID> --reason EMERGENCY_REVOKED
```

#### Step 4: Verify Revocation Success
**Goal:** Confirm the revocation took effect.

```bash
# Check token status changed to REVOKED
python scripts/verify_revocation.py --token-id <TOKEN_ID>

# Expected output:
# Token ID: abc-123...
# Status:   REVOKED (was: ACTIVE)
# Revoked At: 2026-12-25T14:30:00Z
```

---

## Incident Escalation Procedure

### Escalation Matrix

| Severity | Detection | Response SLA | Escalation Path | Contact |
|----------|-----------|--------------|-----------------|---------|
| **CRITICAL** (Active data exfiltration, ransomware) | Real-time detection | < 5 minutes | Runbook Owner → Security Lead → CTO | oncall@agencyos.internal, +1-XXX-XXX-XXXX |
| **HIGH** (Compromised actor account) | Automated alert | < 30 minutes | On-Call Engineer → Security Lead | #ops-slack-channel, oncall@agencyos.internal |
| **MEDIUM** (Suspicious token activity) | Periodic scan | < 4 hours | On-Call Engineer | #ops-slack-channel |
| **LOW** (Minor anomalies) | Scheduled review | < 24 hours | Security Lead | security@agencyos.internal |

### Escalation Protocol

#### Level 1: Initial Response (On-Call Engineer)
```markdown
1. Acknowledge incident ticket with timestamp
2. Perform Step 1 (Verification) and Step 2 (Scope Assessment)
3. Notify Security Lead via Slack/phone
4. If CRITICAL: Execute Step 3 immediately, skip further review
5. Document all actions taken
```

#### Level 2: Investigation (Security Lead)
```markdown
1. Review evidence provided by Level 1
2. Consult with Legal (if data breach confirmed)
3. Decide on additional containment measures
4. Escalate to Level 3 if beyond revocation scope
5. Initiate communication plan (Step 5 below)
```

#### Level 3: Executive Response (CTO/Security Director)
```markdown
1. Receive escalated incident summary
2. Approve broader containment actions (account deactivation, system isolation)
3. Authorize external expert engagement if needed
4. Coordinate with legal and PR teams
5. Trigger regulatory notification if required
```

### Escalation Communication Template

```markdown
## INCIDENT NOTIFICATION

**Incident ID:** INC-YYYYMMDD-XXX
**Severity:** [CRITICAL/HIGH/MEDIUM/LOW]
**Detected At:** YYYY-MM-DD HH:MM:Z
**Reporter:** [Name, Role]

### Incident Summary
[Brief description of detected compromise]

### Affected Assets
- Actor IDs: [...]
- Token IDs: [...]
- Systems/Data: [...]

### Containment Actions Taken
- [ ] Emergency token revocation executed
- [ ] Account access frozen
- [ ] Affected systems isolated

### Evidence File
/path/to/evidence.zip

### Escalation Required?
[YES/NO] - Reason: [brief explanation]

### Next Steps
[List immediate actions needed]
```

---

## Post-Incident Review

### Timing
Conduct review within **5 business days** of incident closure.

### Review Participants
- On-Call Engineer (primary responder)
- Security Lead
- Legal Counsel (if applicable)
- Relevant System Owners
- [Optional: External Incident Response Expert]

### Review Agenda Template

```markdown
# Post-Incident Review: [Incident Name/ID]

## 1. Timeline Reconstruction
[Create chronological timeline from detection to resolution]

## 2. Root Cause Analysis
### What happened?
[Technical explanation of the compromise]

### Why did it happen?
- Control gaps: [...]
- Process failures: [...]
- Technical vulnerabilities: [...]

## 3. Response Effectiveness Evaluation
| Metric | Target | Actual | Status |
|--------|--------|--------|--------|
| Detection Time | < 15 min | X min | PASS/FAIL |
| Containment Time | < 10 min | X min | PASS/FAIL |
| Communication Clarity | N/A | Review notes | REVIEW |

## 4. Lessons Learned
### What went well?
[...]

### What could improve?
[...]

## 5. Action Items
| ID | Action | Owner | Due Date | Priority |
|----|--------|-------|----------|----------|
| AIR-001 | [...] | [...] | YYYY-MM-DD | P1/P2 |

## 6. Process Updates Required
[List specific ADR/process changes needed]

## Appendix
- Evidence files
- Communication logs
- Timeline diagram
```

### Review Output Deliverables

1. **Post-Incident Report** (Markdown document)
2. **Updated Runbook** (If procedures need revision)
3. **Action Items Ticket** (Jira/Linear issues created)
4. **Evidence Package** (Archived with incident record)

---

## Integration Points

### ADR-020: Single-Use Token Engine
This runbook relies on ADR-020's `revoke_token()` method which:
- Marks token status as `REVOKED` in the database
- Invalidates token in subsequent validation attempts
- Creates audit trail with `EMERGENCY_REVOKED` status
- Preserves revocation history for forensic analysis

### ADR-025: CSMM Compliance Engine
Revocation events must be logged as compliance violations:
```yaml
violation_type: EMERGENCY_REVOCATION
severity: MEDIUM  # or HIGH/CRITICAL based on context
rule_ref: CSMM-RULE-REV-001  # Token Revocation Response Rule
related_events: [audit_event_ids...]
remediation_status: REMEDIATED
```

### ADR-026: Human Approval Gate
For non-emergency revocations, require approval workflow:
```python
# In revoke_compromised_tokens.py
if is_emergency_scenario(evidence):
    # Bypass approval - execute immediately
    execute_revocation()
else:
    # Trigger approval gate
    submit_for_approval(
        actor_id=actor_id,
        tokens_to_revoke=[...],
        evidence=evidence_path,
        reason="EMERGENCY_REVOKED"
    )
```

### Audit Trail (ADR-036)
All revocation actions logged with:
```json
{
  "event_type": "EMERGENCY_REVOKED",
  "actor_id": "<ACTOR_ID>",
  "token_ids": ["<TOKEN_ID_1>", "<TOKEN_ID_2>"],
  "revoked_at": "2026-12-25T14:30:00Z",
  "initiated_by": "<OPERATOR_ID>",
  "evidence_file": "/path/to/evidence.json",
  "incident_id": "INC-YYYYMMDD-XXX"
}
```

---

## Quick Reference Commands

### Token Revocation Scripts
```bash
# List all tokens for an actor
python scripts/list_tokens.py --actor-id <ACTOR_ID>

# Revoke specific token
python scripts/revoke_compromised_tokens.py --token-id <TOKEN_ID> --reason EMERGENCY_REVOKED

# Revoke all tokens for an actor
python scripts/revoke_compromised_tokens.py --actor-id <ACTOR_ID> --reason EMERGENCY_REVOKED

# Verify revocation status
python scripts/verify_revocation.py --token-id <TOKEN_ID>

# Check recent emergency revocations
python scripts/audit_emergency_revocations.py --since "2026-12-25"
```

### Evidence Collection
```bash
# Capture audit trail for an actor
python scripts/export_actor_audit.py --actor-id <ACTOR_ID> > /evidence/actor_<ID>.json

# Capture authentication logs
journalctl --unit=auth-service.service | grep "<ACTOR_ID>" > /evidence/auth_logs.txt

# Export relevant DB records
python scripts/export_compromise_evidence.py --actor-id <ACTOR_ID>
```

### Verification Checklist
- [ ] Compromised tokens confirmed via evidence
- [ ] Revocation executed for all affected tokens
- [ ] Token status changed to REVOKED in database
- [ ] Audit events created with EMERGENCY_REVOKED status
- [ ] Actor account appropriately handled (reactivate/deactivate)
- [ ] Incident ticket created and documented
- [ ] Team notified of incident and actions taken

---

## Troubleshooting

### Revocation Fails
**Symptom:** Token remains ACTIVE after revocation attempt.

**Steps:**
1. Check if token ID is correct: `python scripts/list_tokens.py --actor-id <ACTOR_ID>`
2. Verify database connection: `python -c "from src.db.client import get_db; print(get_db())"`
3. Check for race conditions (other processes modifying token): `lsof | grep auth`
4. Attempt database-level revocation as last resort

### Evidence Collection Fails
**Symptom:** Unable to retrieve audit logs or evidence files.

**Steps:**
1. Verify audit service is running: `docker ps | grep audit_service`
2. Check audit log path exists: `ls -la /path/to/audit_logs`
3. Review file permissions: `stat /evidence/*.json`
4. Export via API if filesystem access blocked

---

## Related Documentation

- [ADR-020](./../adr/ADR-020_SingleUseTokenEngine.md): Single-Use Token Engine (revocation mechanism)
- [ADR-023](./../adr/ADR-023_CSMMSecurityGuardrails.md): CSMM Security Guardrails (compliance rules)
- [ADR-025](./../adr/ADR-025_CSMMComplianceEngine.md): CSMM Compliance Engine (violation logging)
- [Phase 3 Operations Runbook](./phase3_operations.md): Operational procedures
- [SIGNOFF_SECURITY.md](./../project_docs/SIGNOFF_SECURITY.md): Security implementation signoff

---

## Document History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | Dec 25, 2026 | default (ByteSlayer) | Initial runbook based on ADR-039 |

*Last Updated: 2026-12-25*
*Document Owner: AgencyOS Security Operations Team*
