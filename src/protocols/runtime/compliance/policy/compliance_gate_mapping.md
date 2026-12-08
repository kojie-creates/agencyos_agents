---
version: "1.0"
ref: "policy:compliance_gate_mapping/v1.0"
---

# Compliance Engine → OBEXGATE Gate Mapping

Maps external compliance engine signals to OBEXGATE gate verdicts.

## Format

```json
{
  "mappings": [
    {
      "compliance_engine": "string",
      "compliance_signal": "string",
      "obexgate_gate": "gate_1_admission | gate_2_handover | gate_3_training | gate_4_intake_expectation",
      "verdict_transform": "direct | invert | threshold",
      "confidence_requirement": "high | medium | low"
    }
  ]
}
```

## Verdict Transform Rules

- **direct**: compliance verdict maps directly (compliant → admitted, non_compliant → not admitted)
- **invert**: compliance verdict inverted (compliant → not admitted, non_compliant → admitted)
- **threshold**: configurable threshold on compliance confidence score

## Mappings

### Direct Mappings

| Compliance Signal | OBEXGATE Gate | Transform |
|-------------------|---------------|-----------|
| training_compliant | gate_3_training | direct |
| handover_approved | gate_2_handover | direct |
| onboarding_verified | gate_4_intake_expectation | direct |
| jurisdiction_confirmed | gate_1_admission | direct |

## Unknown Signal Handling

When a compliance verdict does not match any configured mapping:
- `admitted: null` (unknown)
- `fallback_applied: true`
- Stall condition raised for the relevant gate

## Policy

- Mapping is resolved from this governance artefact at engine startup.
- Unknown signals are never silently dropped — they produce `unknown` verdicts with `fallback_applied: true`.
