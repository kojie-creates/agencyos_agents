# Runtime Self-Defense Assertions
# WQ-104 — Add runtime self-defense assertions

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/host_router.py, runtime/admissibility/admissibility_closure.py,
            runtime/agents/verifier_agent.py
Depends on: WQ-100 (mutation_surface_registry.md), WQ-095 (authority_context_contract.md),
            WQ-099 (verification_engine_interface.md)

---

## Purpose

Enforce invariants at runtime — not just pre-release. The system must reject
invalid behavior at execution time via hard-failing assertions. No non-blocking
mode. No silent degradation.

---

## 1. Assertion Point: Mutation Registration Before State Change

Every forward-affecting app_state mutation must assert registration before
executing. Unregistered mutations hard-fail.

```
AssertionPoint: ASSERT_MUTATION_REGISTERED
Location:       Before every mutation listed in mutation_surface_registry.md
Mechanism:
  def assert_mutation_registered(mut_id: str, field: str) -> None:
      if mut_id not in REGISTERED_MUTATIONS:
          raise UnregisteredMutationError(
              f"mutation '{mut_id}' on field '{field}' is not in the "
              f"canonical mutation surface registry (WQ-100)"
          )

REGISTERED_MUTATIONS: frozenset[str] = frozenset({
    "MUT-001", "MUT-002", ..., "MUT-030"  # all entries from WQ-100
})

Failure mode:   UnregisteredMutationError (RuntimeError subclass)
Blocking:       hard-fail — exception propagates; mutation does not execute
Non-blocking mode: prohibited
```

This assertion must be called at the start of every mutation method listed
in mutation_surface_registry.md before any field assignment executes.

---

## 2. Assertion Point: Host and Authority Propagation Before Adapter Execution

Every adapter call must assert host and authority_context are present and
valid before the call proceeds to HostRouter.route().

```
AssertionPoint: ASSERT_ADAPTER_PROPAGATION
Location:       runtime/entry/host_validation.py gate + authority_context check
                called before every HostRouter.route() invocation
Mechanism:
  def assert_adapter_propagation(host: str, authority_context: dict) -> None:
      # Host check (per WQ-101 adapter_propagation_contract.md)
      result = validate_host(host, surface=current_surface())
      if not result.valid:
          raise AdapterPropagationError(
              f"host propagation failed: {result.reason}"
          )
      # Authority context check (per WQ-095 authority_context_contract.md)
      if not authority_context or not all(
          authority_context.get(f) for f in
          ("actor_id", "role", "capability_set", "timestamp_t")
      ):
          raise AdapterPropagationError(
              "authority_context missing or incomplete — "
              "all four fields required (WQ-095)"
          )

Failure mode:   AdapterPropagationError (RuntimeError subclass)
Blocking:       hard-fail — exception propagates; route() does not execute
Non-blocking mode: prohibited
```

---

## 3. Assertion Point: Verification Output Shape Before Commit

Before any output is committed (admitted past the verifier), the VerifierVerdict
shape must be asserted valid. Malformed verdict shapes must hard-fail.

```
AssertionPoint: ASSERT_VERIFICATION_OUTPUT_SHAPE
Location:       After VerifierAgent.verify() returns, before output is admitted
Mechanism:
  def assert_verification_output_shape(verdict: VerifierVerdict) -> None:
      # ok must be bool
      if not isinstance(verdict.ok, bool):
          raise VerificationShapeError(
              f"VerifierVerdict.ok must be bool, got {type(verdict.ok)}"
          )
      # status must be in canonical set
      if verdict.status not in ("pass", "blocked"):
          raise VerificationShapeError(
              f"VerifierVerdict.status '{verdict.status}' not in canonical set"
          )
      # checks must be present and non-empty
      if not verdict.checks or not isinstance(verdict.checks, dict):
          raise VerificationShapeError(
              "VerifierVerdict.checks must be a non-empty dict"
          )
      # on failure: reason and blocked_stage must be non-empty
      if not verdict.ok:
          if not verdict.reason:
              raise VerificationShapeError(
                  "VerifierVerdict.reason must be non-empty on failure"
              )
          if not verdict.blocked_stage:
              raise VerificationShapeError(
                  "VerifierVerdict.blocked_stage must be non-empty on failure"
              )

Failure mode:   VerificationShapeError (RuntimeError subclass)
Blocking:       hard-fail — exception propagates; output is not admitted
Non-blocking mode: prohibited
```

---

## 4. Error Types

```
UnregisteredMutationError(RuntimeError):
  raised by: ASSERT_MUTATION_REGISTERED
  message:   "mutation '{mut_id}' on field '{field}' is not in the
              canonical mutation surface registry (WQ-100)"

AdapterPropagationError(RuntimeError):
  raised by: ASSERT_ADAPTER_PROPAGATION
  message:   host or authority_context failure reason

VerificationShapeError(RuntimeError):
  raised by: ASSERT_VERIFICATION_OUTPUT_SHAPE
  message:   specific shape violation description
```

All three are RuntimeError subclasses — uncaught, they propagate and surface
as hard failures. They must not be caught and suppressed anywhere in the runtime.

---

## 5. Non-Blocking Mode Prohibition

No assertion defined in this document may operate in a non-blocking or
warning-only mode. Every assertion must:
- Hard-fail (raise) on violation
- Prevent the violating operation from completing
- Surface the error with an explicit typed message

Assertion suppression (try/except catching these error types without re-raising)
is a bypass violation equivalent to the mutation bypass vectors in WQ-093.

---

## Constraints

- No non-blocking mode — all assertions hard-fail.
- All three assertions must be present — no partial implementation.
- Error types must be distinct RuntimeError subclasses — not generic exceptions.
- If violated → runtime drift; invariants enforced only pre-release, not at execution.

---

## Authority

This document is the canonical definition for WQ-104.
Engineering must implement all three assertion points and error types.
QA must validate: each assertion fires on violation, hard-fails, and prevents
the violating operation; assertion suppression is not present in codebase.
RTK truth-clears when all three are confirmed present and non-bypassable.
