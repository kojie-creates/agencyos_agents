# Whitepaper v8 Rewrite Brief
**date:** 2026-04-06
**source:** QA Report → RTK Truth Report (TF1, TF2) → Engineering
**status:** ready for rewrite

---

## Scope Corrections Required

### TF1 — Test Count
**v7 claim:** 336 tests (§19 Operational Status table)
**Correct claim:** 422 tests collected, 415 pass. 7 environment-permission errors on `runtime_state/memory/persistent_context.md` are sandbox filesystem constraints, not code defects — those 7 tests pass when run in isolation.
**Replace all test count references in v8 with:** "422 tests collected; 415 passing under standard run conditions."

### TF2 — Ticket Range and COMPLETE Stamp
**v7 claim:** WQ-084–143 (60 tickets). `OPERATIONAL STATUS: COMPLETE · 2026-04-05`
**Correct claim:** WQ-084–149 (67 tickets). All closed as of 2026-04-06.
**COMPLETE stamp may be re-applied in v8 with corrected date:** `OPERATIONAL STATUS: COMPLETE · 2026-04-06`

---

## Sections Requiring Update

### §1 / Executive Summary
- Replace ticket range: WQ-084–143 → WQ-084–149
- Replace ticket count: 60 → 67
- Replace test count: 336 → 415 (422 collected)
- Update completion date: 2026-04-05 → 2026-04-06

### §13 — Governance Extension
Add references to four new canonical governance files produced by WQ-144–149:
- `canonical/governance/admissibility_independence.md` (WQ-144)
- `canonical/governance/bind_time_constraint_layer.md` (WQ-145)
- `canonical/governance/admissibility_schema.md` (WQ-146)
- `canonical/governance/denial_as_artifact.md` (WQ-147)

### §16 — Orin's Perspective
Extend to reflect WQ-144 and WQ-145 structural additions:
- Admissibility independence invariant (WQ-144): execution path cannot derive, influence, or satisfy its own admissibility evaluation
- Bind-time constraint layer (WQ-145): three named bind points (pre_routing, commit_boundary, execution_boundary); enforcement external to model inference layer

### §19 — Evidence Surface Table
Add four governance files to the table:
| File | Ticket | Description |
|------|--------|-------------|
| `canonical/governance/admissibility_independence.md` | WQ-144 | Non-derivability invariant — execution path isolation |
| `canonical/governance/bind_time_constraint_layer.md` | WQ-145 | Three bind points, external enforcement |
| `canonical/governance/admissibility_schema.md` | WQ-146 | Authority, state, and consequence bounds schema |
| `canonical/governance/denial_as_artifact.md` | WQ-147 | Denial as provable non-event, DenialRecord structure |

Add WQ-148 and WQ-149 to the closed ticket summary:
- WQ-148: Bind-time enforcement — DenialRecord, 24 tests, 237 admissibility tests passing
- WQ-149: Remove AppState pytest bypass — ambient `sys.modules` check replaced with constructor-injected `_test_mode`; enforcement is now structural

---

## What Must Not Change

- §2–§12 architecture descriptions are accurate as written
- All QA PASS and truth-cleared claims for WQ-084–143 remain valid
- The five overclaims identified in `white_paper_claim_audit.md` remain accurate — do not re-introduce them

---

## Stop Condition for v8

v8 is complete when:
1. Ticket range reads WQ-084–149 (67 tickets)
2. Test count reads 415 passing / 422 collected
3. COMPLETE stamp date reads 2026-04-06
4. §13, §16, §19 reflect WQ-144–149 additions
5. No claims contradict `white_paper_claim_audit.md` findings
