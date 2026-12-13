# State Transition Model
# WQ-098 — Complete state transition model with triggers and actors

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/host_router.py, runtime/router/app_state.py,
            runtime/admissibility/admissibility_gate.py

---

## Purpose

Fully specify all state transitions — trigger conditions, responsible actors,
required artifacts per transition, and validation rules — so no invalid
transitions are possible. No implicit transitions. No actor ambiguity.

---

## State Fields (forward-affecting)

Fields governed by this model:
- command_mode_active
- dispatch_cleared
- pending_attestation
- last_admissibility_result
- prior_signal
- active_experiment
- last_continuation_verdict
- attestation_sequence_counter
- last_consumed_attestation_sequence
- turn_number

---

## Transition Definitions

### T-001 — turn_number increment
```
trigger:          route() called
actor:            HostRouter.route()
from_state:       turn_number = N
to_state:         turn_number = N+1
required_artifacts: raw_input (non-empty string)
validation_rule:  turn_number must be strictly greater after transition;
                  never decremented; never reset within a session
```

### T-002 — pre-routing gate evaluation
```
trigger:          route() called, after T-001
actor:            AdmissibilityGate.evaluate_pre_routing()
from_state:       last_admissibility_result = any
to_state:         last_admissibility_result = pre_routing verdict
required_artifacts: app_state snapshot
validation_rule:  must run unconditionally on every route() call;
                  result stored before any routing decision is made
```

### T-003 — command_mode_active set
```
trigger:          _route_command() entered after pre-routing gate passes
actor:            HostRouter._route_command() (line 369)
from_state:       command_mode_active = False
to_state:         command_mode_active = True
required_artifacts: pre_routing gate pass (last_admissibility_result.admissible=True)
validation_rule:  must not be set if gate blocked;
                  re-entrant route() while True → T-002 blocks with authority_violation
```

### T-004 — commit boundary gate evaluation (command path)
```
trigger:          _route_command() reaching dispatch decision point
actor:            AdmissibilityGate.evaluate_commit_boundary()
from_state:       last_admissibility_result = pre_routing verdict
to_state:         last_admissibility_result = commit boundary verdict
required_artifacts: turn_class, resolved_provider, signal_ctx, app_state snapshot
validation_rule:  must run unconditionally before any dispatch or attestation
```

### T-005 — pending_attestation set
```
trigger:          commit boundary gate passes on command or conversation path
actor:            HostRouter._route_command() / _route_conversation() (lines 650, 794, 1416)
from_state:       pending_attestation = None
to_state:         pending_attestation = AttestationPayload(dispatch_sequence=N)
required_artifacts: commit boundary gate pass; attestation_sequence_counter incremented
validation_rule:  dispatch_sequence must be > last_consumed_attestation_sequence;
                  must not be set if gate blocked
```

### T-006 — dispatch_cleared set
```
trigger:          pending_attestation set (T-005 complete)
actor:            HostRouter (lines 658, 802, 1424)
from_state:       dispatch_cleared = False
to_state:         dispatch_cleared = True
required_artifacts: pending_attestation non-None
validation_rule:  must not be set without a valid pending_attestation;
                  consumed by _dispatch() in T-008
```

### T-007 — _dispatch() entry validation
```
trigger:          _dispatch() called
actor:            HostRouter._dispatch() (line 1463)
from_state:       dispatch_cleared = True, pending_attestation non-None
to_state:         (validation pass proceeds to T-008/T-009)
required_artifacts: dispatch_cleared=True, pending_attestation with valid sequence
validation_rule:  if dispatch_cleared=False → block; if attestation invalid → block;
                  if sequence not > last_consumed → block (replay prevention)
```

### T-008 — dispatch_cleared consumed
```
trigger:          _dispatch() first valid execution step
actor:            HostRouter._dispatch() (line 1496)
from_state:       dispatch_cleared = True
to_state:         dispatch_cleared = False
required_artifacts: T-007 validation passed
validation_rule:  one-shot — consumed exactly once per dispatch; never re-set
                  within same dispatch call
```

### T-009 — pending_attestation consumed
```
trigger:          _dispatch() completes (all paths — pass and failure)
actor:            HostRouter._dispatch() (lines 1522–1547)
from_state:       pending_attestation non-None
to_state:         pending_attestation = None
required_artifacts: dispatch reached attestation validation block
validation_rule:  must be None after every _dispatch() return;
                  non-None after return = post_execution closure violation (WQ-070)
```

### T-010 — command_mode_active released
```
trigger:          _route_command() exits (normal or exception)
actor:            HostRouter._route_command() finally block (line 413)
from_state:       command_mode_active = True
to_state:         command_mode_active = False
required_artifacts: T-003 must have occurred in same call frame
validation_rule:  must occur in finally block — unconditional release;
                  must not remain True after route() returns
```

### T-011 — prior_signal updated
```
trigger:          conversation dispatch succeeds with dominant_signal
actor:            HostRouter._route_conversation() (line 1116)
from_state:       prior_signal = any
to_state:         prior_signal = signal_ctx.dominant_signal
required_artifacts: commit boundary gate pass; dispatch success; dominant_signal non-None
validation_rule:  only updated on successful dispatch; not updated on gate block
```

### T-012 — active_experiment set/cleared
```
trigger:          experiment initiation or continuation resolution
actor:            HostRouter._route_conversation() (lines 1167, 1183, 1222, 1242)
from_state:       active_experiment = any
to_state:         active_experiment = _ExperimentRecord | None
required_artifacts: commit boundary gate pass; temporal composition closure check
validation_rule:  may only be set/cleared after T-004 passes and closure guard passes
```

### T-013 — last_continuation_verdict updated
```
trigger:          continuation validation completes
actor:            HostRouter._route_conversation() (lines 1152, 1242)
from_state:       last_continuation_verdict = any
to_state:         last_continuation_verdict = verdict | None
required_artifacts: commit boundary gate pass; active_experiment non-None at evaluation
validation_rule:  only updated within gate-cleared path
```

---

## Invalid Transition Rules

The following transitions must never occur:

| Forbidden Transition | Reason |
|----------------------|--------|
| command_mode_active=True → True (without False in between) | Re-entrancy violation |
| dispatch_cleared=True without pending_attestation | Clearance without attestation |
| pending_attestation set without gate pass | Unauthenticated attestation |
| prior_signal updated on gate block | Inadmissible state mutation |
| active_experiment set without closure check | Temporal composition violation |
| dispatch_cleared=True after _dispatch() returns | Unconsumed clearance token |

---

## Constraints

- No implicit transitions — every transition has a defined trigger and actor.
- No actor ambiguity — each transition has exactly one responsible actor.
- No invalid transitions — forbidden table enforced at runtime.
- If violated → invalid state flow; admissibility non-determinism.

---

## Authority

This document is the canonical definition for WQ-098.
Engineering must implement validation rules per transition.
QA must validate: no forbidden transitions occur in test corpus; all T-001
through T-013 fire in correct sequence under normal and failure scenarios.
