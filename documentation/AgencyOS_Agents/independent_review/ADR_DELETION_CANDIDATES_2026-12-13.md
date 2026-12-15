# ADR Deletion Candidates — 2026-12-13

For later human review. Nothing deleted, nothing moved. Originals remain in `memory/ADR_DESIGN/final/`.

## Candidate 1: near-duplicate pair

- `adr-024_MasterDevelopmentDirectives.md` (claims ADR-012) vs `adr-026_MasterDevelopmentDirectives.md` (claims ADR-013).
- Near-identical content; only difference is line 38 wording ("placeholder logic" vs "async connection context").
- Candidate rationale: consolidate into one canonical Master Development Directives doc; one of the two is redundant.

## Candidate 2: near-duplicate trio

- `adr-025_Final_Closeout_Report.md`, `adr-027_MasterDevelopmentDirectives.md` (claims ADR-014, content is Finalization V1.0), `adr-028_pi.gemma_LessonsLearned_Survey.md` (claims ADR-015, content is closeout).
- Near-identical closeout/finalization docs; differ only in timestamps and closing sentence.
- Candidate rationale: consolidate into one canonical Finalization/closeout doc; two of three are redundant.

## Candidate 3: duplicate-number files (renumber, not delete)

Files whose headers claim numbers already used by other files:

- claims 003: `adr-004_review_report.md`, `adr-005-implementation-roadmap.md`
- claims 004: `adr-006_evidence_store_interface.md`, `adr-007_compliance_validator_interface.md`, `adr-008-regulatory-compliance-enforcement.md`, `adr-017-service-runner.md`
- claims 009: `adr-015_state_service_rpc_contract.md`, `adr-016-state-service-transactional-pattern.md`, `adr-030-rpc-contract.md`, `adr-032-state-service-transactional-pattern-final.md`
- claims 010: `adr-021_universal_time.md`, `adr-022-performance-characteristics.md`
- claims 006/007: `adr-012-mandatory-interaction-logging-receipt.md`, `adr-013-system-implementation-signoff.md`
- claims 012/013: `adr-024`, `adr-026`
- claims 015/016/017: `adr-028`, `adr-029`, `adr-031`

Rationale: these are candidates for canonical renumbering under ADR-041 governance, not deletion. Content is distinct; numbering is the issue.

## Candidate 4: missing-status files (fix, not delete)

- `adr-001` (no status line), `adr-023` (Recommendation Memorandum, no status/number).
- Rationale: add explicit status lines per ADR-041 lifecycle; not deletion candidates.

## Secret-flag docs (scrub, not delete)

- `adr-003` (guest/same-same password examples), `adr-018` (default password "consumer"), `adr-019` (test password string), `adr-031` (example password).
- Rationale: replace hardcoded password examples/defaults with `${ENV_VAR}` placeholders per secret-handling rules; not deletion candidates.