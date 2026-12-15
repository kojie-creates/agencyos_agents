# Rule: Manual-Only Verification

**rule_id:** GOV-R005
**rule_version:** 1.0.0
**rule_name:** Manual-Only Verification
**definition:** The step's outputs are verified only by a person with no documented method, or not verified at all. There is no automated check or cross-reference to an authoritative source. Introduce at least one automated or cross-referenced check that verifies outputs against a named authoritative source.
**source_governance:** audit/gap_taxonomy.py — GAP_TAXONOMY["Manual-Only Verification"]

## Condition

```yaml
condition:
  field: verification_method
  operator: in
  value:
    - NONE
    - UNKNOWN
  metadata:
    severity: low
    description: "Verification method is NONE or UNKNOWN — outputs are not validated."
```

## Serialized Form

```json
{
  "rule_id": "GOV-R005",
  "rule_version": "1.0.0",
  "rule_name": "Manual-Only Verification",
  "definition": "The step's outputs are verified only by a person with no documented method, or not verified at all. There is no automated check or cross-reference to an authoritative source.",
  "condition": {
    "field": "verification_method",
    "operator": "in",
    "value": ["NONE", "UNKNOWN"]
  },
  "source_governance": "audit/gap_taxonomy.py",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
