# Rule Engine Schema

## Overview

The rule engine formalizes governance intent into machine-evaluable rules. Each rule maps to a GAP_TAXONOMY label, providing an explicit `rule_id` identifier that replaces implicit gap label strings throughout the audit and monitor subsystems.

## Rule Document Schema

```yaml
rule_id:          string       # unique identifier, e.g. "GOV-R001"
rule_version:     string       # semver, e.g. "1.0.0"
rule_name:        string       # human-readable name (matches GAP_TAXONOMY label for mapping)
definition:       string       # human-readable governance intent (not machine-evaluated)
condition:        object       # machine-evaluable condition structure
source_governance: string      # references the governance doc this rule formalizes
created_date:     ISO8601
updated_date:      ISO8601
```

## condition Object

```yaml
condition:
  field:          string       # which workflow field this rule evaluates
  operator:       string       # e.g. "exists", "equals", "in", "not_empty"
  value:          any          # expected value or set
  metadata:       object       # optional extra context
```

### Supported Operators

| Operator | Description | Value Type |
|---|---|---|
| `exists` | field is present and non-null | any (ignored) |
| `not_exists` | field is absent or null | any (ignored) |
| `equals` | field value equals expected | any |
| `not_equals` | field value does not equal expected | any |
| `in` | field value is in expected set | array |
| `not_in` | field value is not in expected set | array |
| `not_empty` | field is not null, empty string, or empty collection | any (ignored) |
| `greater_than` | numeric comparison | number |
| `less_than` | numeric comparison | number |
| `matches` | field value matches regex pattern | string (regex) |

## Gap Label to Rule ID Mapping

| Gap Label | Rule ID |
|---|---|
| "No Provenance" | GOV-R001 |
| "Assumed Authority" | GOV-R002 |
| "Stale Inputs" | GOV-R003 |
| "No Execution Boundary" | GOV-R004 |
| "Manual-Only Verification" | GOV-R005 |

## Rule Evaluation Contract

Runtime evaluation entry points must satisfy:

1. **Determinism** — same inputs produce same outputs
2. **Serializable conditions** — rule conditions serialize to JSON
3. **rule_id lookup** — rules retrievable by rule_id
4. **version awareness** — evaluation may consider rule_version

## Serialization

Rules serialize to JSON with the following fields:

```json
{
  "rule_id": "GOV-R001",
  "rule_version": "1.0.0",
  "rule_name": "No Provenance",
  "definition": "...",
  "condition": {
    "field": "input_source",
    "operator": "equals",
    "value": "UNKNOWN"
  },
  "source_governance": "...",
  "created_date": "2026-04-11T00:00:00Z",
  "updated_date": "2026-04-11T00:00:00Z"
}
```
