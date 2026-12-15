# Verification Engine Interface
# WQ-099 — Define verification engine as first-class runtime component

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/agents/verifier_agent.py (VerifierAgent, VerifierRequest, VerifierVerdict)

---

## Purpose

Make verification explicit, composable, and enforceable. The verification engine
is a first-class runtime component — observable, contract-driven, and with no
hidden logic.

---

## 1. verification_engine Interface

```
VerificationEngine:
  method:  verify(request: VerificationRequest) -> VerificationResult
  pure:    true — no side effects; identical inputs produce identical outputs
  owner:   VerifierAgent (runtime/agents/verifier_agent.py)
  visible: all checks enumerated in result; no hidden evaluation paths
```

The engine must expose:
- The complete list of checks it runs (static — discoverable without executing)
- The result of every check on every call (dynamic — in VerificationResult)
- The reason for any failure — typed, not free-form

---

## 2. Composability Model

Verification checks are discrete, ordered units. The engine composes them
in a fixed sequence. Each check:
- Receives the VerificationRequest as input
- Returns pass/fail + typed reason
- Does not depend on the result of prior checks (evaluated independently)
- Does not mutate request or engine state

```
ComposableCheck:
  check_id:    string          # stable identifier (e.g. "shell_contract")
  description: string          # what this check enforces
  evaluate:    (VerificationRequest) -> CheckResult
  depends_on:  string[]        # check_ids that must pass first (may be empty)
```

Current checks (from VerifierAgent.verify()):
```
1. shell_contract          — output starts with required_prefix
2. status_value            — status in allowed_statuses
3. command_header          — first line matches "command: {command_name}"
4. state_packet_alignment  — state.command matches contract.command_name
5. required_order          — required sections appear in declared order
6. schema_sections         — all required schema sections present
7. termination_boundary    — output ends at declared boundary
```

Dependency rules:
- shell_contract has no dependencies
- status_value depends on shell_contract
- command_header depends on shell_contract
- state_packet_alignment depends on command_header
- required_order depends on shell_contract
- schema_sections depends on required_order
- termination_boundary depends on shell_contract

Engine evaluates in dependency order. A check whose dependency failed is
marked `passed=false, reason="dependency_failed:{dependency_check_id}"`.

---

## 3. Failure Reporting Schema

```
VerificationResult:
  ok:               bool
  status:           string          # "pass" | "blocked"
  blocked_stage:    string | null   # "verifier_layer" on failure; null on pass
  checks:           CheckResult[]   # one entry per registered check
  failure:          FailureDetail | null  # null on pass

CheckResult:
  check_id:         string
  passed:           bool
  reason:           string          # explicit on failure; "pass" on success

FailureDetail:
  check_id:         string          # first check that failed
  reason:           string          # typed failure reason (see below)
  detail:           string          # human-readable explanation
```

Typed failure reasons (stable identifiers):
```
  "missing_command_shell"         — shell_contract failed
  "invalid_status_value"          — status_value failed
  "command_header_mismatch"       — command_header failed
  "state_packet_command_mismatch" — state_packet_alignment failed (command)
  "state_packet_output_mismatch"  — state_packet_alignment failed (output header)
  "required_order_violation"      — required_order failed
  "schema_section_missing"        — schema_sections failed
  "termination_boundary_missing"  — termination_boundary failed
  "dependency_failed:{check_id}"  — check skipped due to dependency failure
```

All typed reasons are stable — they must not change between versions without
a contract version bump.

---

## 4. Observability Requirements

The engine must be observable without executing it:
- `registered_checks()` → returns list of ComposableCheck with check_ids and descriptions
- `check_dependencies()` → returns dependency map (check_id → depends_on[])

The engine must be observable during execution:
- Every check result appears in VerificationResult.checks regardless of pass/fail
- No check is silently skipped — skipped checks carry dependency_failed reason

---

## Constraints

- No hidden logic — all checks registered and enumerable.
- No side effects — verify() is pure.
- Failure reasons are typed — never free-form only.
- If violated → implementation drift; undetectable verification gaps.

---

## Authority

This document is the canonical definition for WQ-099.
Engineering must expose registered_checks() and check_dependencies() methods,
and ensure all 7 checks appear in every VerificationResult.
QA must validate: all checks present in result on pass and fail paths;
failure reasons match typed set; no hidden evaluation paths.
