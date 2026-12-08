# System-Wide Design Invariants
# Declared 2026-04-15 — applies to all tickets, contracts, and implementations

Authority: context/governance/
Relates to:
  context/governance/work_queue_item_schema.md (WQ-119)
  context/governance/consequence_ownership_contract.md (WQ-UNI-176)
  context/governance/role_identity_authority.md (WQ-UNI-179)

---

## Purpose

These invariants appear independently across 15+ tickets. Each ticket re-derives
them from first principles. This document declares them once so that all current
and future tickets inherit them by reference rather than re-derivation.

Any ticket, contract, or implementation that violates these invariants is
non-conformant regardless of its own stated constraints.

---

## Invariant 1: Null Is a Construction Failure

> **A required field that is null, empty, or unresolvable MUST cause a typed
> construction failure. No record, registration, or event may be created with
> a missing required field.**

- No silent defaults (e.g. "unknown", "system", "unspecified").
- No placeholder values that satisfy a type check but carry no authority.
- No deferred validation ("we'll check later").
- Failure is at construction time, not at read time or selection time.

Applies to: ControlViolationRecord, ExternalActionHold, work queue items,
exception registrations, role bindings, tenant records, metering events,
API responses, report fields, and any future governed record.

Referenced by: WQ-UNI-176, 177, 180, 183, 190, 192, 194, 204, 212, and others.

---

## Invariant 2: No Silent Defaults

> **When a value is absent, the system MUST fail, not fabricate. No code path
> may auto-fill a missing value with a default that appears valid.**

This is the corollary of Invariant 1 applied to code paths rather than records:

- No fallback chains that mask missing data.
- No "observation mode" or "soft warning" as a substitute for rejection.
- No grace periods or migration shims that accept invalid state temporarily.
- No auto-copy from a related field (e.g. submitter as consequence_owner).

The only valid responses to a missing required value are:
1. Typed construction failure (returned to caller).
2. Explicit human escalation (the absence itself is the event).

Referenced by: WQ-UNI-176, 177, 184, 190, 191, 194, 197, 204, and others.

---

## Invariant 3: Detection Failure Is Fail-Closed

> **When a detection, validation, or verification step cannot determine a
> result, the system MUST block the action, not permit it.**

- Injection detection fails to classify → block, not pass.
- PII classification is absent for a field → reject the record.
- Tier validation cannot verify token → block all operations.
- Audit-completeness check cannot confirm emission → block the action.
- Clock integrity check detects skew → fail-closed for time-sensitive ops.

The inverse (fail-open) is never acceptable for governance-plane operations.
Fail-open may be acceptable ONLY for non-governance diagnostic/telemetry
paths, and must be explicitly declared as such in the relevant contract.

Referenced by: WQ-UNI-184, 190, 191, 194, 198, 217, and others.

---

## Invariant 4: Every Mutation Is Audited

> **Any change to governed state — records, registries, configurations, role
> bindings, tier assignments, exception registrations — MUST emit an audit
> event to the ImmutableEventLog.**

- No silent writes.
- No "internal-only" mutations exempt from audit.
- No batch operations that produce a single summary event instead of
  per-mutation events.
- Audit events are signed (per WQ-UNI-191) and tenant-scoped (per WQ-UNI-216).

Referenced by: WQ-UNI-185, 191, 192, 216, 218, 220, and others.

---

## Invariant 5: No Parallel Resolution Logic

> **When multiple tickets or modules need to resolve the same concept (role
> identity, tenant identity, tier entitlement, jurisdiction), they MUST share
> a single resolver. No ticket may implement a parallel resolver.**

- Role resolution: single shared module per WQ-UNI-179 section 4.
- Tenant resolution: single identity model per WQ-UNI-216.
- Tier resolution: single claims-token validator per WQ-UNI-217.
- Jurisdiction resolution: single region-binding module per WQ-UNI-204.

Divergent resolvers produce divergent decisions. Divergent decisions produce
audit-trail inconsistencies. Audit-trail inconsistencies invalidate every
governance claim.

Referenced by: WQ-UNI-177, 179, 180, 183, 204, 216, 217.

---

## Enforcement

These invariants are self-enforcing through the ticket system: any ticket
whose success criteria or constraints contradict an invariant declared here
is non-conformant and must be updated before proceeding to Engineering.

QA Tester must validate conformance with these invariants as part of every
ticket review.

Runtime Truth Keeper must verify that no silent-default, fail-open, or
unaudited mutation path exists in delivered code.

---

## Authority

This document is the canonical declaration of system-wide design invariants
for OBEXGATE. It does not replace ticket-specific constraints — it provides
the foundation they inherit from.

---

## Replay determinism — enforcement gate

> **`EnforcementGate.evaluate()` MUST produce a byte-identical decision-hash
> across N>=5 consecutive runs when supplied the same decision-relevant
> inputs. Any non-determinism source internal to the gate MUST be either
> (a) pinned via a documented per-call injection seam, (b) eliminated via
> canonical serialization, or (c) declared documented-exempt with a written
> rationale.**

Scope: `runtime/compliance/invariant/enforcement_gate.py` —
`EnforcementGate.evaluate()` and `_evaluate_impl()`.

Declared non-determinism sources and their treatment:

1. `datetime.now` in `_evaluate_impl` — **pinned_for_replay**
   via the keyword-only `now_fn: Optional[Callable[[], datetime]]`
   injection seam. When `None`, defaults to
   `lambda: datetime.now(tz=timezone.utc)` (production default preserved
   byte-for-byte).

2. `uuid.uuid4` in `_evaluate_impl` — **pinned_for_replay**
   via the keyword-only `decision_id_fn: Optional[Callable[[], str]]`
   injection seam. When `None`, defaults to `lambda: str(uuid.uuid4())`
   (production default preserved byte-for-byte).

3. Dict iteration order in the decision-hash input projection —
   **eliminated** via `json.dumps(sort_keys=True, ensure_ascii=True,
   separators=(",", ":"))` in `runtime.determinism.hasher.ExecutionHasher`.

4. Set iteration order — **documented_exempt**. No set is serialized
   into the decision hash. All collection-shaped fields in
   `EnforcementDecision` are tuple- or list-ordered.

5. `ImmutableEventLog` write-time timestamp — **documented_exempt**
   from the enforcement-gate replay contract. The event log's wall-clock
   timestamp is out of decision-relevant input scope; it is not part of
   the decision-hash input projection. Determinism of the event log
   itself is a separate concern owned by its system-of-record contract.

Non-introduced abstractions: this invariant is enforced **without** any
`Clock`, `ClockProvider`, `TimeSource`, or equivalent class. Injection is
keyword-only, per-call, and explicit. Production default behavior is
preserved when both kwargs are `None`.

Proof harness: `tests/test_wq_uni_193_replay_determinism.py`.
The harness MUST:
- cover the pass path, BLOCKED_HARD (T1), BLOCKED_WITH_PATH with
  conditions, and the AUTHORITY-resolution path, each with N>=5 runs;
- carry a `NON_DETERMINISM_SOURCES` catalogue in its module docstring;
- include an injected-regression test that proves the harness catches
  a reintroduction of non-determinism (naked `uuid.uuid4()` for
  `decision_id_fn` with constant inputs) and names the divergent field.

Referenced by: WQ-UNI-193.

