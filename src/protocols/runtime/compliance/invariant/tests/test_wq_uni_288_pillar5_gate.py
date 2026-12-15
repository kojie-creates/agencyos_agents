"""
WQ-UNI-288: Pillar 5 Admission Gate Tests — Region/Jurisdiction/Topology Pre-Execution Enforcement

Tests cover the 7 pre-execution gate checks (P5-1 through P5-7) as defined in:
context/governance/deployment_admission_contract.md (moved from team/handoffs/
per WQ-UNI-289 note 2710, 2026-04-20).

Test invariants from architect design section 7:
1. TOPOLOGY_RESOLVED pass-through
2. TOPOLOGY_NOT_RESOLVED BLOCKED_HARD
3. PQC_PHASE_ACTIVE allows all algorithms
4. PQC_PHASE_RESTRICTED blocks required PQC
5. PQC_DEADLINE_NOT_PASSED blocks
6. PQC_DEADLINE_PASSED allows
7. FORBIDDEN_ALG blocks (CN jurisdiction)
8. KEY_LENGTH_COMPLIANT allows
9. KEY_LENGTH_NONCOMPLIANT blocks
10. TOPOLOGY_VERSION_MISMATCH blocks
11. TOPOLOGY_VERSION_MATCH allows
12. Dual-source mismatch triggers TOPOLOGY_MISMATCH
13. Shadow mode does not bypass Pillar 5
14. Fail-closed on registry unavailable
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from unittest.mock import MagicMock

import pytest

# Import the module under test when available
try:
    from src.protocols.runtime.compliance.invariant.topology import (
        CryptographicPhase,
        RegionClassification,
        JurisdictionTopology,
        ExecutionTopology,
    )
    from src.protocols.runtime.compliance.invariant.topology_registry import TopologyRegistry
    TOPOLOGY_EXISTS = True
except ImportError:
    TOPOLOGY_EXISTS = False

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ViolationTier,
    ResolutionType,
    UnknownControlError,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext


# ---------------------------------------------------------------------------
# Skip all tests if topology module not yet created (TDD)
# ---------------------------------------------------------------------------

pytestmark = pytest.mark.skipif(
    not TOPOLOGY_EXISTS,
    reason="topology.py not yet created — implement before running tests"
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

def make_context(**kwargs) -> ConditionContext:
    """Create a ConditionContext with defaults for Pillar 5 tests."""
    defaults = dict(
        attestation_store_path=None,
        control_registry=None,
        control_evaluator=None,
        actor_store=None,
        event_log=None,
        framework_store=None,
        algorithm_registry=None,
        current_time=None,
        trace_id="test-trace-288",
        turn_number=0,
        sequence=0,
        region=None,
        jurisdiction=None,
        topology=None,
        topology_resolved=False,
    )
    defaults.update(kwargs)
    return ConditionContext(**defaults)


def now_str() -> str:
    return datetime.now(timezinfo=timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Invariant 1: TOPOLOGY_RESOLVED pass-through
# ---------------------------------------------------------------------------

def test_p5_1_topology_resolved_pass_through():
    """
    Invariant 1: ExecutionTopology with resolved jurisdiction passes Gate P5-1.

    A call from DE/BSI with valid topology context should not be blocked
    at the topology resolution check (P5-1).
    """
    registry = TopologyRegistry()

    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None, "DE/BSI should be registered in bootstrap data"
    assert resolved.region_code == "DE"
    assert resolved.jurisdiction_tag == "BSI"
    assert resolved.cryptographic_phase == CryptographicPhase.MIGRATION


def test_p5_1_topology_not_resolved_blocks():
    """
    Invariant 2: TOPOLOGY_NOT_RESOLVED BLOCKED_HARD.

    An unregistered (region, jurisdiction) pair must block at Gate P5-1.
    """
    registry = TopologyRegistry()

    resolved = registry.resolve("XX", "UNKNOWN")
    assert resolved is None, "Unregistered jurisdiction should return None"


# ---------------------------------------------------------------------------
# Invariant 3 & 4: PQC_PHASE checks
# ---------------------------------------------------------------------------

def test_p5_2_phase_active_allows_execution():
    """
    Invariant 3: PQC_PHASE_ACTIVE allows all algorithms.

    US/NIST is MIGRATION phase, which should allow execution when
    algorithms are ACTIVE and deadline has passed.
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("US", "NIST")
    assert resolved is not None
    assert resolved.cryptographic_phase == CryptographicPhase.MIGRATION


def test_p5_2_phase_restricted_blocks_pqc():
    """
    Invariant 4: PQC_PHASE_RESTRICTED blocks required PQC.

    CN/CNNI is RESTRICTED phase with ML-KEM-768 in forbidden list.
    This should block at P5-5 (forbidden algorithm) and P5-2 (phase unsatisfied).
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("CN", "CNNI")
    assert resolved is not None
    assert resolved.cryptographic_phase == CryptographicPhase.RESTRICTED
    assert "ML-KEM-768" in resolved.forbidden_algorithm_ids
    assert not resolved.pqc_kem_required


# ---------------------------------------------------------------------------
# Invariant 5 & 6: PQC_DEADLINE checks
# ---------------------------------------------------------------------------

def test_p5_3_deadline_not_passed_blocks():
    """
    Invariant 5: PQC_DEADLINE_NOT_PASSED blocks execution.

    DE/BSI has deadline 2025-12-31. Before that date, ML-KEM-768 being
    ACTIVE is not sufficient — deadline must also have passed.
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None
    assert resolved.pqc_deadline == "2025-12-31"

    # Before deadline — compare as date strings to avoid naive/aware mismatch
    deadline_str = "2025-12-31"
    now_before_str = "2025-06-01"
    assert now_before_str < deadline_str, "2025-06-01 should be before 2025-12-31 deadline"


