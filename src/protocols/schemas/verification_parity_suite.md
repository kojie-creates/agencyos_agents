# Verification Parity Suite
# WQ-102 — Build verification parity suite

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/agents/verifier_agent.py (VerifierAgent.verify())
Contract authority: canonical/schemas/verification_engine_interface.md (WQ-099)

---

## Purpose

Prove the verification engine matches the canonical contract.
Identical inputs must produce identical outputs. No divergence between
expected and actual results. No partial pass threshold.

---

## Canonical Test Corpus

Each case: case_id, input, expected_outcome, checks_expected.

### Shared fixtures

```
BASE_CONTRACT:
  command_name:    "test_cmd"
  required_prefix: "command: test_cmd\n"
  allowed_statuses: {"executed", "incomplete"}
  required_order:  ["Section A", "Section B"]
  required_fields: []
  schema_sections: []

BASE_STATE:
  mode:              "command"
  command:           "test_cmd"
  command_category:  "dev"
  target_slug:       ""
  validation_status: "pass"
  execution_status:  "executed"
  blocked_stage:     ""
  host_probe_results: {}
  packaging_readiness: ""
  execution_readiness: ""
  last_stable_event:   {}
```

---

### PASS cases

**VPS-001 — Full valid output**
```
input:
  response_text: "command: test_cmd\nstatus: executed\n\nSection A\nSection B\n"
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: true
  status: "pass"
  checks:
    shell_contract: true
    status_value: true
    command_header: true
    state_packet_alignment: true
    required_order: true
    schema_sections: true
    termination_boundary: true
```

---

### FAIL cases — one failure per check

**VPS-002 — shell_contract failure**
```
input:
  response_text: "WRONG_PREFIX\nstatus: executed\n"
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: "missing_command_shell"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: false
    status_value: false
    command_header: false
    state_packet_alignment: false
```

**VPS-003 — status_value failure**
```
input:
  response_text: "command: test_cmd\nstatus: INVALID\n\n"
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: "invalid_status_value"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: true
    status_value: false
    command_header: false
    state_packet_alignment: false
```

**VPS-004 — command_header failure**
```
input:
  response_text: "command: wrong_cmd\nstatus: executed\n\n"
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: "command_header_mismatch"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: true
    status_value: true
    command_header: false
    state_packet_alignment: false
```

**VPS-005 — state_packet_alignment failure (command mismatch)**
```
input:
  response_text: "command: test_cmd\nstatus: executed\n\n"
  contract: BASE_CONTRACT
  state: BASE_STATE with command="other_cmd"
expected:
  ok: false
  status: "blocked"
  reason: "state_packet_command_mismatch"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: true
    status_value: true
    command_header: true
    state_packet_alignment: false
```

**VPS-006 — required_order failure**
```
input:
  response_text: "command: test_cmd\nstatus: executed\n\nSection B\nSection A\n"
  contract: BASE_CONTRACT (required_order: ["Section A", "Section B"])
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: contains "required_order" or "order"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: true
    status_value: true
    command_header: true
    state_packet_alignment: true
    required_order: false
```

**VPS-007 — termination_boundary failure**
```
input:
  response_text: "command: test_cmd\nstatus: executed\n\nSection A\nSection B\n\n\n"
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: "termination_boundary_violation"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: true
    status_value: true
    command_header: true
    state_packet_alignment: true
    required_order: true
    schema_sections: true
    termination_boundary: false
```

**VPS-008 — empty response**
```
input:
  response_text: ""
  contract: BASE_CONTRACT
  state: BASE_STATE
expected:
  ok: false
  status: "blocked"
  reason: "missing_command_shell"
  blocked_stage: "verifier_layer"
  checks:
    shell_contract: false
```

---

## Expected Outcomes Summary

| Case | ok | reason |
|------|----|--------|
| VPS-001 | true | — |
| VPS-002 | false | missing_command_shell |
| VPS-003 | false | invalid_status_value |
| VPS-004 | false | command_header_mismatch |
| VPS-005 | false | state_packet_command_mismatch |
| VPS-006 | false | required_order violation |
| VPS-007 | false | termination_boundary_violation |
| VPS-008 | false | missing_command_shell |

---

## Parity Validation Rules

1. Run each case through VerifierAgent.verify().
2. Compare actual VerifierVerdict against expected_outcome field-by-field.
3. Any divergence = parity failure. No partial pass.
4. All 8 cases must pass for the suite to clear.
5. checks dict must match expected checks for each case.

---

## Constraints

- No partial pass threshold — all 8 cases must match.
- Expected outcomes are fixed — do not adjust to match engine output.
- If engine output diverges from expected: engine has drifted from contract.
- If violated → false correctness; undetectable verification gaps.

---

## Authority

This document is the canonical definition for WQ-102.
QA Tester owns execution of this suite against the live engine.
RTK truth-clears when all 8 cases produce no divergence.
Engineering must fix any divergence found — do not adjust expected outcomes.
