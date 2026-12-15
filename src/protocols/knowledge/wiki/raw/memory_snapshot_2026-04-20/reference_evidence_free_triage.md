---
name: evidence-free-triage-pattern
description: Pattern for TK evidence-free ticket triage — 9/10 are documentation placement issues
type: reference
originSessionId: 248698df-a74c-4a50-8e33-4f3962986fc6
---
# TK Evidence-Free Triage Pattern (2026-04-16)

## Key Finding
Of 10 Category A "evidence-free" tickets, 9 were accept-as-historically-sparse. Only 1 warranted reopening (WQ-UNI-172). Pattern across the 9:

## Evidence Placement Variants (NOT genuinely missing)

| Variant | Tickets | Explanation |
|---------|---------|-------------|
| Evidence in `notes` property, body blank | WQ-UNI-004, WQ-UNI-166 | Structured property contains full lifecycle record; body empty |
| Evidence in paired implementation ticket | WQ-UNI-176 | Contract/implementation split — lifecycle proof lives in WQ-UNI-177 |
| Reference ticket cross-links to original | WQ-UNI-161 | WQ-UNI-171 stub pattern; original page has full evidence |
| Evidence distributed across handoff files | WQ-UNI-008, WQ-UNI-213 | All stage packets exist in team/handoff_packets/ |
| Body has explicit lifecycle signature | WQ-UNI-173 | Page body declares full lifecycle path explicitly |
| Structural_design signal, TK-adjudicated | WQ-UNI-243 | Lightweight path (Architect + TK only); no Engineering/QA gate |
| Body + notes both populated | WQ-UNI-169 | Architect analysis in body, execution confirmation in notes |

## Genuinely Missing (reopen warranted)
- **WQ-UNI-172**: Outcome claims ("tests pass") but no QA report, no TK sign-off, no stage-gate records. Closure note describes work but no role-verified verdict.

## Rule for Future Audits
Before flagging a ticket as evidence-free: check `notes` property, paired tickets (signal: structural_design + implementation pairs), handoff files under `team/handoff_packets/`, and page body for explicit lifecycle signatures. Only reopen if NONE of these contain role-attributed stage-verdict evidence.