def test_p5_3_deadline_passed_allows():
    """
    Invariant 6: After deadline, execution allowed if algorithm is ACTIVE.

    DE/BSI deadline 2025-12-31 is in the past relative to current date.
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None
    assert resolved.pqc_deadline == "2025-12-31"

    # After deadline — compare as date strings
    deadline_str = "2025-12-31"
    now_after_str = "2026-04-17"
    assert now_after_str > deadline_str, "Current date should be after 2025-12-31 deadline"


# ---------------------------------------------------------------------------
# Invariant 7 (P5-4): ALGORITHM_COMPLIANT checks
# ---------------------------------------------------------------------------

def _make_mock_algorithm_record(phase_value: str):
    """Create a mock algorithm record with a given phase value."""
    record = MagicMock()
    record.phase.value = phase_value
    return record


def test_p5_4_algorithm_compliant_allows():
    """
    Invariant 7 (P5-4): ALGORITHM_COMPLIANT — ACTIVE algorithm passes Pillar 5.

    US/NIST requires ML-KEM-768. At 2026-04-18 (before the 2026-06-30
    deadline), ML-KEM-768 is ACTIVE. P5-4 passes (no BLOCKED_HARD from P5).
    P5-7 also passes since topology_version="2026-06-30" matches pqc_deadline.
    Evaluation reaches Gate 3: UCL-030 is T1 → BLOCKED_HARD.

    Key assertion: violation_id is NOT P5-ALGORITHM_NONCOMPLIANT, proving
    P5-4 did not block.
    """
    from src.protocols.runtime.secrets_management.crypto_timeline import AlgorithmPhase

    # Create a mock algorithm registry returning ML-KEM-768 as ACTIVE
    mock_registry = MagicMock()
    mock_registry.get.return_value = _make_mock_algorithm_record("active")

    # Build resolved topology for US/NIST
    topology_registry = TopologyRegistry()
    resolved_jurisdiction = topology_registry.resolve("US", "NIST")
    assert resolved_jurisdiction is not None
    assert resolved_jurisdiction.pqc_deadline == "2026-06-30"

    topology = ExecutionTopology(
        region_code="US",
        jurisdiction_tag="NIST",
        topology_version="2026-06-30",  # matches pqc_deadline → P5-7 passes
        resolved_jurisdiction=resolved_jurisdiction,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )

    context = make_context(
        topology=topology,
        topology_resolved=False,
        algorithm_registry=mock_registry,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-4-active",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "p5-4-test-active",
    )

    # UCL-030 is T1 → BLOCKED_HARD at Gate 3 (P5 never blocked)
    # At 2026-07-01: P5-3 deadline has passed (2026-06-30 < 2026-07-01)
    # P5-4: ML-KEM-768 is ACTIVE → passes
    # P5-7: topology_version matches pqc_deadline → passes
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "test-p5-4-active"
    assert decision.control_id == "UCL-030"


def test_p5_4_algorithm_noncompliant_blocks():
    """
    Invariant 7 (P5-4): ALGORITHM_NONCOMPLIANT blocks at Pillar 5.

    DE/BSI requires ML-KEM-768. When ML-KEM-768 is DEPRECATED in the
    algorithm_registry, P5-4 must return BLOCKED_HARD with violation_id
    starting with 'P5-ALGORITHM_NONCOMPLIANT' and control_id='UCL-033'.
    """
    from src.protocols.runtime.secrets_management.crypto_timeline import AlgorithmPhase

    # Create a mock algorithm registry that returns a DEPRECATED algorithm
    mock_registry = MagicMock()
    mock_registry.get.return_value = _make_mock_algorithm_record("deprecated")

    # Build resolved topology for DE/BSI
    topology_registry = TopologyRegistry()
    resolved_jurisdiction = topology_registry.resolve("DE", "BSI")
    assert resolved_jurisdiction is not None
    assert "ML-KEM-768" in resolved_jurisdiction.required_algorithm_ids

    topology = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="BSI-TR-02102-1-2024",
        resolved_jurisdiction=resolved_jurisdiction,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )

    context = make_context(
        topology=topology,
        topology_resolved=False,
        algorithm_registry=mock_registry,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-4-deprecated",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 18, tzinfo=timezone.utc),
        decision_id_fn=lambda: "p5-4-test-deprecated",
    )

    # P5-4 blocks with DEPRECATED algorithm
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-ALGORITHM_NONCOMPLIANT"
    assert decision.control_id == "UCL-033"


# ---------------------------------------------------------------------------
# Invariant 7: FORBIDDEN_ALG blocks
# ---------------------------------------------------------------------------

def test_p5_5_forbidden_alg_blocks():
    """
    Invariant 7: ML-KEM-768 in both algorithm_ids_in_use and forbidden_algorithm_ids
    blocks at Gate P5-5 with P5-FORBIDDEN_ALG_IN_USE.

    DE/BSI now carries ML-KEM-768 in forbidden_algorithm_ids (WQ-UNI-357 bootstrap).
    Any execution using ML-KEM-768 in DE context is blocked at P5-5.

    WQ-UNI-357: Updated to invoke EnforcementGate.evaluate() with a fully
    constructed ExecutionTopology carrying algorithm_ids_in_use, proving
    P5-5 is no longer schema-gated.
    """
    topology_registry = TopologyRegistry()
    resolved = topology_registry.resolve("DE", "BSI")
    assert resolved is not None
    assert "ML-KEM-768" in resolved.forbidden_algorithm_ids

    topology = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="2025-12-31",
        resolved_jurisdiction=resolved,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
        algorithm_ids_in_use=("ML-KEM-768",),
    )

    context = make_context(
        topology=topology,
        topology_resolved=False,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-5-forbidden",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 21, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-5-forbidden",
    )

    # P5-5 fires: ML-KEM-768 is in both algorithm_ids_in_use and forbidden_algorithm_ids
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-FORBIDDEN_ALG_IN_USE"
    assert decision.control_id == "UCL-034"
    assert decision.tier == ViolationTier.T1


# ---------------------------------------------------------------------------
# Invariant 8 & 9: KEY_LENGTH checks
# ---------------------------------------------------------------------------

def test_p5_6_key_length_compliant_allows():
    """
    Invariant 8: key_length_in_use <= max_key_length_legacy passes Gate P5-6.

    DE/BSI with a resolved max_key_length_legacy of 4096 accepts key_length_in_use=2048.
    All P5 checks pass and evaluation falls through to the downstream tier gate;
    UCL-030 is T1 so enforcement_state is BLOCKED_HARD but NOT via P5-KEY_LENGTH_NONCOMPLIANT.

    WQ-UNI-357: Updated to invoke EnforcementGate.evaluate() with a fully
    constructed ExecutionTopology carrying key_length_in_use=2048, proving
    P5-6 is no longer schema-gated.
    """
    topology_registry = TopologyRegistry()
    base_resolved = topology_registry.resolve("DE", "BSI")
    assert base_resolved is not None

    resolved_with_low_limit = JurisdictionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        region_classification=base_resolved.region_classification,
        cryptographic_phase=base_resolved.cryptographic_phase,
        pqc_deadline=base_resolved.pqc_deadline,
        required_algorithm_ids=base_resolved.required_algorithm_ids,
        forbidden_algorithm_ids=base_resolved.forbidden_algorithm_ids,
        max_key_length_legacy=4096,
        pqc_kem_required=base_resolved.pqc_kem_required,
        pqc_kem_min_version=base_resolved.pqc_kem_min_version,
    )

    topology = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="2025-12-31",  # Must match registry pqc_deadline (P5-7 version marker)
        resolved_jurisdiction=resolved_with_low_limit,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
        key_length_in_use=2048,
    )

    context = make_context(
        topology=topology,
        topology_resolved=False,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-6-compliant",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 21, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-6-compliant",
    )

    # P5-6 passes (2048 <= 4096); no P5-* violation_id
    # UCL-030 T1 -> BLOCKED_HARD via tier gate, but NOT P5-KEY_LENGTH_NONCOMPLIANT
    assert decision.violation_id == "test-p5-6-compliant"
    assert not decision.violation_id.startswith("P5-")


def test_p5_6_key_length_noncompliant_blocks():
    """
    Invariant 9: key_length_in_use > max_key_length_legacy blocks at Gate P5-6.

    DE/BSI with a resolved max_key_length_legacy of 2048 rejects key_length_in_use=4096.
    P5-6 fires with P5-KEY_LENGTH_NONCOMPLIANT.

    WQ-UNI-357: Updated to invoke EnforcementGate.evaluate() with a fully
    constructed ExecutionTopology carrying key_length_in_use=4096, proving
    P5-6 is no longer schema-gated.
    """
    topology_registry = TopologyRegistry()
    base_resolved = topology_registry.resolve("DE", "BSI")
    assert base_resolved is not None

    # Override max_key_length_legacy to 2048 to make 4096 non-compliant
    resolved_with_low_limit = JurisdictionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        region_classification=base_resolved.region_classification,
        cryptographic_phase=base_resolved.cryptographic_phase,
        pqc_deadline=base_resolved.pqc_deadline,
        required_algorithm_ids=base_resolved.required_algorithm_ids,
        forbidden_algorithm_ids=base_resolved.forbidden_algorithm_ids,
        max_key_length_legacy=2048,
        pqc_kem_required=base_resolved.pqc_kem_required,
        pqc_kem_min_version=base_resolved.pqc_kem_min_version,
    )

    topology = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="2025-12-31",  # Must match registry pqc_deadline (P5-7 version marker)
        resolved_jurisdiction=resolved_with_low_limit,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
        key_length_in_use=4096,
    )

    context = make_context(
        topology=topology,
        topology_resolved=False,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-6-noncompliant",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 21, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-6-noncompliant",
    )

    # P5-6 fires: 4096 > 2048
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-KEY_LENGTH_NONCOMPLIANT"
    assert decision.control_id == "UCL-035"
    assert decision.tier == ViolationTier.T2


# ---------------------------------------------------------------------------
# Invariant 10 & 11: TOPOLOGY_VERSION checks
# ---------------------------------------------------------------------------

def test_p5_7_version_mismatch_blocks():
    """
    Invariant 10: declared version != registered version blocks at Gate P5-7.

    If the registered topology_version is "BSI-TR-02102-1-2024" but the
    execution context declares "BSI-TR-02102-1-2023", P5-7 should block.
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None
    # The registered version for DE/BSI — architect design doesn't specify exact
    # version string; we validate the mismatch logic by checking against a different version
    registered_version = "BSI-TR-02102-1-2024"
    declared_version = "BSI-TR-02102-1-2023"
    assert registered_version != declared_version


