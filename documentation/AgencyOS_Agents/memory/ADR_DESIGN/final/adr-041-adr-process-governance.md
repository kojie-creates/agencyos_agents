---
name: ADR-41
title:  Adr Process Governance
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-041: ADRProcessGovernance
Status: Accepted

---

## Problem Statement

The ADR record in `memory/ADR_DESIGN/` is not governed consistently, and this creates real ambiguity about which decision document is current:

- **Duplicate ADR numbers.** Per `AGENTS.md` (stale/unverified section), ADR-001, ADR-003, ADR-004, ADR-009, ADR-010, and ADR-013 each appear in more than one file. It is unknown whether these are drafts, variants, or conflicts. Readers must check each file's Status header before citing a decision, and there is no rule saying which number is canonical.
- **Status conflicts.** `ADR-002` says PROPOSED while the MQ integration guide (`docs/mq/integration-guide.md`) says Approved. Status is treated as unresolved, with no lifecycle definition to arbitrate between conflicting documents.
- **Numbering and filename drift.** Files in `final/` carry names such as `adr-030-rpc-contract.md` while their header numbers differ, so filenames and ADR numbers do not line up.
- **Review gap.** Approvals so far came from one model family, and an independent review is pending (`AGENTS.md` open items). There is no defined review protocol to close this gap.

A single governance standard is needed for consistent ADR numbering, explicit status tracking, and a defined review and conflict-resolution process.

---

## Decision

We will adopt an **ADR process governance standard** that defines:

1. **Numbering rules.** Each ADR number maps to exactly one canonical file. Duplicate numbers are resolved by designation (one canonical file per number), with the remaining variants explicitly marked as drafts or superseded, not treated as competing authorities.
2. **Status lifecycle.** Every ADR carries a status line following the sequence **Proposed → Accepted → Deprecated**. Conflicting status values across files are arbitrated by the canonical file's status, not by whichever document a reader happens to reach first.
3. **Review protocol.** Every new or changed ADR is reviewed by at least one reviewer outside the authoring model family before status may move from Proposed to Accepted. This closes the pending independent review noted in `AGENTS.md`.
4. **Conflict resolution.** Where duplicate numbers or conflicting status values exist, the canonical file wins; conflicts are recorded and resolved rather than left unresolved.

---

## Status

**Status: Accepted**

This ADR is accepted. Its governance standard is not yet applied to existing ADR files.

---

## Consequences

### Positive

- Consistent ADR numbering across `memory/ADR_DESIGN/`, so a reader can cite a decision without guessing which file is current.
- Clear, unambiguous status for every ADR, eliminating the ADR-002 PROPOSED vs Approved conflict pattern.
- A defined review path that addresses the pending independent review noted in `AGENTS.md`.
- Duplicate numbers and status conflicts become resolvable through a stated process instead of being left unresolved.

### Negative

- Governance overhead: existing ADR files must be audited and reconciled against the numbering and status rules.
- Review burden: each ADR now requires review by an independent reviewer before it can move to Accepted.
- The standard is Proposed, not yet applied, so existing files remain in their current inconsistent state until governance is adopted.

### Neutral

- This ADR touches only its own file; no existing ADR files are changed by this draft.