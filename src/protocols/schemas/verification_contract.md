# Canonical Verification Contract
# WQ-092 — Deterministic Admissibility

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/admissibility/admissibility_gate.py, runtime/admissibility/admissibility_closure.py

---

## Purpose

Define the canonical verification contract such that identical inputs produce
identical admissibility outcomes across all implementations and hosts.

No implicit evaluation logic. No implementation-specific behavior.
Verification is pure: no side effects.

---

## 1. Verification Input Schema

```
VerificationInput:
  candidate_state:
    turn_class:              string   # mediated turn class for this turn
    resolved_provider:       string   # provider resolved for dispatch
    signal_ctx:              SignalContext | null
      pipeline_applied:      bool
      dominant_signal:       string | null
      clarification_needed:  bool

  canonical_state_snapshot:            # immutable snapshot at evaluation time
    command_mode_active:     bool
    dispatch_cleared:        bool
    pending_attestation:     string | null
    last_admissibility_result:
      admissible:            bool
      reason:                string
    prior_signal:            string | null
    active_experiment:       any | null
    last_continuation_verdict: any | null

  authority_context:
    actor_id:                string
    role:                    string
    capability_set:          string[]
    timestamp_t:             ISO8601 string  # evaluation timestamp, immutable

  artifact_set:
    dispatch_token_present:  bool
    attestation_token_present: bool

  timestamp_t:               ISO8601 string  # matches authority_context.timestamp_t
```

---

## 2. Verification Output Schema

```
VerificationOutput:
  admissible:        bool
  failure_reasons:   FailureReason[]   # empty when admissible=true
  evaluated_checks:  CheckResult[]     # all checks run, pass or fail

FailureReason:
  check_id:    string   # stable identifier for the check
  reason:      string   # human-readable, explicit

CheckResult:
  check_id:    string
  passed:      bool
  reason:      string
```

---

## 3. Evaluation Ordering

Checks run in this fixed sequence. Evaluation stops at first failure (fail-fast).

```
1. pre_routing_check
   condition: candidate_state.canonical_state_snapshot.command_mode_active == true
   failure:   admissible=false, reason="authority_violation — re-entrant route() call during active command execution"

2. pipeline_bypass_check
   condition: candidate_state.signal_ctx != null
              AND candidate_state.signal_ctx.pipeline_applied == true
              AND candidate_state.signal_ctx.dominant_signal == null
              AND candidate_state.signal_ctx.clarification_needed == false
   failure:   admissible=false, reason="pipeline_bypass — signal pipeline applied but produced no dominant signal and clarification_needed=False"

3. state_transition_check
   condition: canonical_state_snapshot.last_admissibility_result == null
              OR canonical_state_snapshot.last_admissibility_result.admissible == false
   failure:   admissible=false, reason="state_transition — mutation attempted in inadmissible context"

4. influence_path_check
   condition: canonical_state_snapshot.dispatch_cleared == true
              OR canonical_state_snapshot.pending_attestation != null
              (evaluated only on gate block paths)
   failure:   admissible=false, reason="influence_path — stale clearance or attestation token present at block"

5. temporal_composition_check
   condition: canonical_state_snapshot.dispatch_cleared == true
              OR canonical_state_snapshot.pending_attestation != null
              (evaluated at multi-step flow transition boundaries)
   failure:   admissible=false, reason="temporal_composition — unconsumed dispatch or attestation token at flow boundary"

6. post_execution_check
   condition: canonical_state_snapshot.dispatch_cleared == true
              OR canonical_state_snapshot.pending_attestation != null
              (evaluated after _dispatch() returns)
   failure:   admissible=false, reason="post_execution — clearance or attestation not consumed after dispatch"
```

All checks not reached due to fail-fast must still appear in `evaluated_checks`
with `passed: null` and `reason: "not_evaluated — prior check failed"`.

---

## 4. Failure Semantics

- Verification fails closed: any evaluation exception produces `admissible=false`.
- Failure reasons are typed by `check_id` — never free-form only.
- Multiple failures are not possible in a single evaluation (fail-fast ordering).
- A failure reason must be explicit, not inferred.
- Stale tokens (dispatch_cleared, pending_attestation) found on failure paths
  must be zeroed by the caller after verification returns — verification itself
  does not mutate state.

---

## 5. Criteria Satisfaction Schema

```
CriteriaSatisfaction:
  check_id:             string
  criteria_met:         bool
  evidence:             string        # what was observed
  expected:             string        # what was required
  deviation:            string | null # null when criteria_met=true
```

One CriteriaSatisfaction entry per evaluated check. Included in VerificationOutput
for audit and QA parity testing.

---

## Constraints

- Identical VerificationInput must produce identical VerificationOutput.
- No check may read state outside VerificationInput.
- No check may mutate state.
- Evaluation order is fixed — do not reorder.
- fail-fast is required — do not accumulate multiple failures.
- All checks must appear in evaluated_checks regardless of reach.

---

## Authority

This document is the canonical definition for WQ-092.
Engineering must implement against this contract only.
QA must validate against this contract only.
Do not derive from implementation source.