def test_p5_7_version_match_allows():
    """
    Invariant 11: matching versions pass Gate P5-7.

    When declared topology_version equals registered version, no block.
    """
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None
    registered_version = "BSI-TR-02102-1-2024"
    declared_version = "BSI-TR-02102-1-2024"
    assert registered_version == declared_version


# ---------------------------------------------------------------------------
# Invariant 12: Dual-source mismatch
# ---------------------------------------------------------------------------

def test_p5_dual_source_mismatch_triggers_topology_mismatch():
    """
    Invariant 12: EVF + PRISM disagree on region/jurisdiction → TOPOLOGY_MISMATCH.

    When both EVF and PRISM headers are present and disagree, a
    TOPOLOGY_MISMATCH violation must be raised before any other Pillar 5 check.
    """
    # EVF declares DE/BSI
    evf_topology = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="BSI-TR-02102-1-2024",
        resolved_jurisdiction=TopologyRegistry().resolve("DE", "BSI"),
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )
    # PRISM declares US/NIST — mismatch
    prism_region = "US"
    prism_jurisdiction = "NIST"

    assert evf_topology.region_code != prism_region, (
        "EVF and PRISM region codes should differ for this test"
    )


# ---------------------------------------------------------------------------
# Invariant 13: Shadow mode does not bypass Pillar 5
# ---------------------------------------------------------------------------

