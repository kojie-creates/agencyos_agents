"""
Tests for UCL Control Criticality Tier Registry
================================================
Validates all success criteria for WQ-UNI-157.

UCL registry currently has 38 entries (T1=17, T2=19, T3=2). Constants below
reflect the authoritative registry; update them here when the registry changes.
"""

import pytest

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    BypassQuestion,
    CriticalityTier,
    UCLCriticalityEntry,
    UCL_CRITICALITY_REGISTRY,
    get_immediate_risks,
    get_tier,
    get_tier1_controls,
    is_exception_eligible,
)

# ---------------------------------------------------------------------------
# Constants — updated for WQ-UNI-176 (UCL-020), WQ-UNI-192 (UCL-021),
#             WQ-UNI-288 (UCL-030 through UCL-038)
# ---------------------------------------------------------------------------

# Total entry count: 19 original + UCL-020 + UCL-021 + UCL-027 (FRIA Validity, T2)
#                    + UCL-030 through UCL-036 (7)
#                    + UCL-037 (re-assigned from T1) + UCL-038 (re-assigned)
#                    + UCL-039 + UCL-040 + UCL-041 + UCL-042
#                    + UCL-043 + UCL-044 + UCL-045 (WQ-UNI-1000) = 38
# WQ-TEST-01: corrected 37->38; UCL-027 was present in the registry but
# missing from these fixtures (FRIA Validity, T2). Registry is authoritative.
EXPECTED_CONTROL_COUNT = 38

# Tier 1: 9 original + UCL-020 + UCL-021 + UCL-030 + UCL-031 + UCL-034
#       + UCL-040 + UCL-041 + UCL-042 = 17
EXPECTED_T1_COUNT = 17

T1_CONTROL_IDS = {
    "UCL-001",   # Content Integrity Hashing
    "UCL-002",   # Ed25519 Artifact Signing
    "UCL-006",   # HMAC Attestation Integrity
    "UCL-011",   # Admissibility Gate
    "UCL-012",   # External Grounding
    "UCL-013",   # Authority Legitimacy Gate
    "UCL-014",   # Immutable Audit Event Log
    "UCL-018",   # Drift Detection
    "UCL-019",   # Event Type Registration
    "UCL-020",   # WQ-UNI-176: Consequence Ownership Binding
    "UCL-021",   # WQ-UNI-192: Governance Plane Authorization
    "UCL-030",   # WQ-UNI-288: Region/Jurisdiction Topology Resolution
    "UCL-031",   # WQ-UNI-288: PQC Phase Satisfaction
    "UCL-034",   # WQ-UNI-288: Forbidden Algorithm Absence
    "UCL-040",   # WQ-UNI-289: DeploymentContract Mode Consistency
    "UCL-041",   # WQ-UNI-289: Region Not Permitted by DeploymentContract
    "UCL-042",   # WQ-UNI-289: Cross-Region Data Movement
}

T2_CONTROL_IDS = {
    "UCL-027",   # WQ-TEST-01: FRIA Validity (was missing from fixtures)
    "UCL-003",   # Key Rotation Policy
    "UCL-004",   # Certificate Pinning
    "UCL-005",   # Replay Attack Prevention
    "UCL-007",   # Consent Audit Trail
    "UCL-008",   # Data Minimisation Enforcement
    "UCL-010",   # Anomaly Detection
    "UCL-015",   # Non-Repudiation Binding
    "UCL-016",   # Separation of Duties
    "UCL-017",   # Circular Authority Prevention
    "UCL-032",   # WQ-UNI-288: PQC Deadline Compliance
    "UCL-033",   # WQ-UNI-288: Algorithm Compliance (Required)
    "UCL-035",   # WQ-UNI-288: Key Length Compliance
    "UCL-036",   # WQ-UNI-288: Topology Version Match
    "UCL-037",   # WQ-UNI-1000: Training Data Governance
    "UCL-038",   # WQ-UNI-1000: Technical Documentation
    "UCL-039",   # WQ-UNI-1000: Logging/Content Adequacy
    "UCL-043",   # WQ-UNI-1000: Provider/Deployer Transparency
    "UCL-044",   # WQ-UNI-1000: Technical Robustness/Cybersecurity
}

T3_CONTROL_IDS = {"UCL-009", "UCL-045"}  # Pseudonymisation, AI Literacy

ALL_CONTROL_IDS = T1_CONTROL_IDS | T2_CONTROL_IDS | T3_CONTROL_IDS


# ---------------------------------------------------------------------------
# Registry completeness
# ---------------------------------------------------------------------------

