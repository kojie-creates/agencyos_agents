---
version: "1.0"
ref: "policy:gate_chain_definition/v1.0"
---

# OBEXGATE Gate Chain Definition

## Chain

```
DRAFT
  → GATE_1_ADMISSION
  → GATE_2_HANDOVER_CERT
  → GATE_3_TRAINING
  → GATE_4_INTAKE_EXPECTATION
  → IN_PROGRESS
  → CLOSED
```

## Transition Rules

Each transition requires the preceding gate's verdict to be `admitted: true`.

| From Stage | To Stage | Required Gate Verdict |
|------------|----------|-----------------------|
| DRAFT | GATE_1_ADMISSION | gate_1_admission — admitted: true |
| GATE_1_ADMISSION | GATE_2_HANDOVER_CERT | gate_2_handover — admitted: true |
| GATE_2_HANDOVER_CERT | GATE_3_TRAINING | gate_3_training — admitted: true |
| GATE_3_TRAINING | GATE_4_INTAKE_EXPECTATION | gate_4_intake_expectation — admitted: true |
| GATE_4_INTAKE_EXPECTATION | IN_PROGRESS | gate_4_intake_expectation — admitted: true |
| IN_PROGRESS | CLOSED | (no gate required) |

## Stall Detection

A stall occurs when:
- A gate verdict exists (`admitted: true`)
- But the transition has not occurred within the configured timeout window (default: 5 minutes)

Stalls are reported to the Governance Monitor (WQ-UNI-253).
