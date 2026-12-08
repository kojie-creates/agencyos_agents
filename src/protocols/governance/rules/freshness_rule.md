# Rule: Stale Inputs

**rule_id:** GOV-R003
**rule_version:** 1.0.0
**rule_name:** Stale Inputs
**definition:** The step uses inputs that may be outdated. There is no timestamp, version marker, or confirmation that inputs reflect current state. Add a timestamp or version marker to each input and require that it falls within an accepted recency window before the step executes.
**source_governance:** audit/gap_taxonomy.py — GAP_TAXONOMY["Stale Inputs"]

## Condition

```yaml
condition:
  field: input_source
  operator: in
  value:
    - EXTERNAL_FEED
    - UNKNOWN
  metadata:
    severity: moderate
    description: "External inputs have no freshness anchor or input source is unknown — recency cannot be established."
```

## Serialized Form

```json
{
  "rule_id": "GOV-R003",
  "rule_version": "1.0.0",
  "rule_name": "Stale Inputs",
  "definition": "The step uses inputs that may be outdated. There is no timestamp, version marker, or confirmation that inputs reflect current state.",
  "condition": {
    "field": "input_source",
    "operator": "in",
    "value": ["EXTERNAL_FEED", "UNKNOWN"]
  },
  "source_governance": "audit/gap_taxonomy.py",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
