# Implementation Report: MOCK-BR-001 — AI Control Bill of Materials

## Files Created/Modified

### Modified
- `C:\Users\felix\Desktop\Orin\runtime\compliance\control_inventory.py` — Added `framework_mappings`, `gap_score`, `excluded`, `exclusion_rationale` fields to `ControlEntry`. Added `effective_framework_mappings()` method. Added `generate_ai_cbom()` method to `ControlInventoryStore`. All new fields have defaults for backward compatibility.
- `C:\Users\felix\Desktop\Orin\runtime\compliance\cbom_generator.py` — Added `generate_ai_control_cbom()`, `write_ai_control_cbom()`, and `_compute_framework_coverage()` functions for OBEXGATE-AI-CBOM format output.

### Created
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\__init__.py` — Package init, exports `CoverageMapper`.
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\coverage_mapper.py` — `CoverageMapper` class with `map_coverage()`, `get_coverage_score()`, `get_gap_analysis()`.
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\tests\__init__.py`
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\tests\test_control_inventory_extensions.py` — 22 tests for ControlEntry extensions + generate_ai_cbom().
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\tests\test_coverage_mapper.py` — 14 tests for CoverageMapper.
- `C:\Users\felix\Desktop\Orin\runtime\compliance\ai_cbom\tests\test_ai_cbom_generator.py` — 16 tests for AI CBOM generation.

## Acceptance Criteria

| Criterion | Status |
|-----------|--------|
| Control registry enumerates controls with framework mappings | Verified: `ControlEntry` has `framework_refs` + `framework_mappings` (with fallback); `generate_ai_cbom()` produces entries with framework_mappings |
| CBOM generator produces valid JSON output | Verified: `generate_ai_control_cbom()` returns OBEXGATE-AI-CBOM with metadata, controls, summary; `write_ai_control_cbom()` writes valid JSON files |
| Coverage mapper identifies gaps by framework | Verified: `get_gap_analysis()` returns frameworks with no active controls; `map_coverage()` shows per-framework stats |
| Output consumable by evidence packager (MOCK-BR-002) | Structured JSON output with bomFormat "OBEXGATE-AI-CBOM", controls list, and summary statistics |

## Test Results
- 46 tests pass, 0 failures
- 100% line coverage on all new code
- Existing tests (test_wq_uni_3095_control_inventory.py) pass unchanged

## Design Notes
- Module named `ai_cbom/` instead of `control_inventory/` to avoid Python module path collision with existing `control_inventory.py`.
- Framework coverage derived from canonical `FRAMEWORK_REGISTRY` in `evidence_manifest/frameworks.py`.
- Manual override fields (`gap_score`, `excluded`, `exclusion_rationale`) flagged via `manual_overrides` list in CBOM output.
