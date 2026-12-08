# Rule: No Execution Boundary

**rule_id:** GOV-R004
**rule_version:** 1.0.0
**rule_name:** No Execution Boundary
**definition:** The step has no defined entry or exit condition. It is not clear what must be true for the step to begin or what constitutes a valid completion. Define a clear entry condition (what must be true to start) and exit condition (what a valid output looks like) for this step.
**source_governance:** audit/gap_taxonomy.py — GAP_TAXONOMY["No Execution Boundary"]

## Condition

```yaml
condition:
  field: transformation
  operator: not_empty
  value: null
  metadata:
    severity: moderate
    description: "Transformation description is empty — what this step does is undefined."
```

## Serialized Form

```json
{
  "rule_id": "GOV-R004",
  "rule_version": "1.0.0",
  "rule_name": "No Execution Boundary",
  "definition": "The step has no defined entry or exit condition. It is not clear what must be true for the step to begin or what constitutes a valid completion.",
  "condition": {
    "field": "transformation",
    "operator": "not_empty",
    "value": null
  },
  "source_governance": "audit/gap_taxonomy.py",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