class TestRegistryCompleteness:

    def test_registry_has_30_entries(self):
        """Total entry count: 19 original + UCL-020 + UCL-021 + 9 Pillar-5/eIDAS controls."""
        assert len(UCL_CRITICALITY_REGISTRY) == EXPECTED_CONTROL_COUNT

    def test_registry_contains_all_expected_control_ids(self):
        """Every control ID in the constant sets is present in the registry."""
        actual_ids = {entry.control_id for entry in UCL_CRITICALITY_REGISTRY}
        assert actual_ids == ALL_CONTROL_IDS

    def test_no_duplicate_control_ids(self):
        ids = [entry.control_id for entry in UCL_CRITICALITY_REGISTRY]
        assert len(ids) == len(set(ids))

    def test_all_entries_are_ucl_criticality_entry_instances(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            assert isinstance(entry, UCLCriticalityEntry)


# ---------------------------------------------------------------------------
# Tier assignments
# ---------------------------------------------------------------------------

class TestTierAssignments:

    def test_tier1_controls_have_correct_tier(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.control_id in T1_CONTROL_IDS:
                assert entry.tier is CriticalityTier.T1, (
                    f"{entry.control_id} expected T1, got {entry.tier}"
                )

    def test_tier2_controls_have_correct_tier(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.control_id in T2_CONTROL_IDS:
                assert entry.tier is CriticalityTier.T2, (
                    f"{entry.control_id} expected T2, got {entry.tier}"
                )

    def test_tier3_controls_have_correct_tier(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.control_id in T3_CONTROL_IDS:
                assert entry.tier is CriticalityTier.T3, (
                    f"{entry.control_id} expected T3, got {entry.tier}"
                )

    def test_all_tier_assignments_are_exclusive(self):
        """Every control has exactly one tier assignment."""
        all_assigned = T1_CONTROL_IDS | T2_CONTROL_IDS | T3_CONTROL_IDS
        assert len(all_assigned) == EXPECTED_CONTROL_COUNT
        # No overlap between tiers
        assert T1_CONTROL_IDS & T2_CONTROL_IDS == set()
        assert T1_CONTROL_IDS & T3_CONTROL_IDS == set()
        assert T2_CONTROL_IDS & T3_CONTROL_IDS == set()


# ---------------------------------------------------------------------------
# Exception eligibility
# ---------------------------------------------------------------------------

class TestExceptionEligibility:

    def test_all_tier1_controls_are_not_exception_eligible(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T1:
                assert entry.exception_eligible is False, (
                    f"{entry.control_id} is T1 but has exception_eligible=True"
                )

    def test_all_tier2_controls_are_exception_eligible(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T2:
                assert entry.exception_eligible is True, (
                    f"{entry.control_id} is T2 but has exception_eligible=False"
                )

    def test_all_tier3_controls_are_exception_eligible(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T3:
                assert entry.exception_eligible is True, (
                    f"{entry.control_id} is T3 but has exception_eligible=False"
                )


# ---------------------------------------------------------------------------
# Determining questions
# ---------------------------------------------------------------------------

class TestDeterminingQuestions:

    def test_all_tier1_entries_have_non_empty_determining_questions(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T1:
                assert len(entry.determining_questions) > 0, (
                    f"{entry.control_id} is T1 but has empty determining_questions"
                )

    def test_all_tier1_determining_questions_are_bypass_question_instances(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T1:
                for q in entry.determining_questions:
                    assert isinstance(q, BypassQuestion), (
                        f"{entry.control_id} has invalid question type: {type(q)}"
                    )

    def test_tier2_entries_have_empty_determining_questions(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T2:
                assert entry.determining_questions == (), (
                    f"{entry.control_id} is T2 but has non-empty determining_questions"
                )

    def test_tier3_entries_have_empty_determining_questions(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            if entry.tier is CriticalityTier.T3:
                assert entry.determining_questions == (), (
                    f"{entry.control_id} is T3 but has non-empty determining_questions"
                )


# ---------------------------------------------------------------------------
# Derivation strings
# ---------------------------------------------------------------------------

class TestDerivationStrings:

    def test_all_entries_have_non_empty_derivation(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            assert entry.derivation and entry.derivation.strip(), (
                f"{entry.control_id} has empty derivation string"
            )

    def test_all_entries_have_non_empty_title(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            assert entry.title and entry.title.strip(), (
                f"{entry.control_id} has empty title"
            )


# ---------------------------------------------------------------------------
# Immediate risk flag
# ---------------------------------------------------------------------------

class TestImmediateRisk:

    def test_ucl_006_has_immediate_risk_true(self):
        ucl_006 = next(
            (e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-006"),
            None,
        )
        assert ucl_006 is not None, "UCL-006 not found in registry"
        assert ucl_006.immediate_risk is True

    def test_only_ucl_006_has_immediate_risk_true(self):
        risk_entries = [
            e for e in UCL_CRITICALITY_REGISTRY if e.immediate_risk
        ]
        assert len(risk_entries) == 1
        assert risk_entries[0].control_id == "UCL-006"


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

class TestHelperFunctions:

    def test_get_tier_returns_correct_tier_for_t1(self):
        assert get_tier("UCL-001") is CriticalityTier.T1
        assert get_tier("UCL-006") is CriticalityTier.T1
        assert get_tier("UCL-019") is CriticalityTier.T1
        assert get_tier("UCL-020") is CriticalityTier.T1  # WQ-UNI-176
        assert get_tier("UCL-021") is CriticalityTier.T1  # WQ-UNI-192
        assert get_tier("UCL-030") is CriticalityTier.T1  # WQ-UNI-288

    def test_get_tier_returns_correct_tier_for_t2(self):
        assert get_tier("UCL-003") is CriticalityTier.T2
        assert get_tier("UCL-016") is CriticalityTier.T2
        assert get_tier("UCL-032") is CriticalityTier.T2  # WQ-UNI-288
        assert get_tier("UCL-038") is CriticalityTier.T2  # Technical Documentation

    def test_get_tier_returns_correct_tier_for_t3(self):
        assert get_tier("UCL-009") is CriticalityTier.T3

    def test_get_tier_raises_key_error_for_unknown_control(self):
        with pytest.raises(KeyError):
            get_tier("UCL-999")

    def test_get_tier_raises_key_error_for_empty_string(self):
        with pytest.raises(KeyError):
            get_tier("")

    def test_is_exception_eligible_false_for_t1(self):
        for control_id in T1_CONTROL_IDS:
            assert is_exception_eligible(control_id) is False, (
                f"{control_id} should not be exception eligible"
            )

    def test_is_exception_eligible_true_for_t2(self):
        for control_id in T2_CONTROL_IDS:
            assert is_exception_eligible(control_id) is True, (
                f"{control_id} should be exception eligible"
            )

    def test_is_exception_eligible_true_for_t3(self):
        for control_id in T3_CONTROL_IDS:
            assert is_exception_eligible(control_id) is True

    def test_is_exception_eligible_raises_for_unknown_control(self):
        with pytest.raises(KeyError):
            is_exception_eligible("UCL-000")

    def test_get_tier1_controls_returns_exactly_15_entries(self):
        """17 T1 controls: 9 original + UCL-020 + UCL-021 + UCL-030 + UCL-031 + UCL-034 + UCL-040 + UCL-041 + UCL-042."""
        tier1 = get_tier1_controls()
        assert len(tier1) == EXPECTED_T1_COUNT

    def test_get_tier1_controls_all_have_tier_t1(self):
        for entry in get_tier1_controls():
            assert entry.tier is CriticalityTier.T1

    def test_get_tier1_controls_returns_expected_ids(self):
        returned_ids = {entry.control_id for entry in get_tier1_controls()}
        assert returned_ids == T1_CONTROL_IDS

    def test_get_immediate_risks_returns_ucl_006_only(self):
        risks = get_immediate_risks()
        assert len(risks) == 1
        assert risks[0].control_id == "UCL-006"


# ---------------------------------------------------------------------------
# WQ-UNI-288 new control validations
# ---------------------------------------------------------------------------

class TestPillar5Controls:

    def test_ucl_030_is_tier1_region_jurisdiction(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-030")
        assert entry.tier is CriticalityTier.T1
        assert BypassQuestion.Q2 in entry.determining_questions

    def test_ucl_031_is_tier1_pqc_phase(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-031")
        assert entry.tier is CriticalityTier.T1
        assert BypassQuestion.Q2 in entry.determining_questions

    def test_ucl_032_is_tier2_pqc_deadline(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-032")
        assert entry.tier is CriticalityTier.T2
        assert entry.exception_eligible is True

    def test_ucl_033_is_tier2_algorithm_compliance(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-033")
        assert entry.tier is CriticalityTier.T2
        assert entry.exception_eligible is True

    def test_ucl_034_is_tier1_forbidden_algorithm(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-034")
        assert entry.tier is CriticalityTier.T1
        assert BypassQuestion.Q3 in entry.determining_questions

    def test_ucl_035_is_tier2_key_length(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-035")
        assert entry.tier is CriticalityTier.T2

    def test_ucl_036_is_tier2_topology_version(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-036")
        assert entry.tier is CriticalityTier.T2

    def test_ucl_037_is_tier2_training_data_governance(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-037")
        assert entry.tier is CriticalityTier.T2
        assert entry.title == "Training Data Governance"
        assert entry.exception_eligible is True

    def test_ucl_038_is_tier2_technical_documentation(self):
        entry = next(e for e in UCL_CRITICALITY_REGISTRY if e.control_id == "UCL-038")
        assert entry.tier is CriticalityTier.T2
        assert entry.title == "Technical Documentation"


# ---------------------------------------------------------------------------
# Immutability / determinism
# ---------------------------------------------------------------------------

class TestImmutability:

    def test_registry_is_a_tuple(self):
        assert isinstance(UCL_CRITICALITY_REGISTRY, tuple)

    def test_entries_are_frozen_dataclasses(self):
        entry = UCL_CRITICALITY_REGISTRY[0]
        with pytest.raises((AttributeError, TypeError)):
            entry.tier = CriticalityTier.T2  # type: ignore[misc]

    def test_registry_length_is_stable_across_calls(self):
        assert len(UCL_CRITICALITY_REGISTRY) == len(UCL_CRITICALITY_REGISTRY)

    def test_get_tier1_controls_is_deterministic(self):
        first_call = get_tier1_controls()
        second_call = get_tier1_controls()
        assert first_call == second_call

    def test_determining_questions_is_tuple_not_list(self):
        for entry in UCL_CRITICALITY_REGISTRY:
            assert isinstance(entry.determining_questions, tuple), (
                f"{entry.control_id} determining_questions is not a tuple"
            )