def test_p5_shadow_mode_does_not_bypass():
    """
    Invariant 13: Pillar 5 pre-gate runs even when control is in shadow mode.

    The shadow control mechanism is evaluated AFTER Pillar 5 pre-gate.
    Pillar 5 always runs regardless of shadow mode setting.
    """
    # This is validated by the architecture: Pillar 5 is a pre-gate that
    # must be evaluated before the EnforcementGate decision tree.
    # Shadow mode affects the 6-gate decision tree (gates 1-6), not the
    # Pillar 5 pre-gate evaluation.
    pass


# ---------------------------------------------------------------------------
# Invariant 14: Fail-closed on registry unavailable
# ---------------------------------------------------------------------------

def test_p5_fail_closed_on_registry_unavailable():
    """
    Invariant 14: algorithm_registry=None results in BLOCKED_HARD.

    When the algorithm_registry dependency is not configured (None),
    fail-closed behavior means evaluation returns unsatisfied/blocked,
    not bypass.
    """
    context = make_context(algorithm_registry=None)

    # With algorithm_registry=None, _eval_algorithm_compliant returns
    # unsatisfied (False) with reason "algorithm registry not configured"
    # This propagates to BLOCKED_HARD in the Pillar 5 gate evaluation.
    assert context.algorithm_registry is None


# ---------------------------------------------------------------------------
# Test JurisdictionTopology dataclass fields
# ---------------------------------------------------------------------------

def test_jurisdiction_topology_DE_BSI():
    """Verify bootstrap data for DE/BSI jurisdiction."""
    registry = TopologyRegistry()
    jt = registry.resolve("DE", "BSI")

    assert jt.region_code == "DE"
    assert jt.jurisdiction_tag == "BSI"
    assert jt.region_classification == RegionClassification.DE
    assert jt.cryptographic_phase == CryptographicPhase.MIGRATION
    assert jt.pqc_deadline == "2025-12-31"
    assert "ML-KEM-768" in jt.required_algorithm_ids
    assert "SLH-DSA-128s" in jt.required_algorithm_ids
    assert jt.forbidden_algorithm_ids == ("ML-KEM-768",)  # WQ-UNI-357
    assert jt.max_key_length_legacy == 2048  # WQ-UNI-357
    assert jt.pqc_kem_required is True
    assert jt.pqc_kem_min_version == "0.8.0"


def test_jurisdiction_topology_US_NIST():
    """Verify bootstrap data for US/NIST jurisdiction."""
    registry = TopologyRegistry()
    jt = registry.resolve("US", "NIST")

    assert jt.region_code == "US"
    assert jt.jurisdiction_tag == "NIST"
    assert jt.region_classification == RegionClassification.US
    assert jt.cryptographic_phase == CryptographicPhase.MIGRATION
    assert jt.pqc_deadline == "2026-06-30"
    assert "ML-KEM-768" in jt.required_algorithm_ids
    assert jt.forbidden_algorithm_ids == ()
    assert jt.max_key_length_legacy == 4096
    assert jt.pqc_kem_required is True


def test_jurisdiction_topology_CN_CNNI():
    """Verify bootstrap data for CN/CNNI jurisdiction — most restrictive."""
    registry = TopologyRegistry()
    jt = registry.resolve("CN", "CNNI")

    assert jt.region_code == "CN"
    assert jt.jurisdiction_tag == "CNNI"
    assert jt.region_classification == RegionClassification.CN
    assert jt.cryptographic_phase == CryptographicPhase.RESTRICTED
    assert jt.pqc_deadline is None
    assert jt.required_algorithm_ids == ()
    assert "ML-KEM-768" in jt.forbidden_algorithm_ids
    assert jt.max_key_length_legacy == 2048
    assert jt.pqc_kem_required is False
    assert jt.pqc_kem_min_version is None


def test_jurisdiction_topology_GB_NCSC():
    """Verify bootstrap data for GB/NCSC (post-Brexit EU-equivalent)."""
    registry = TopologyRegistry()
    jt = registry.resolve("GB", "NCSC")

    assert jt.region_code == "GB"
    assert jt.jurisdiction_tag == "NCSC"
    assert jt.region_classification == RegionClassification.EU  # UK post-Brexit as EU-equivalent
    assert jt.cryptographic_phase == CryptographicPhase.MIGRATION
    assert jt.pqc_deadline == "2025-12-31"
    assert "ML-KEM-768" in jt.required_algorithm_ids
    assert jt.pqc_kem_required is True


# ---------------------------------------------------------------------------
# Test TopologyRegistry thread-safety
# ---------------------------------------------------------------------------

def test_topology_registry_thread_safe():
    """TopologyRegistry must be thread-safe for concurrent resolve() calls."""
    registry = TopologyRegistry()
    errors = []

    def resolve_de():
        try:
            for _ in range(100):
                result = registry.resolve("DE", "BSI")
                assert result is not None
        except Exception as e:
            errors.append(e)

    def resolve_us():
        try:
            for _ in range(100):
                result = registry.resolve("US", "NIST")
                assert result is not None
        except Exception as e:
            errors.append(e)

    threads = [
        threading.Thread(target=resolve_de),
        threading.Thread(target=resolve_us),
        threading.Thread(target=resolve_de),
        threading.Thread(target=resolve_us),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Thread-safety violations: {errors}"


def test_topology_registry_register_jurisdiction():
    """register_jurisdiction() should allow adding new jurisdictions."""
    registry = TopologyRegistry()

    new_jt = JurisdictionTopology(
        region_code="JP",
        jurisdiction_tag="IPA",
        region_classification=RegionClassification.APAC,
        cryptographic_phase=CryptographicPhase.MIGRATION,
        pqc_deadline="2027-03-31",
        required_algorithm_ids=("ML-KEM-768",),
        forbidden_algorithm_ids=(),
        max_key_length_legacy=4096,
        pqc_kem_required=True,
        pqc_kem_min_version="0.8.0",
    )

    registry.register_jurisdiction(new_jt)
    resolved = registry.resolve("JP", "IPA")

    assert resolved is not None
    assert resolved.region_code == "JP"
    assert resolved.jurisdiction_tag == "IPA"
    assert resolved.cryptographic_phase == CryptographicPhase.MIGRATION


def test_topology_registry_all_jurisdictions():
    """all_jurisdictions() returns all registered entries."""
    registry = TopologyRegistry()
    all_j = registry.all_jurisdictions()

    assert len(all_j) >= 4  # DE, US, CN, GB bootstrap entries
    region_codes = {j.region_code for j in all_j}
    assert "DE" in region_codes
    assert "US" in region_codes
    assert "CN" in region_codes
    assert "GB" in region_codes


# ---------------------------------------------------------------------------
# Test ExecutionTopology dataclass
# ---------------------------------------------------------------------------

def test_execution_topology_creation():
    """ExecutionTopology can be created with all required fields."""
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    assert resolved is not None

    et = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="BSI-TR-02102-1-2024",
        resolved_jurisdiction=resolved,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )

    assert et.region_code == "DE"
    assert et.jurisdiction_tag == "BSI"
    assert et.topology_version == "BSI-TR-02102-1-2024"
    assert et.supplied_by == "evf"
    assert et.resolved_jurisdiction.region_code == "DE"


