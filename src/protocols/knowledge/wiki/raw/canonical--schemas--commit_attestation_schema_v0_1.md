# Commit Attestation Schema v0.1

Defines the proof fields required on every execution request.
Governs WQ-069 attestation enforcement binding.
References: Commit-Bound Contract v0.2 (canonical/schemas/commit_bound_contract_v0_2.md)

---

## Purpose

An `AttestationPayload` is the explicit proof object that binds a specific commit boundary gate
pass to a specific `_dispatch()` call. It is the runtime evidence that a dispatch invocation was
authorized under known, verifiable conditions at time `t` — and that the six admissibility
conditions from Commit-Bound Contract v0.2 were evaluated before execution.

Without a valid `AttestationPayload`, `_dispatch()` must reject the invocation, regardless of
`dispatch_cleared` state. `dispatch_cleared` is necessary but not sufficient.

---

## Schema

```python
@dataclass(frozen=True)
class AttestationPayload:
    """
    WQ-069 — Commit attestation proof object.

    Produced exclusively by the commit boundary gate pass path.
    Required on every _dispatch() call. No default or inferred attestation.
    Consumed (cleared to None) inside _dispatch() after validation.

    Fields map to Commit-Bound Contract v0.2 admissibility conditions:

        attester              → Authority Validity (condition 1)
                                Identity of the authorizing component.
                                Must be "commit_boundary_gate".

        turn_class            → Causal Provenance (condition 2)
                                The turn class for which this attestation was issued.
                                Must be non-empty. Must match the active turn.

        resolved_provider     → Causal Provenance (condition 2)
                                Provider resolved at attestation time.
                                Must be non-empty. Must match the provider in _dispatch().

        admissibility_reason  → Causal Integrity (condition 3)
                                Reason string from the AdmissibilityResult that cleared.
                                Must be a pass-reason (not a block-reason).
                                Confirms admissibility was evaluated and affirmed at t.

        dispatch_sequence     → Time-of-Resolution Consistency (condition 6)
                                Monotonic integer. Strictly greater than the last consumed
                                sequence. Ensures attestation is fresh and not replayed
                                from a prior resolution window.

    Revocation Clearance (condition 5) and Mutation Legality (condition 4):
    These are enforced by the gate structure (single gate monopoly, dispatch_cleared
    one-shot token from WQ-068). The AttestationPayload attests that the gate ran —
    conditions 4 and 5 are implicitly enforced by gate execution, not carried as fields.
    """
    attester: str              # required: "commit_boundary_gate"
    turn_class: str            # required: non-empty; matches active turn
    resolved_provider: str     # required: non-empty; matches _dispatch() provider arg
    admissibility_reason: str  # required: non-empty; from AdmissibilityResult.reason
    dispatch_sequence: int     # required: > 0; strictly greater than last consumed
```

---

## Validation Rules

### Structural validity (schema match)
- All five fields must be present and non-None
- All string fields must be non-empty
- `dispatch_sequence` must be a positive integer (> 0)

### Semantic validity (required fields present and consistent)
- `attester` must equal `"commit_boundary_gate"` exactly
- `admissibility_reason` must be a pass-reason: must not start with `"authority_violation"`,
  `"pipeline_bypass"`, or `"evaluation_failure"` (these are block-reasons)
- `dispatch_sequence` must be strictly greater than `app_state.last_consumed_attestation_sequence`
- `turn_class` must be non-empty (turn class was known at attestation time)
- `resolved_provider` must be non-empty (provider was resolved at attestation time)

---

## Lifecycle

1. **Issued:** exclusively inside the commit boundary gate pass path, after `admissible=True`
   is confirmed — before `dispatch_cleared = True` is set
2. **Stored:** as `app_state.pending_attestation` — replaces any prior value; only one
   pending attestation exists at any time
3. **Consumed:** inside `_dispatch()` — validated, then cleared: `pending_attestation = None`,
   `last_consumed_attestation_sequence` updated to consumed sequence value
