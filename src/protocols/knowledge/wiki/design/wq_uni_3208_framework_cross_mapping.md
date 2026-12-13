# WQ-UNI-3208 — Framework Cross-Mapping (SOC 2 ↔ ISO 27001) — Architect Design

**Date:** 2026-05-08
**Architect:** architect
**Stage:** architect → engineering
**Lane mix:** Lane A (structural: enum + mapper + catalog registration + coverage report) + Lane B (curated content: SOC 2 TSC ↔ internal_control_id table)
**Coverage policy:** strict 100% per `feedback_coverage_policy.md`
**IP boundary:** Kojie / framework_library wedge — no Niti Logic dependency.

---

## 1. Decisions on the Five Open Questions

### Q1 — SOC 2 catalog tier

**Decision: Promote SOC 2 to Phase 1.** Add `ComplianceFramework.SOC_2 = "SOC_2"` and register a `SOC2Mapper` in `FrameworkCatalog._mappers` and `get_phase1_frameworks()`. `SOC_3` remains Phase 2 (public-facing variant, deferred).

Rationale: existing Phase 1 already grew from 3 → 4 (CCPA was promoted). SOC 2 enforcement modules are already live under `runtime/compliance/soc2/`. A separate "SOC 2 tier" would duplicate the catalog mechanism and break the `_get_implemented_frameworks()` iteration in `CrossMappingSurface`.

### Q2 — Source of truth for SOC 2 ↔ internal_control_id

**Decision: New static catalogue file `runtime/compliance/frameworks/soc2/controls.py` mirroring the ISO 27001 pattern.** Same shape: `Dict[clause_ref, Tuple[internal_control_id, description, art32_relevance]]`.

`internal_control_id` values MUST reuse the vocabulary already coined by `iso_27001/controls.py` and `pci_dss/controls.py` (e.g. `access_control`, `cryptography`, `incident_response`, `logging_monitoring`, `vulnerability_management`). Only invent new IDs when no existing ID semantically fits, and document each new ID in the mapper docstring.

