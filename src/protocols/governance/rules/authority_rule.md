# Rule: Assumed Authority

**rule_id:** GOV-R002
**rule_version:** 1.0.0
**rule_name:** Assumed Authority
**definition:** A person or system acts as a decision-maker without being named or granted that role explicitly. Authority is assumed rather than declared. Name the specific role or system that holds decision authority at this step and document it in the workflow definition.
**source_governance:** audit/gap_taxonomy.py — GAP_TAXONOMY["Assumed Authority"]

## Condition

```yaml
condition:
  field: authority_binding
  operator: not_exists
  value: null
  metadata:
    severity: critical
    description: "No authority binding is declared — decision accountability is unassigned."
```

## Serialized Form

```json
{
  "rule_id": "GOV-R002",
  "rule_version": "1.0.0",
  "rule_name": "Assumed Authority",
  "definition": "A person or system acts as a decision-maker without being named or granted that role explicitly. Authority is assumed rather than declared.",
  "condition": {
    "field": "authority_binding",
    "operator": "not_exists",
    "value": null
  },
  "source_governance": "audit/gap_taxonomy.py",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
