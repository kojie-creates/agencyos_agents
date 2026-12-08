# Rule: No Provenance

**rule_id:** GOV-R001
**rule_version:** 1.0.0
**rule_name:** No Provenance
**definition:** The step cannot trace where its inputs came from. There is no record connecting outputs back to an original authoritative source. Add an explicit source record to each input field, naming the original system or document that produced it.
**source_governance:** audit/gap_taxonomy.py — GAP_TAXONOMY["No Provenance"]

## Condition

```yaml
condition:
  field: input_source
  operator: equals
  value: UNKNOWN
  metadata:
    severity: critical
    description: "Input source is unknown — inputs cannot be traced to an origin."
```

## Serialized Form

```json
{
  "rule_id": "GOV-R001",
  "rule_version": "1.0.0",
  "rule_name": "No Provenance",
  "definition": "The step cannot trace where its inputs came from. There is no record connecting outputs back to an original authoritative source.",
  "condition": {
    "field": "input_source",
    "operator": "equals",
    "value": "UNKNOWN"
  },
  "source_governance": "audit/gap_taxonomy.py",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
