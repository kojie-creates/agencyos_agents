# ISO 42001 Auditor-Facing Evidence Export Package

Generated: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3533
Status: DOCUMENTED (not certified)

## Purpose

This package provides an auditor-facing evidence inventory for ISO/IEC
42001:2023 review of the OBEXGATE AI Management System. It is a
point-in-time snapshot of coverage status, not a certification claim.

## Package Contents

| File | Description |
|------|-------------|
| `README.md` | This file -- audit review instructions |
| `evidence_inventory.md` | All evidence artifacts organized by ISO 42001 clause |
| `requirement_to_artifact_map.md` | Cross-reference: every clause/control mapped to evidence paths |
| `gap_register.md` | Honest enumeration of controls with no or partial coverage |

## Audit Review Instructions

### 1. Start with the Gap Register

Read `gap_register.md` first. It lists:
- 5 controls with no coverage (GAP)
- 22 controls with partial coverage (PARTIAL)
- 7 controls classified as not applicable

These are the honest boundaries of the current AIMS. No claims are made
beyond what the evidence supports.

### 2. Review the Evidence Inventory

`evidence_inventory.md` organizes all evidence artifacts by clause. Each
entry includes:
- Artifact path (relative to repository root)
- Type (code module, document, configuration)
- ISO clause(s) it supports
- Verification method (test suite, file existence, content review)

### 3. Cross-Reference via the Requirement Map

`requirement_to_artifact_map.md` provides a reverse index: every clause
and Annex A control mapped to one or more evidence artifacts. This is
the primary tool for tracing a specific requirement to its supporting
evidence.

### 4. Verification Methods

- **Code modules:** Verify file exists and is importable. Tests are in
  `runtime/compliance/iso_42001/test_*.py`.
- **Documentation:** Verify file exists and contains substantive content
  (>500 bytes). Documentation is stored in `knowledge/docs/iso42001/`.
- **Runtime wiring:** Verify import chain from `engine.py` through to
  sub-engines.

### 5. Running the Test Suite

```bash
python -m pytest runtime/compliance/iso_42001/ --no-cov -q
```

This validates the runtime-wired components. As of 2026-05-22, all 84
tests pass.

### 6. Running the Promotion Gate

```bash
python -c "from runtime.compliance.iso_42001.promotion_gate import PromotionGate; print(PromotionGate().run_and_report())"
```

The gate runs 6 independent checks. Gate passed = all structural checks
satisfied; gate ready = False (external audit evidence required).

## Important Caveats

1. **This is not a certification submission.** OBEXGATE AIMS is scoped
   and documented, not externally audited.
2. **5 GAPs remain.** See `gap_register.md`. These are real gaps, not
   hidden.
3. **22 PARTIAL entries.** Evidence exists but is incomplete. Auditors
   should examine each PARTIAL entry to determine if the existing
   evidence is sufficient for their purposes.
4. **DOCUMENTED != IMPLEMENTED.** Many controls are documented with
   engine scaffolding but not runtime-wired. Claims are labeled
   accurately.

## Point-in-Time Snapshot

This package reflects the state of the repository at the time of
generation. The canonical source of truth for ISO 42001 coverage is
the requirement matrix at:

```
runtime/compliance/iso_42001/requirement_matrix.py
```

Re-run `ApplicabilityRegister().certification_readiness()` to get
the current state.