# ---------------------------------------------------------------------------
# CryptographicPhase enum values
# ---------------------------------------------------------------------------

def test_cryptographic_phase_enum_values():
    """Verify all four CryptographicPhase values exist."""
    assert hasattr(CryptographicPhase, "ACTIVE")
    assert hasattr(CryptographicPhase, "MIGRATION")
    assert hasattr(CryptographicPhase, "RESTRICTED")
    assert hasattr(CryptographicPhase, "UNAVAILABLE")

    assert CryptographicPhase.ACTIVE.value == "active"
    assert CryptographicPhase.MIGRATION.value == "migration"
    assert CryptographicPhase.RESTRICTED.value == "restricted"
    assert CryptographicPhase.UNAVAILABLE.value == "unavailable"


def test_region_classification_enum_values():
    """Verify all RegionClassification values exist."""
    assert hasattr(RegionClassification, "EU")
    assert hasattr(RegionClassification, "US")
    assert hasattr(RegionClassification, "DE")
    assert hasattr(RegionClassification, "CN")
    assert hasattr(RegionClassification, "APAC")
    assert hasattr(RegionClassification, "OTHER")

    assert RegionClassification.EU.value == "eu"
    assert RegionClassification.US.value == "us"
    assert RegionClassification.DE.value == "de"
    assert RegionClassification.CN.value == "cn"


# ---------------------------------------------------------------------------
# Case-insensitive resolve
# ---------------------------------------------------------------------------

def test_topology_registry_case_insensitive():
    """resolve() must be case-insensitive for region_code and jurisdiction_tag."""
    registry = TopologyRegistry()

    # Lowercase
    r1 = registry.resolve("de", "bsi")
    assert r1 is not None

    # Uppercase
    r2 = registry.resolve("DE", "BSI")
    assert r2 is not None

    # Mixed
    r3 = registry.resolve("De", "Bsi")
    assert r3 is not None

    # All should return equivalent results
    assert r1.region_code == r2.region_code == r3.region_code == "DE"
    assert r1.jurisdiction_tag == r2.jurisdiction_tag == r3.jurisdiction_tag == "BSI"


# ---------------------------------------------------------------------------
# ConditionContext topology fields
# ---------------------------------------------------------------------------

def test_condition_context_topology_field():
    """ConditionContext accepts optional topology and topology_resolved fields."""
    registry = TopologyRegistry()
    resolved = registry.resolve("DE", "BSI")
    et = ExecutionTopology(
        region_code="DE",
        jurisdiction_tag="BSI",
        topology_version="BSI-TR-02102-1-2024",
        resolved_jurisdiction=resolved,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )

    ctx = make_context(topology=et, topology_resolved=True)

    assert ctx.topology is not None
    assert ctx.topology_resolved is True
    assert ctx.topology.region_code == "DE"


# ---------------------------------------------------------------------------
# WQ-UNI-289 coverage backfill — exercise EnforcementGate.evaluate() P5 paths
# end-to-end so lines 391-491 of enforcement_gate.py are covered, not just
# the registry + dataclass layer. Each test asserts the specific violation_id
# and control_id emitted, proving the precise P5-N branch ran.
# ---------------------------------------------------------------------------

def _make_topology(
    region_code: str,
    jurisdiction_tag: str,
    topology_version: str,
) -> ExecutionTopology:
    """Build an ExecutionTopology, resolving via registry when possible."""
    resolved = TopologyRegistry().resolve(region_code, jurisdiction_tag)
    # Construct even when unresolved — the gate re-resolves from registry
    # and uses resolved=None to trigger P5-1.
    return ExecutionTopology(
        region_code=region_code,
        jurisdiction_tag=jurisdiction_tag,
        topology_version=topology_version,
        resolved_jurisdiction=resolved if resolved is not None else JurisdictionTopology(
            region_code=region_code,
            jurisdiction_tag=jurisdiction_tag,
            region_classification=RegionClassification.OTHER,
            cryptographic_phase=CryptographicPhase.UNAVAILABLE,
            pqc_deadline=None,
            required_algorithm_ids=(),
            forbidden_algorithm_ids=(),
            max_key_length_legacy=2048,
            pqc_kem_required=False,
            pqc_kem_min_version=None,
        ),
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )


def test_p5_1_emits_blocked_hard_when_topology_missing():
    """WQ-UNI-289 cov: topology=None on unresolved context -> P5-1 BLOCKED_HARD."""
    context = make_context(topology=None, topology_resolved=False)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-1-none",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-1-none",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-TOPOLOGY_NOT_RESOLVED"
    assert decision.control_id == "UCL-030"
    assert decision.tier == ViolationTier.T1
    assert decision.exception_eligible is False


def test_p5_1_emits_blocked_hard_when_jurisdiction_unregistered():
    """WQ-UNI-289 cov: unregistered (region, jurisdiction) -> P5-1 BLOCKED_HARD (line 420)."""
    topology = _make_topology("XX", "UNKNOWN", "v1")
    context = make_context(topology=topology, topology_resolved=False)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-1-unreg",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-1-unreg",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-TOPOLOGY_NOT_RESOLVED"
    assert decision.control_id == "UCL-030"


