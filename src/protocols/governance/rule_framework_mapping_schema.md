# Rule-to-Framework Mapping Schema
# WQ-242 — Governance Rule Mapping to Frameworks

**Authority:** innerlight_v_next/canonical/governance/
**Downstream dependents:** WQ-243 (Framework-Aware Compliance Reporting)
**Upstream authority:** WQ-119 (Work Queue Item Schema)

---

## Purpose

Establishes a canonical mapping between governance rules and regulatory/industry frameworks.
Mappings are stored in the governance layer, not the runtime engine. This allows frameworks
to interpret rules without defining them, preserving rule authority while enabling compliance
reporting.

---

## Governing Rules

1. **Mappings are governed, not runtime.**
   - Stored in `context/governance/rule_framework_mappings.json`
   - Not embedded in rule execution path
   - Accessed via governance API only

2. **Frameworks interpret rules, not define them.**
   - Rules remain the source of truth
   - Framework controls map TO rules, not the reverse
   - Each rule_id must map to at least one control_id

3. **Mappings are versioned alongside rules.**
   - `version` field reflects the rule version at time of mapping
   - Mappings can be versioned independently for framework updates

---

## Section 1 — Mapping Schema

Each mapping record follows this schema:

```json
{
  "rule_id": "string",
  "framework": "string",
  "control_id": "string",
  "version": "string",
  "mapped_at": "ISO8601"
}
```

### Field Definitions

| Field | Type | Description |
|---|---|---|
| `rule_id` | `str` | The governance rule identifier (e.g., `GOV-R001`). Must match a rule in `context/governance/rules/`. |
| `framework` | `str` | The framework name. Supported values: `EU-AI-ACT`, `NIST-AI-RMF`. Extensible for future frameworks. |
| `control_id` | `str` | The framework-specific control identifier (e.g., `EU-AIA-ART-7`, `NIST-AI-RMF-1.1`). |
| `version` | `str` | The rule version at time of mapping (e.g., `1.0.0`). Follows semver. |
| `mapped_at` | `str` | ISO8601 timestamp when mapping was created. |

---

## Section 2 — Framework Priorities

Frameworks are prioritized as follows:

1. **EU AI Act** (`EU-AI-ACT`) — Primary. Mapped first.
2. **NIST AI RMF** (`NIST-AI-RMF`) — Secondary. Mapped after EU AI Act requirements are satisfied.

This ordering ensures regulatory compliance takes precedence over voluntary frameworks.

---

## Section 3 — Schema Extensions

The schema is framework-agnostic. To add a new framework:

1. Add the framework identifier to `supported_frameworks` in the governance API.
2. No schema changes required — `framework` and `control_id` are free-form strings.
3. Export functionality automatically includes new frameworks.

---

## Section 4 — Mapping Storage

### Primary Storage

```json
// context/governance/rule_framework_mappings.json
{
  "mappings": [
    {
      "rule_id": "GOV-R001",
      "framework": "EU-AI-ACT",
      "control_id": "EU-AIA-ART-7",
      "version": "1.0.0",
      "mapped_at": "2026-04-11T00:00:00Z"
    }
  ],
  "_metadata": {
    "schema_version": "1.0.0",
    "last_updated": "2026-04-11T00:00:00Z"
  }
}
```

### Versioning

- Mappings are append-only within a rule_id+framework combination
- New mappings for same rule_id+framework create new version entries
- Old mappings are preserved for audit trail
- `version` field tracks which rule version the mapping applies to

---

## Section 5 — Mapping Cardinality Rules

| Rule | Constraint |
|---|---|
| One-to-Many | A single rule_id may map to multiple control_ids within the same framework |
| Cross-Framework | A single rule_id may map to different control_ids in different frameworks |
| Required | Each rule_id MUST map to at least one control_id across all supported frameworks |
| Unique | Each (rule_id, framework, control_id) combination is unique — no duplicate mappings |

---

## Section 6 — Governance API

The governance API provides:

1. **Add mapping** — Create new mapping records
2. **Get mapping by rule** — Retrieve all mappings for a given rule_id
3. **Get mapping by framework** — Retrieve all mappings for a given framework
4. **List all mappings** — Full mapping registry
5. **Export** — JSON export of `{rule_id, framework, control_id}` records

### API Module

`tools/scripts/governance_rule_mapping_api.py`

---

## Section 7 — Export Format

Export produces a flat JSON array of records:

```json
[
  {
    "rule_id": "GOV-R001",
    "framework": "EU-AI-ACT",
    "control_id": "EU-AIA-ART-7"
  },
  {
    "rule_id": "GOV-R001",
    "framework": "NIST-AI-RMF",
    "control_id": "NIST-AI-RMF-1.1"
  }
]
```

Note: Export omits `version` and `mapped_at` for downstream consumption simplicity.

---

## Section 8 — Validation Rules

### Mapping Addition

- `rule_id` must exist in `context/governance/rules/`
- `framework` must be in `supported_frameworks`
- `control_id` must be non-empty string
- No duplicate (rule_id, framework, control_id) combinations

### Mapping Retrieval

- Lookup by `rule_id` returns all frameworks for that rule
- Lookup by `framework` returns all rule mappings for that framework
- Missing rule_id returns empty list (not an error)

---

## Implementation Requirements

1. Store mappings in `context/governance/rule_framework_mappings.json`
2. Implement governance API in `tools/scripts/governance_rule_mapping_api.py`
3. Support EU AI Act mapping first, NIST AI RMF second
4. Export format must produce `{rule_id, framework, control_id}` records
5. Do not embed mapping lookup in rule execution path
6. Each rule_id must map to at least one control_id (enforced on export)

---

## Authority

This document is the canonical definition for WQ-242.
Engineering must implement the mapping schema, governance API, and export functionality.
QA must validate mapping cardinality and export format.
