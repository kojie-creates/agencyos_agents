# ADR Audit Summary (001→041) — 2026-12-13

Scope: all 41 ADR files in `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/`. Read-only audit. No edits, no deletions.

## Status table (verbatim)

| File | Header claim | Status (verbatim) |
|---|---|---|
| adr-001 | ADR-001: Axiomatic Engine Theme | **no status line** — gap |
| adr-002 | 002: Canonical State Machine Model | `Proposed / Under Development` |
| adr-003 | ADR-003: Agent Runner Service | `**Status**: ✅ **PROPOSED**` / Review: Pending ADR Review Board |
| adr-004 | claims ADR-003 (review report) | `Review Complete - Ready for Implementation Sign-off` |
| adr-005 | claims ADR-003 (roadmap) | `Planned / To Be Executed` |
| adr-006 | claims ADR-004 (EvidenceStore) | `Draft - Awaiting Review` |
| adr-007 | claims ADR-004 (ComplianceValidator) | `✅ Approved - Phase 3 Hardening Complete` |
| adr-008 | claims ADR-004 (RCE) | `Proposed / Under Development` |
| adr-009 | ADR-009 completion summary | `✅ **APPROVED - PRODUCTION READY**` |
| adr-010 | ADR-010: Migration Patterns | `Approved for Implementation` |
| adr-011 | claims ADR-005 (comm protocol) | `Implemented.` |
| adr-012 | claims ADR-006 (interaction logging) | `Finalized / Enforced Standard` |
| adr-013 | claims ADR-007 (sign-off checklist) | `Complete (Requires Execution)` |
| adr-014 | claims ADR-008 (StateService impl) | `FINAL - Deployed and Production Ready (Pending Operational Testing)` |
| adr-015 | claims ADR-009 (RPC contract) | `Draft - Awaiting Review` |
| adr-016 | claims ADR-009 (transactional pattern) | `APPROVED` |
| adr-017 | claims ADR-004 (decoupling/runner) | `Proposed / Under Development` |
| adr-018 | frontmatter ADR-018 | `status: APPROVED` |
| adr-019 | frontmatter ADR-019 | `status: APPROVED` |
| adr-020 | ADR-020: Single-Use Token Engine | `**Status:** ✅ APPROVED` |
| adr-021 | claims ADR-010 (universal time) | `Approved & Mandated` |
| adr-022 | claims ADR-010 (performance) | `DRAFT (Benchmark Suite Created)` |
| adr-023 | Recommendation Memorandum (no ADR number) | **no status line** — gap |
| adr-024 | claims ADR-012 (Master Directives) | `Mandatory Read / Active Implementation Guideline` |
| adr-025 | Finalization V1.0 (no number in header) | `Finalized / Mandatory Adherence Required` |
| adr-026 | claims ADR-013 (Master Directives) | `Mandatory Read / Active Implementation Guideline` |
| adr-027 | claims ADR-014 (Finalization) | `Finalized / Mandatory Adherence Required` |
| adr-028 | claims ADR-015 (Lessons Learned) | `Finalized / Mandatory Adherence Required` |
| adr-029 | frontmatter ADR-016 (routing config) | `status: APPROVED` |
| adr-030 | claims ADR-009 (RPC contract) | `✅ Implemented` |
| adr-031 | frontmatter ADR-017 (credential migration) | `status: APPROVED` |
| adr-032 | claims ADR-009 (transactional final) | `✅ APPROVED - Production Ready` |
| adr-033→041 | own numbers | `Status: Accepted` (grep-verified, all 9) |

## Duplicate numbering clusters

- **003**: files 003, 004, 005 all claim it.
- **004**: files 006, 007, 008, 017 all claim it.
- **009**: files 009, 015, 016, 030, 032 all claim it.
- **010**: files 010, 021, 022 all claim it.
- **006/007**: files 012 (claims 006), 013 (claims 007).
- **012/013**: files 024 (claims 012), 026 (claims 013).
- **015/016/017**: files 028 (claims 015), 029 (claims 016), 031 (claims 017).

Matches AGENTS.md warning ("ADR-001, 003, 004, 009, 010, 013 repeat"). 001 appears only once but lacks a status line.

## Near-duplicate content pairs

- 024 ≈ 026: Master Development Directives, near-identical except line 38 wording.
- 025 ≈ 027 ≈ 028: closeout/finalization docs, near-identical except timestamps and closing sentence.

## Secret-flag items in docs (not actual secrets; hardcoded password examples/defaults)

- adr-003 line 74 `rabbitmq_password: guest`; line 258 `RABBITMQ_PASSWORD=same-same`.
- adr-018 line 164 `os.getenv("TRACE_CONSUMER_PASSWORD", "consumer")` — default password.
- adr-019 line 619 test password string; line 642 mock `PlainCredentials("pi.gemma", "password")`.
- adr-031 line 119 example password `7hPHA^VCe*^!q^Ctfn...`.
- adr-029 docker-compose example uses `${RABBITMQ_PASSWORD:-...}` placeholder — acceptable.

## Open items blocking next work (per AGENTS.md)

- TTL change deployment: no record of running.
- Trace consumer / intake gate integration status conflict.
- Scoped-user migration incomplete (033 blocked).
- Independent review pending (single-model-family approvals).

## Next (pending approval)

1. Standardize status lines to ADR-041 lifecycle (Proposed→Accepted→Deprecated).
2. Resolve duplicate numbering (canonical renumber or consolidation).
3. Fill missing statuses (001, 023).
4. Deletion candidates → `independent_review/ADR_DELETION_CANDIDATES_2026-12-13.md` (no deletion, no moves).