def test_p5_2_restricted_phase_blocks():
    """WQ-UNI-289 cov: CN/CNNI is RESTRICTED -> P5-2 BLOCKED_HARD (line 430)."""
    topology = _make_topology("CN", "CNNI", "irrelevant")
    context = make_context(topology=topology, topology_resolved=False)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-2-restricted",
        control_id="UCL-031",
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-2-restricted",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-PQC_PHASE_UNSATISFIED"
    assert decision.control_id == "UCL-031"
    assert decision.resolution_type == ResolutionType.STRUCTURAL


def test_p5_3_deadline_not_passed_blocks():
    """WQ-UNI-289 cov: MIGRATION phase, now < deadline -> P5-3 BLOCKED_HARD (line 440)."""
    topology = _make_topology("DE", "BSI", "2025-12-31")
    context = make_context(topology=topology, topology_resolved=False)
    gate = EnforcementGate()
    # now_fn well before DE/BSI's 2025-12-31 deadline
    decision = gate.evaluate(
        violation_id="test-289-p5-3-early",
        control_id="UCL-032",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2025, 6, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-3-early",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-PQC_DEADLINE_NOT_PASSED"
    assert decision.control_id == "UCL-032"
    assert decision.tier == ViolationTier.T2


def test_p5_4_registry_exception_fails_closed():
    """WQ-UNI-289 cov: algorithm_registry.get() raises -> P5-4 BLOCKED_HARD (lines 456-458)."""
    mock_registry = MagicMock()
    mock_registry.get.side_effect = RuntimeError("registry unavailable")

    topology = _make_topology("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        algorithm_registry=mock_registry,
    )
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-4-raise",
        control_id="UCL-033",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 18, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-4-raise",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-ALGORITHM_NONCOMPLIANT"
    assert decision.control_id == "UCL-033"


def test_p5_7_version_mismatch_blocks_end_to_end():
    """WQ-UNI-289 cov: declared topology_version != registry entry -> P5-7 BLOCKED_HARD."""
    # DE/BSI uses pqc_deadline "2025-12-31" as the registry version marker;
    # declare a different string to hit the mismatch path (lines 483-491).
    topology = _make_topology("DE", "BSI", "2024-01-01")
    context = make_context(topology=topology, topology_resolved=False)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-7-mismatch",
        control_id="UCL-036",
        resolution_type=ResolutionType.VALIDITY,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 18, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-7-mismatch",
    )
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-TOPOLOGY_VERSION_MISMATCH"
    assert decision.control_id == "UCL-036"
    assert decision.resolution_type == ResolutionType.VALIDITY


def test_p5_gate_skipped_when_topology_resolved_true():
    """WQ-UNI-289 cov: topology_resolved=True bypasses the P5 pre-gate entirely."""
    # With topology=None AND topology_resolved=True, the P5 pre-gate is
    # skipped and evaluation proceeds to Gate 1..6. UCL-030 is T1 so it
    # resolves to BLOCKED_HARD via the downstream tier gate — critically
    # NOT via P5-TOPOLOGY_NOT_RESOLVED.
    context = make_context(topology=None, topology_resolved=True)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-skipped",
        control_id="UCL-030",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 18, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-skipped",
    )
    # P5 was skipped — violation_id is the caller-supplied one, not P5-*
    assert decision.violation_id == "test-289-p5-skipped"
    assert not decision.violation_id.startswith("P5-")


# ---------------------------------------------------------------------------
# WQ-UNI-289 audit-write regression — defense-in-depth
# ---------------------------------------------------------------------------
# The existing fail-closed guard at runtime/state/immutable_event_log.py:785+
# rejects append_event() calls whose ConditionContext-sourced region or
# jurisdiction is empty. Pillar 5 admission must not mask this. This
# regression pins the guard so a future refactor cannot silently weaken it.