**Do NOT** extend `inventory_v1.yaml` (CTRL-### vocabulary). That file is the EU AI Act / NIST AI RMF inventory and is a separate axis. Mixing axes here would create a parallel ID space and break existing ISO/PCI/GDPR mappings.

### Q3 — Fate of `rule_framework_mappings_tsc.json`

**Decision: Retain as auxiliary, NOT migrate, NOT delete.** It maps `rule_id (UCL-###)` → `TSC control_id (CC6.1)`. That is a different bridge: rules-engine-rule → SOC 2 control. The new SOC 2 mapper produces a different bridge: SOC 2 control → internal_control_id. The two are orthogonal and complementary. Engineering MUST add a one-line cross-reference comment in the new `soc2/controls.py` header noting the auxiliary file's existence and scope so future readers do not assume duplication.

### Q4 — Coverage report shape

**Decision: New artifact `CrossMappingCoverageReport` as a method on `CrossMappingSurface`, not a separate module.** It is a query mode of the existing surface, returning a frozen dataclass.

Shape (new in `runtime/compliance/cross_mapping/schema.py`):

```python
@dataclass(frozen=True)
class CrossMappingCoverageEntry:
    source_framework: ComplianceFramework
    source_control_id: str
    target_framework: ComplianceFramework
    satisfied_by: Tuple[str, ...]   # target clause_refs that share internal_control_id
    coverage_status: str            # "covered" | "partial" | "uncovered"

@dataclass(frozen=True)
class CrossMappingCoverageReport:
    source_framework: ComplianceFramework
    target_framework: ComplianceFramework
    entries: Tuple[CrossMappingCoverageEntry, ...]
    covered_count: int
    uncovered_count: int
    generated_at: str
```

New method: `CrossMappingSurface.coverage_report(source: ComplianceFramework, target: ComplianceFramework) -> CrossMappingCoverageReport`. "covered" iff ≥1 target control shares the source control's `internal_control_id`; "uncovered" iff zero. "partial" is reserved (not emitted in v1; status enum lives at the schema layer for forward extension).

### Q5 — v1 fidelity

**Decision: Common Criteria (CC1–CC9) only for v1.** Additional TSC categories (A — Availability, C — Confidentiality, PI — Processing Integrity, P — Privacy) are deferred to a follow-up ticket. v1 must include at minimum the CC6 family (logical & physical access) so the canonical "CC6.1 → A.9.x" example in the AC works end-to-end.

In-scope v1 SOC 2 clauses: CC1.x, CC2.x, CC3.x, CC4.x, CC5.x, CC6.x, CC7.x, CC8.x, CC9.x (one representative entry per sub-criterion, ~25–35 entries total — engineering's call within this floor).

Out-of-scope v1: A1.x, C1.x, PI1.x, P1.x–P8.x (deferred ticket to follow).

---

## 2. Structural Constraints for Engineering

| Constraint | Rule |
|---|---|
| Enum extension | Add `SOC_2 = "SOC_2"` to `ComplianceFramework`. Must not reorder existing values. |
| Mapper location | `runtime/compliance/frameworks/soc2/mapper.py` (new) — class `SOC2Mapper` mirroring `ISO27001Mapper` exactly. |
| Controls catalogue | `runtime/compliance/frameworks/soc2/controls.py` (new) — `SOC_2_CONTROLS` dict, same shape as `ISO_27001_CONTROLS`. |
| Catalog registration | `FrameworkCatalog.__init__` adds `ComplianceFramework.SOC_2: SOC2Mapper()`; `get_phase1_frameworks()` includes `SOC_2`; remove from `get_phase2_frameworks()` if present (it currently is not). |
| Schema docstring | Update `ComplianceFramework` enum docstring to list SOC_2 in Phase 1 block. |
| Schema additions | Add `CrossMappingCoverageEntry`, `CrossMappingCoverageReport` to `runtime/compliance/cross_mapping/schema.py`. |
| Surface extension | Add `coverage_report()` method to `CrossMappingSurface`. Reuse `_reverse_index`. No new index. |
| internal_control_id reuse | Engineering MUST audit existing `internal_control_id` values across iso_27001/pci_dss/gdpr/ccpa controls.py and reuse where semantics align. New IDs require docstring justification. |
| REST surface | `runtime/prism/rest_api.py` cross-mapping endpoint — verify SOC_2 is accepted as a `framework` query param without code changes (enum-driven). If code-level whitelist exists, add SOC_2. |
| Dashboard surface | `dashboard/src/components/prism/CrossMappingPanel.tsx` — verify the framework dropdown is enum-driven. If hardcoded, add SOC 2 option. |
| Auxiliary file | `rule_framework_mappings_tsc.json` left untouched; one-line cross-reference comment in `soc2/controls.py`. |
| CBOM contract | Add module-level docstring note in `cross_mapping/surface.py`: "BR-Rec-1 / CBOM contract: this surface is the precursor to AI CBOM control inventory. CBOM consumes `get_all_cross_mappings()` and `coverage_report()` outputs; do not duplicate in CBOM module." Implementation deferred. |
| No duplication | Do NOT introduce a parallel SOC 2 mapping table outside `soc2/controls.py`. |

---

## 3. Test Strategy (engineering writes; QA verifies)

Coverage target: 100% on all new modules and new branches.

Required test files:

1. `runtime/compliance/frameworks/soc2/tests/test_soc2_mapper.py`
   - `map_control("CC6.1")` returns expected `FrameworkControlMapping`
   - `map_control("UNKNOWN")` raises `KeyError`
   - `generate_report()` returns frozen report covering all CC families
   - `get_art32_mappings()` returns only `art32_relevance=True` entries

2. `runtime/compliance/frameworks/tests/test_framework_catalog.py` (extend)
   - `get_phase1_frameworks()` includes `SOC_2`
   - `map_control(SOC_2, "CC6.1")` succeeds; does NOT raise `NotImplementedError`

3. `runtime/compliance/cross_mapping/tests/test_cross_mapping_surface.py` (extend or new)
   - **Canonical bridge test (AC1):** `get_references(SOC_2, "CC6.1")` returns ≥1 ISO 27001 reference whose `target_control_id` starts with `"A.9"`.
   - **Reverse direction (AC2):** `get_references(ISO_27001, "A.9.1.1")` returns ≥1 SOC 2 reference whose `target_control_id` starts with `"CC"`.
   - **Coverage report:** `coverage_report(SOC_2, ISO_27001)` returns a `CrossMappingCoverageReport` with `covered_count > 0` and at least one entry where `coverage_status == "covered"`.
   - **Negative case:** A SOC 2 control with a unique `internal_control_id` not shared by ISO 27001 produces `coverage_status == "uncovered"`.

4. REST/dashboard tests: smoke test that SOC_2 is accepted as a query parameter (extend existing prism rest_api tests).

---

## 4. Acceptance Criteria for Engineering

1. `from runtime.compliance.frameworks.schema import ComplianceFramework; ComplianceFramework.SOC_2` resolves.
2. `FrameworkCatalog().map_control(ComplianceFramework.SOC_2, "CC6.1")` returns a valid `FrameworkControlMapping`.
3. `CrossMappingSurface(...).get_references(SOC_2, "CC6.1")` returns ≥1 `CrossMappingReference` to ISO 27001.
4. Reverse: `get_references(ISO_27001, <some A.9 clause>)` returns ≥1 SOC 2 reference.
5. `coverage_report(SOC_2, ISO_27001)` returns a `CrossMappingCoverageReport` whose `covered_count > 0`.
6. Pytest summary line is quoted verbatim in the implementation report; coverage on new modules == 100% (verbatim `coverage report` line).
7. REST + dashboard surface accept SOC_2 (smoke evidence in report).
8. CBOM contract docstring note present in `cross_mapping/surface.py` (line citation in report).
9. Auxiliary-file cross-reference comment present in `soc2/controls.py` header.
10. No edits to `rule_framework_mappings_tsc.json` or `inventory_v1.yaml`.

---

## 5. Out of Scope (explicit)

- A / C / PI / P TSC categories beyond CC.
- New SOC 2 enforcement modules (already exist).
- CBOM generation logic.
- Migration / retirement of `rule_framework_mappings_tsc.json`.
- New internal_control_id taxonomy in `inventory_v1.yaml`.
- UK GDPR or other framework cross-mappings.

---

## 6. Forward Extension Contract

Any future framework ticket (PCI DSS already done; EU AI Act, eIDAS, FTC, FDA pending) follows the same pattern:

1. Add enum value to `ComplianceFramework`.
2. Add `frameworks/<name>/controls.py` static dict.
3. Add `frameworks/<name>/mapper.py` mirror of `ISO27001Mapper`.
4. Register in `FrameworkCatalog._mappers` + `get_phase1_frameworks()`.
5. Reuse existing `internal_control_id` vocabulary; document any new IDs.

`CrossMappingSurface` requires zero changes when a new framework registers — by design (`_rebuild_index` iterates `get_phase1_frameworks()`).

---

## 7. Stop Condition

Engineering produces a passing test suite, 100% coverage on new modules, and an implementation report whose AC table cites file paths + line counts + quoted pytest/coverage summary lines.
