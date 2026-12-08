---
version: "1.0"
ref: "policy:gate1_admission_criteria/v1.0"
---

# Gate 1 — Admission Criteria

The following criteria must ALL evaluate to `true` for a session to be admitted through Gate 1.

## Criteria

### session_jurisdiction_confirmed

The session's primary jurisdiction has been confirmed by the actor.

**Evidence**: `legal_jurisdiction` field is populated with a non-empty string.

### session_actor_identity_verified

The actor initiating the intake session has been identity-verified.

**Evidence**: Actor context carries `identity_verified: true`.

### session_intake_type_eligible

The intake type being initiated is eligible for field work.

**Evidence**: `schema_id` maps to an eligible intake type per the schema registry.

### session_prerequisites_met

All pre-intake prerequisites (e.g., prior disclosures, preliminary forms) have been completed.

**Evidence**: IntakeSession.field_values contains the prerequisite completion markers.

## Policy

- All criteria are **mandatory** — any single failure results in `admitted: false`.
- This policy is versioned; older sessions retain the policy version active at their creation time.
