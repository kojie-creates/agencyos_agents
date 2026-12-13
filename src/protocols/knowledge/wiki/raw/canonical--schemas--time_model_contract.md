# Deterministic Time Model Contract
# WQ-096 — Define deterministic time model for admissibility

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/app_state.py, runtime/router/host_router.py

---

## Purpose

Ensure all admissibility evaluations occur at a deterministic time t against
an immutable state snapshot. No race-condition divergence. No partial state
visibility during evaluation.

---

## 1. canonical_state_snapshot Mechanism

A canonical_state_snapshot is an immutable copy of all forward-affecting
app_state fields captured at the moment evaluation begins. The snapshot must
be created before any evaluation check runs and must not be modified during
evaluation.

```
canonical_state_snapshot:
  captured_at:                   timestamp_t         # see Section 2
  turn_number:                   int                 # current turn at capture time
  command_mode_active:           bool
  dispatch_cleared:              bool
  pending_attestation:           AttestationPayload | null
  last_admissibility_result:
    admissible:                  bool
    reason:                      string
  prior_signal:                  string | null
  active_experiment:             any | null
  last_continuation_verdict:     any | null
  attestation_sequence_counter:  int
  last_consumed_attestation_sequence: int
```

Snapshot capture rules:
- Snapshot is created once per evaluation pass — not updated mid-evaluation.
- All checks in the evaluation sequence read from the snapshot, not from live app_state.
- Live app_state may be mutating on other paths; snapshot isolates evaluation from that.
- Snapshot is discarded after evaluation completes — not stored or reused.

---

## 2. timestamp_t Source and Consistency Rules

```
timestamp_t:
  source:       runtime monotonic counter (turn_number from app_state)
               + UTC wall clock at snapshot creation (datetime.now(timezone.utc))
  format:       ISO8601 with microsecond precision
  immutability: set once at snapshot creation; never updated during evaluation
  consistency:  timestamp_t in canonical_state_snapshot must match
                timestamp_t in authority_context (per WQ-095) and
                timestamp_t in VerificationInput (per WQ-092)
```

timestamp_t must not be derived from external input. It is set by the runtime
at the moment canonical_state_snapshot is captured.

No reliance on system clock drift: if wall clock is unavailable, fall back to
turn_number as the monotonic ordering source. Turn number is always available
and strictly increasing.

---

## 3. Evaluation Isolation Rules

During an evaluation pass:
- No forward-affecting mutation to app_state may occur.
- Evaluation reads from canonical_state_snapshot only.
- Gate checks (AdmissibilityGate) must not trigger side effects.
- If a mutation is attempted during evaluation, it is deferred until after
  the evaluation pass completes and a result is returned.

Enforcement: evaluation entry and exit must be explicit. Any code path that
mutates app_state must check that no evaluation is in progress before mutating.
A simple boolean flag `evaluation_in_progress: bool` on app_state serves this purpose.

---

## 4. Ordering Model for Concurrent Candidates

InnerLight is single-threaded per host adapter session. True concurrency is
not the primary risk. The ordering model addresses re-entrant and sequential
ordering risks:

```
ordering_rules:
  1. One evaluation pass per route() call — no concurrent evaluations within
     a session.
  2. Ordering is determined by turn_number — strictly monotonic, incremented
     at the start of each route() call before snapshot creation.
  3. A higher turn_number always post-dates a lower turn_number.
  4. dispatch_sequence (from AttestationPayload) enforces freshness:
     incoming sequence must be strictly greater than
     last_consumed_attestation_sequence. This prevents replay of stale
     candidates from earlier turns.
  5. If two candidates share the same turn_number (not possible in current
     architecture but must be defined): reject both — ambiguous ordering
     is inadmissible.
```

---

## Constraints

- No reliance on system clock drift — turn_number is the authoritative ordering source.
- No partial state visibility — all checks read from snapshot, not live state.
- No mid-evaluation mutation — evaluation_in_progress flag enforces isolation.
- If violated → non-deterministic admissibility outcomes.

---

## Authority

This document is the canonical definition for WQ-096.
Engineering must implement snapshot creation, evaluation isolation flag, and
ordering rules against this contract.
QA must validate: snapshot immutability during evaluation, timestamp_t
consistency across contracts, turn_number ordering enforced.
