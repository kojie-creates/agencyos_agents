# Authority Context Contract
# WQ-095 — Bind authority to identity and execution context

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/host_router.py (CommandContext, HostRouter.route())

---

## Purpose

Bind authority to identity and execution context on all candidate proposals.
Authority is enforced at verification time only.
No ambient authority. No role-only shortcuts.

---

## 1. authority_context Schema

```
authority_context:
  actor_id:        string        # stable identifier for the acting entity
                                 # (host adapter identity, e.g. "claude", "gpt", "grok")
  role:            string        # declared role at time of proposal
                                 # (one of: "host", "system", "user")
  capability_set:  string[]      # declared capabilities for this actor at this turn
                                 # (e.g. ["command_execution", "memory_write"])
  timestamp_t:     ISO8601       # immutable timestamp at which authority was bound
                                 # must match VerificationInput.timestamp_t
```

All four fields are required. No field may be null, empty, or defaulted silently.

---

## 2. Candidate Proposal Requirement

All candidate proposals must include a populated authority_context.

```
CandidateProposal:
  ...existing fields...
  authority_context: authority_context   # required — no proposal accepted without it
```

A proposal missing authority_context must be rejected at the admissibility gate
before any routing, dispatch, or state mutation occurs.

Rejection reason: `"missing_authority_context — candidate proposal lacks required authority binding"`

---

## 3. Authority Validation Rules (at verification step)

Evaluated in this fixed order at the commit boundary, after pre-routing passes:

```
1. presence_check
   condition: authority_context is null or any required field is missing/empty
   result:    reject — reason: "missing_authority_context"

2. actor_identity_check
   condition: authority_context.actor_id does not match the resolved host adapter identity
   result:    reject — reason: "actor_identity_mismatch — authority_context.actor_id
              does not match resolved host"

3. role_validity_check
   condition: authority_context.role not in ("host", "system", "user")
   result:    reject — reason: "invalid_role — authority_context.role is not a
              recognized role"

4. timestamp_consistency_check
   condition: authority_context.timestamp_t != VerificationInput.timestamp_t
   result:    reject — reason: "timestamp_mismatch — authority_context.timestamp_t
              does not match evaluation timestamp"

5. capability_scope_check
   condition: required capabilities for the proposed action are not declared
              in authority_context.capability_set
   result:    reject — reason: "insufficient_capability — required capability
              not in authority_context.capability_set"
```

All five checks must pass for authority to be considered valid.
Authority validation must not short-circuit on first pass — all five checks run.
Any failure produces an explicit rejection with a typed reason.

---

## 4. Revocation Behavior

Authority is bound at proposal time (timestamp_t). If authority is invalidated
mid-flight (e.g. host adapter changes, capability revoked during execution):

- The in-flight proposal is rejected at the next verification boundary it crosses.
- No rollback of already-admitted state mutations.
- Revocation does not retroactively invalidate prior admitted proposals.
- Revocation reason: `"authority_revoked — authority_context invalidated mid-flight"`

Revocation detection: Engineering must implement a revocation check at each
commit boundary evaluation, comparing current host adapter identity against
authority_context.actor_id.

---

## 5. Impersonation Prevention

```
Impersonation prevention rules:
  1. actor_id must be set by the host adapter layer only — never by user input.
  2. actor_id must not be derivable from or overridable by the raw_input field.
  3. role must not be settable to "system" by a "user"-origin proposal.
  4. capability_set must be derived from the adapter's declared capability
     registry — never from the proposal itself.
  5. timestamp_t must be set at proposal creation time by the runtime —
     never accepted from external input.
```

Any path that allows user-controlled input to set actor_id, role (to "system"),
capability_set, or timestamp_t is an impersonation violation and must be blocked.

---

## Constraints

- No ambient authority — authority_context required on every proposal.
- No role-only shortcuts — all five validation checks must run.
- Authority enforced at verification time only — not at routing time.
- Invalid authority results in rejection — no fallback, no default grant.
- If violated → authority drift; unverifiable execution context.

---

## Authority

This document is the canonical definition for WQ-095.
Engineering must implement against this contract only.
QA must validate: proposals without authority_context are rejected, all five
validation checks run, impersonation vectors are blocked.
Do not derive from implementation source.