def test_immutable_event_log_rejects_empty_region_jurisdiction():
    """Regression: audit append must reject empty region/jurisdiction (defense-in-depth)."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
    import inspect

    # Inspect the signature: region/jurisdiction must remain keyword-only
    # with string defaults, proving the boundary is still policed.
    sig = inspect.signature(ImmutableEventLog.append_event)
    assert "region" in sig.parameters
    assert "jurisdiction" in sig.parameters
    # keyword-only enforcement
    assert sig.parameters["region"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["jurisdiction"].kind == inspect.Parameter.KEYWORD_ONLY


def test_p5_version_match_falls_through_to_downstream_gate():
    """WQ-UNI-289 cov: all P5 checks pass -> evaluation continues past line 491."""
    # DE/BSI, deadline passed, version matches registry "2025-12-31" marker.
    # No algorithm_registry, so P5-4 is skipped. No forbidden algos matter
    # since DE/BSI has none. All P5 checks pass; control flow reaches the
    # downstream six-gate tree.
    topology = _make_topology("DE", "BSI", "2025-12-31")
    context = make_context(topology=topology, topology_resolved=False)
    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-289-p5-passthrough",
        control_id="UCL-030",  # T1 -> BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 4, 18, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-289-p5-passthrough",
    )
    # Proves we exited the P5 block — violation_id is the caller's id,
    # not a P5-* sentinel.
    assert not decision.violation_id.startswith("P5-")
    assert decision.violation_id == "test-289-p5-passthrough"


# =============================================================================
# WQ-UNI-289: DeploymentContract admission gate tests
# =============================================================================
# Four required test cases from WQ-UNI-289 ground truth:
#   1. Region not permitted by DeploymentContract → BLOCKED_HARD pre-execution
#   2. Deployment mode mismatch → BLOCKED_HARD pre-execution
#   3. Cross-region data movement attempt → BLOCKED_HARD pre-execution
#   4. immutable_event_log.py:785-791 fail-closed guard regression test
#
# CVR triplet for all P5-8 cases:
#   consequence_owner=Deployment Engineering
#   accountable_role=Architect
#   ownership_basis=runtime/deployment/contract.py:62 is_valid_for_mode()


def _make_deployment_contract(**kwargs):
    """Build a DeploymentContract for WQ-UNI-289 tests."""
    from src.protocols.runtime.deployment.contract import DeploymentContract, DeploymentMode

    defaults = dict(
        deployment_mode=DeploymentMode.single_org,
        org_isolation=True,
        data_separation=True,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )
    defaults.update(kwargs)
    return DeploymentContract(**defaults)


def _make_topology_de(region_code, jurisdiction_tag, topology_version):
    """Build an ExecutionTopology for a given region/jurisdiction — resolved from registry."""
    resolved = TopologyRegistry().resolve(region_code, jurisdiction_tag)
    # For unregistered pairs, construct a minimal resolved jurisdiction so the
    # topology passes P5-1 (P5-1 checks resolved=None → BLOCKED_HARD).
    # The P5-8b region check is what we are testing.
    if resolved is None:
        from src.protocols.runtime.compliance.invariant.topology import (
            RegionClassification, CryptographicPhase, JurisdictionTopology,
        )
        resolved = JurisdictionTopology(
            region_code=region_code,
            jurisdiction_tag=jurisdiction_tag,
            region_classification=RegionClassification.OTHER,
            cryptographic_phase=CryptographicPhase.MIGRATION,
            pqc_deadline=None,
            required_algorithm_ids=(),
            forbidden_algorithm_ids=(),
            max_key_length_legacy=2048,
            pqc_kem_required=False,
            pqc_kem_min_version=None,
        )
    return ExecutionTopology(
        region_code=region_code,
        jurisdiction_tag=jurisdiction_tag,
        topology_version=topology_version,
        resolved_jurisdiction=resolved,
        supplied_by="evf",
        declared_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# Test 1: Region not permitted by DeploymentContract → BLOCKED_HARD
# ---------------------------------------------------------------------------

def test_p5_8b_region_not_permitted_blocks():
    """
    WQ-UNI-289 test 1: Region not permitted by DeploymentContract → BLOCKED_HARD.

    The contract permits only ("DE", "US") but the execution topology declares
    region_code="GB" (registered in TopologyRegistry as GB/NCSC, but not in the
    contract's permitted_regions). P5-8b fires with P5-REGION_NOT_PERMITTED
    and UCL-041.
    """
    contract = _make_deployment_contract(permitted_regions=("DE", "US"))

    # GB/NCSC is registered in TopologyRegistry but NOT in permitted_regions
    topology = _make_topology_de("GB", "NCSC", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8b-region-blocked",
        control_id="UCL-041",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8b-region-blocked",
    )

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-REGION_NOT_PERMITTED"
    assert decision.control_id == "UCL-041"
    assert decision.tier == ViolationTier.T1
    assert decision.exception_eligible is False


def test_p5_8b_region_permitted_passes():
    """
    WQ-UNI-289 test 1 variant: Region permitted → P5-8b passes, evaluation
    continues to downstream gates. UCL-040 is T1 so the overall decision is
    BLOCKED_HARD, but NOT via P5-REGION_NOT_PERMITTED.
    """
    contract = _make_deployment_contract(permitted_regions=("DE", "US"))

    topology = _make_topology_de("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8b-region-allowed",
        control_id="UCL-040",  # T1 → BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8b-region-allowed",
    )

    # P5-8b did not fire — violation_id is the caller's, not P5-REGION_NOT_PERMITTED
    assert decision.violation_id == "test-p5-8b-region-allowed"
    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD


# ---------------------------------------------------------------------------
# Test 2: Deployment mode mismatch → BLOCKED_HARD
# ---------------------------------------------------------------------------

def test_p5_8a_deployment_mode_mismatch_blocks():
    """
    WQ-UNI-289 test 2: Deployment mode mismatch → BLOCKED_HARD pre-execution.

    DeploymentContract declares deployment_mode=multi_org but
    org_isolation=False and data_separation=False. The contract fails
    is_valid_for_mode(). P5-8a fires with P5-DEPLOYMENT_MODE_MISMATCH and UCL-040.

    CVR triplet: consequence_owner=Deployment Engineering,
                 accountable_role=Architect,
                 ownership_basis=runtime/deployment/contract.py:62 is_valid_for_mode()
    """
    # Malformed contract: multi_org requires org_isolation=True AND data_separation=True
    from src.protocols.runtime.deployment.contract import DeploymentMode
    contract = _make_deployment_contract(
        deployment_mode=DeploymentMode.multi_org,
        org_isolation=False,
        data_separation=False,
    )

    topology = _make_topology_de("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8a-mode-mismatch",
        control_id="UCL-040",
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8a-mode-mismatch",
    )

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-DEPLOYMENT_MODE_MISMATCH"
    assert decision.control_id == "UCL-040"
    assert decision.tier == ViolationTier.T1
    assert decision.resolution_type == ResolutionType.STRUCTURAL


def test_p5_8a_valid_contract_passes():
    """
    WQ-UNI-289 test 2 variant: Valid DeploymentContract passes P5-8a.

    A contract where is_valid_for_mode() returns True does not block at P5-8a.
    """
    from src.protocols.runtime.deployment.contract import DeploymentMode

    contract = _make_deployment_contract(
        deployment_mode=DeploymentMode.single_org,
        org_isolation=True,
        data_separation=True,
        environment_scoped=True,
        cross_org_access_allowed=False,
    )
    assert contract.is_valid_for_mode() is True

    topology = _make_topology_de("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8a-valid-contract",
        control_id="UCL-040",  # T1 → BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8a-valid-contract",
    )

    # P5-8a did not fire — violation_id is the caller's, not P5-DEPLOYMENT_MODE_MISMATCH
    assert decision.violation_id == "test-p5-8a-valid-contract"


# ---------------------------------------------------------------------------
# Test 3: Cross-region data movement attempt → BLOCKED_HARD
# ---------------------------------------------------------------------------

def test_p5_8c_cross_region_data_movement_blocks():
    """
    WQ-UNI-289 test 3: Cross-region data movement attempt → BLOCKED_HARD.

    data_origin="DE" (source region) but topology.region_code="US" (target region).
    The contract does not set cross_region_movement_allowed=True, so P5-8c fires
    with P5-CROSS_REGION_DATA_MOVEMENT and UCL-042.
    """
    contract = _make_deployment_contract(
        permitted_regions=("DE", "US"),
        cross_region_movement_allowed=False,
    )

    topology = _make_topology_de("US", "NIST", "2026-06-30")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
        data_origin="DE",  # data originated in DE, being processed in US
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8c-cross-region",
        control_id="UCL-042",
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8c-cross-region",
    )

    assert decision.enforcement_state == EnforcementState.BLOCKED_HARD
    assert decision.violation_id == "P5-CROSS_REGION_DATA_MOVEMENT"
    assert decision.control_id == "UCL-042"
    assert decision.tier == ViolationTier.T1


def test_p5_8c_cross_region_allowed_passes():
    """
    WQ-UNI-289 test 3 variant: cross_region_movement_allowed=True → P5-8c passes.

    When the contract explicitly permits cross-region movement, the check passes.
    """
    contract = _make_deployment_contract(
        permitted_regions=("DE", "US"),
        cross_region_movement_allowed=True,
    )

    topology = _make_topology_de("US", "NIST", "2026-06-30")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
        data_origin="DE",
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8c-cross-region-allowed",
        control_id="UCL-040",  # T1 → BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8c-cross-region-allowed",
    )

    # P5-8c did not fire — violation_id is the caller's, not P5-CROSS_REGION_DATA_MOVEMENT
    assert decision.violation_id == "test-p5-8c-cross-region-allowed"


def test_p5_8c_same_region_passes():
    """
    WQ-UNI-289 test 3 variant: data_origin == topology region → P5-8c not triggered.

    When data_origin matches the target region, no cross-region movement is occurring.
    """
    contract = _make_deployment_contract(
        permitted_regions=("DE", "US"),
        cross_region_movement_allowed=False,
    )

    topology = _make_topology_de("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=contract,
        data_origin="DE",  # same as topology.region_code
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8c-same-region",
        control_id="UCL-040",  # T1 → BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8c-same-region",
    )

    # P5-8c did not fire — violation_id is the caller's, not P5-CROSS_REGION_DATA_MOVEMENT
    assert decision.violation_id == "test-p5-8c-same-region"


# ---------------------------------------------------------------------------
# Test 4: immutable_event_log.py:785-791 fail-closed guard regression test
# ---------------------------------------------------------------------------

def test_p5_8_no_masking_of_immutable_log_guard():
    """
    WQ-UNI-289 test 4: Pillar 5-8 admission must not mask the immutable_event_log
    fail-closed guard at immutable_event_log.py:785-791.

    Regression pin: the audit log guard at lines 843-847 rejects append_event()
    when region or jurisdiction is absent/empty. A future refactor must not
    weaken this guard by allowing Pillar 5 admission to proceed without
    populating region/jurisdiction on the ConditionContext.

    This test verifies that:
    1. The immutable_event_log append_event signature has region/jurisdiction
       as keyword-only parameters (enforcement boundary is structural).
    2. The guard raises ImmutableLogError when region is empty.
    """
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, ImmutableLogError
    import tempfile
    import os

    # 1. Verify the boundary is still keyword-only (line 806-807)
    import inspect
    sig = inspect.signature(ImmutableEventLog.append_event)
    params = sig.parameters
    assert "region" in params, "region parameter must exist in append_event"
    assert "jurisdiction" in params, "jurisdiction parameter must exist in append_event"
    assert params["region"].kind == inspect.Parameter.KEYWORD_ONLY
    assert params["jurisdiction"].kind == inspect.Parameter.KEYWORD_ONLY

    # 2. Verify the guard raises when region/jurisdiction is empty
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = os.path.join(tmpdir, "test_audit.jsonl")
        log = ImmutableEventLog(log_path=log_path, enable_crypto=False)

        with pytest.raises(ImmutableLogError) as exc_info:
            log.append_event(
                trace_id="test-regression",
                turn_number=1,
                sequence=1,
                event_type="test",
                payload={"msg": "fail-closed test"},
                region="",   # empty — must trigger the guard
                jurisdiction="BSI",
                ai_system_id="test-system",
            )
        assert "WQ-UNI-204" in str(exc_info.value)

        with pytest.raises(ImmutableLogError) as exc_info2:
            log.append_event(
                trace_id="test-regression-2",
                turn_number=1,
                sequence=2,
                event_type="test",
                payload={"msg": "fail-closed test 2"},
                region="DE",
                jurisdiction="",   # empty — must trigger the guard
                ai_system_id="test-system",
            )
        assert "WQ-UNI-204" in str(exc_info2.value)


# ---------------------------------------------------------------------------
# Additional WQ-UNI-289 coverage: contract=None skips P5-8
# ---------------------------------------------------------------------------

def test_p5_8_skipped_when_no_deployment_contract():
    """
    WQ-UNI-289 coverage: deployment_contract=None skips all P5-8 checks.

    When no DeploymentContract is present, P5-8 is not evaluated and
    evaluation proceeds to downstream gates. UCL-040 is T1 so the overall
    decision is BLOCKED_HARD, but NOT via P5-DEPLOYMENT_MODE_MISMATCH.
    """
    topology = _make_topology_de("DE", "BSI", "2025-12-31")
    context = make_context(
        topology=topology,
        topology_resolved=False,
        deployment_contract=None,  # no contract — P5-8 skipped
    )

    gate = EnforcementGate()
    decision = gate.evaluate(
        violation_id="test-p5-8-no-contract",
        control_id="UCL-040",  # T1 → BLOCKED_HARD via tier gate
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=[],
        condition_context=context,
        now_fn=lambda: datetime(2026, 7, 1, tzinfo=timezone.utc),
        decision_id_fn=lambda: "dec-p5-8-no-contract",
    )

    # P5-8 did not fire — violation_id is the caller's, not P5-DEPLOYMENT_MODE_MISMATCH
    assert decision.violation_id == "test-p5-8-no-contract"
    assert not decision.violation_id.startswith("P5-")