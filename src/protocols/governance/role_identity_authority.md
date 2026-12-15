# Role Identity Authority
# WQ-UNI-179 -- Canonicalize role_descriptions.md authority location

Authority: context/governance/
Relates to:
  context/governance/work_queue_item_schema.md (WQ-119 -- section 1.3, primary_owner)
  context/governance/consequence_ownership_contract.md (WQ-UNI-176 -- consequence_owner, accountable_role)
  context/governance/surface_registry_enforcement.md (declared_by)

---

## Governing Rule

> **The canonical authority source for role identity in the InnerLight runtime is
> `knowledge/wiki/raw/role_descriptions.md`.  All code, contracts, and governance
> documents that resolve a role name MUST resolve against this single file.
> No other copy, derivative, or cache may serve as an authoritative source.**

---

## 1. Canonical Path

```
knowledge/wiki/raw/role_descriptions.md
```

This file is read-only per CLAUDE.md (`knowledge/wiki/raw/` is read-only).
Modifications require explicit architectural review.

---

## 2. Why This Location

| Candidate | Disposition | Rationale |
|---|---|---|
| `knowledge/wiki/raw/role_descriptions.md` | **Canonical** | Already read-only, already referenced by 30+ locations, already the operational source of truth. Moving would create churn with no structural gain. |
| `context/agents/role_descriptions.md` | Rejected | `context/agents/` contains subagent configuration (`.claude/agents/*.md`), not role identity. Conflates agent config with role identity. File does not exist here. |
| `context/governance/role_descriptions.md` | Rejected | Would require moving the file and updating 30+ references. Governance layer already points to the canonical path via this document. |

---

## 3. Resolution Contract

Any module, contract, or gate that validates a role name (e.g. `primary_owner`,
`consequence_owner`, `accountable_role`, `declared_by`) MUST:

1. Load `knowledge/wiki/raw/role_descriptions.md` as the sole authority.
2. Match case-insensitively with leading/trailing whitespace trimmed.
3. Reject any role name not present in the file with a typed construction failure
   (`INVALID_OWNER` per WQ-119 section 5, or the surface-specific failure type).
4. Never fall back to a secondary source, default list, or hardcoded role set.

---

## 4. Shared Resolver Requirement

To prevent divergent resolution logic across tickets:

- WQ-UNI-177 (consequence_owner validation)
- WQ-UNI-180 (primary_owner membership enforcement in construction_gates)
- WQ-UNI-183 (ownership extension to PRISM/EVF/exception/remediation)

All three MUST use a single shared resolver module that loads from the
canonical path declared in section 1.  No ticket may implement a parallel
resolver.

---

## 5. What This Document Does NOT Do

- Does not move `role_descriptions.md` -- the file stays where it is.
- Does not modify the file's content or format.
- Does not retroactively tighten `primary_owner` validation in `construction_gates.py`
  (that is WQ-UNI-180, a separate ticket with its own lifecycle).
- Does not define the resolver implementation (that is Engineering scope in
  WQ-UNI-177/180).

---

## 6. Enforcement

Any reference to `role_descriptions.md` in a contract, governance document,
or code comment that does not resolve to the canonical path declared in
section 1 is a documentation drift and must be corrected.

References using the bare name `role_descriptions.md` (without path) are
acceptable in governance prose where the canonical path is established by
this document.  Code MUST use the full path.

---

## Authority

This document is the canonical definition for WQ-UNI-179.
It declares `knowledge/wiki/raw/role_descriptions.md` as the single
authority source for role identity resolution.
Engineering must implement resolvers per section 3-4.
QA must validate that no parallel resolver or secondary source exists.
Runtime Truth Keeper must confirm the file exists at the declared path
and that no duplicate exists elsewhere.