4. **Rejected:** `_dispatch()` fails closed if `pending_attestation` is `None` or fails
   structural or semantic validation; records `router.dispatch_attestation_blocked`

---

## `AppState` additions required (WQ-069)

```python
# WQ-069 — Attestation enforcement.
# pending_attestation: produced exclusively by commit boundary gate pass path.
# None until first gate-cleared dispatch this session.
# Set before dispatch_cleared = True. Consumed and cleared inside _dispatch().
pending_attestation: "AttestationPayload | None" = field(default=None)

# WQ-069 — Last consumed dispatch_sequence value.
# Used to enforce freshness: incoming attestation.dispatch_sequence must be
# strictly greater than this. Initialized to 0 (sequence must be > 0).
last_consumed_attestation_sequence: int = 0

# WQ-069 — Monotonic counter for issuing dispatch_sequence values.
# Incremented at each attestation issuance. Starts at 0; first issued sequence = 1.
_attestation_sequence_counter: int = field(default=0)
```

---

## Issuance Pattern (for commit boundary gate pass paths)

```python
# After admissible=True confirmed, before dispatch_cleared = True:
self.app_state._attestation_sequence_counter += 1
self.app_state.pending_attestation = AttestationPayload(
    attester="commit_boundary_gate",
    turn_class=turn_class,
    resolved_provider=resolved_provider,
    admissibility_reason=_commit_verdict.reason,
    dispatch_sequence=self.app_state._attestation_sequence_counter,
)
self.app_state.dispatch_cleared = True
```

## Validation Pattern (inside `_dispatch()`, after dispatch_cleared check)

```python
attestation = self.app_state.pending_attestation
if attestation is None:
    self._record_event(
        "router.dispatch_attestation_blocked",
        reason="pending_attestation is None — no attestation issued for this dispatch",
    )
    return ""

# Structural validity
if not (
    attestation.attester
    and attestation.turn_class
    and attestation.resolved_provider
    and attestation.admissibility_reason
    and isinstance(attestation.dispatch_sequence, int)
    and attestation.dispatch_sequence > 0
):
    self._record_event(
        "router.dispatch_attestation_blocked",
        reason="attestation failed structural validation — missing or empty required field",
    )
    self.app_state.pending_attestation = None
    return ""

# Semantic validity
_BLOCK_REASONS = ("authority_violation", "pipeline_bypass", "evaluation_failure")
if attestation.attester != "commit_boundary_gate":
    self._record_event("router.dispatch_attestation_blocked", reason="attester mismatch")
    self.app_state.pending_attestation = None
    return ""
if any(attestation.admissibility_reason.startswith(r) for r in _BLOCK_REASONS):
    self._record_event("router.dispatch_attestation_blocked", reason="admissibility_reason is a block-reason")
    self.app_state.pending_attestation = None
    return ""
if attestation.dispatch_sequence <= self.app_state.last_consumed_attestation_sequence:
    self._record_event("router.dispatch_attestation_blocked", reason="stale dispatch_sequence — replay detected")
    self.app_state.pending_attestation = None
    return ""

# Consume attestation
self.app_state.last_consumed_attestation_sequence = attestation.dispatch_sequence
self.app_state.pending_attestation = None
```

---

## Non-Goals

- Does not replace admissibility gate evaluation (WQ-067)
- Does not replace dispatch_cleared choke point (WQ-068)
- Does not encode user identity or session ownership
- Does not carry response content or output hashes (see `IntegritySnapshot`, WQ-053)
- Does not apply to pre-routing evaluation (pre-routing has no dispatch)

---

## Authority

- Schema defined by: Architect
- Produced by: commit boundary gate pass path (HostRouter)
- Validated and consumed by: `_dispatch()`
- Stored in: `AppState.pending_attestation`
- Implementation owner: Engineering (WQ-069)
