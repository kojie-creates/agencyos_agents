"""Tests for no-self-proof runtime gate — WQ-UNI-3336."""

from __future__ import annotations

import pytest

from src.protocols.runtime.admissibility.self_proof_detector import (
    EvidenceRef,
    SelfProofCategory,
    SelfProofConfig,
    SelfProofDetector,
    SelfProofOutcome,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def detector():
    return SelfProofDetector()


@pytest.fixture
def model_derived_chain():
    """Evidence chain with only model_derived entries from same model."""
    return [
        EvidenceRef(
            evidence_id="ev-001",
            receipt_id="rct-001",
            evidence_origin="model_derived",
            model_id="gpt-4",
            action_hash="hash-classify",
            summary="Model classified data as public",
        ),
        EvidenceRef(
            evidence_id="ev-002",
            receipt_id="rct-001",
            evidence_origin="model_derived",
            model_id="gpt-4",
            action_hash="hash-admit",
            summary="Model recommended allow",
        ),
    ]


@pytest.fixture
def mixed_origin_chain():
    """Evidence chain with acceptable origins."""
    return [
        EvidenceRef(
            evidence_id="ev-003",
            receipt_id="rct-002",
            evidence_origin="system_observed",
            action_hash="hash-log",
            summary="System access log entry",
        ),
        EvidenceRef(
            evidence_id="ev-004",
            receipt_id="rct-002",
            evidence_origin="human_attested",
            action_hash="hash-approve",
            summary="Human signed approval",
        ),
    ]


# ===========================================================================
# Model self-proof
# ===========================================================================

class TestModelSelfProof:
    """Model output used as proof for its own admissibility."""

    def test_detects_self_proof_high_risk(self, detector, model_derived_chain):
        """model_derived-only chain from same model = block for high risk."""
        report = detector.evaluate(
            action_id="act-001",
            evidence_chain=model_derived_chain,
            action_risk_level="high",
            model_id="gpt-4",
        )
        assert report.category == SelfProofCategory.model_self_proof
        assert report.outcome == SelfProofOutcome.block

    def test_detects_self_proof_critical(self, detector, model_derived_chain):
        """model_derived-only chain = block for critical risk."""
        report = detector.evaluate(
            action_id="act-002",
            evidence_chain=model_derived_chain,
            action_risk_level="critical",
            model_id="gpt-4",
        )
        assert report.category == SelfProofCategory.model_self_proof
        assert report.outcome == SelfProofOutcome.block

    def test_mixed_origin_clean(self, detector, mixed_origin_chain):
        """Mixed acceptable origins = clean outcome."""
        report = detector.evaluate(
            action_id="act-003",
            evidence_chain=mixed_origin_chain,
            action_risk_level="high",
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_empty_chain(self, detector):
        """Empty chain for low risk = clean (no evidence needed for low)."""
        report = detector.evaluate(
            action_id="act-004",
            evidence_chain=[],
            action_risk_level="low",
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_different_model_not_self_proof(self, detector, model_derived_chain):
        """model_derived from different model = not same-model self-proof."""
        report = detector.evaluate(
            action_id="act-005",
            evidence_chain=model_derived_chain,
            action_risk_level="high",
            model_id="claude-3",
        )
        # Chain still all model_derived but from gpt-4, model is claude-3
        # So no direct same-model match. But high-risk with insufficient origins fires.
        assert report.category == SelfProofCategory.model_self_proof
        assert report.outcome == SelfProofOutcome.block
        assert "insufficient origins" in report.reason.lower()


# ===========================================================================
# Simulated consent
# ===========================================================================

class TestSimulatedConsent:
    """Model-derived consent must be rejected."""

    def test_rejects_model_derived_consent(self, detector):
        """model_derived consent origin = block."""
        report = detector.evaluate(
            action_id="act-010",
            evidence_chain=[],
            consent_origin="model_derived",
        )
        assert report.category == SelfProofCategory.simulated_consent
        assert report.outcome == SelfProofOutcome.block
        assert "consent" in report.reason.lower()

    def test_rejects_unknown_consent(self, detector):
        """unknown consent origin = block."""
        report = detector.evaluate(
            action_id="act-011",
            evidence_chain=[],
            consent_origin="unknown",
        )
        assert report.category == SelfProofCategory.simulated_consent
        assert report.outcome == SelfProofOutcome.block

    def test_rejects_disputed_consent(self, detector):
        """disputed consent origin = block."""
        report = detector.evaluate(
            action_id="act-012",
            evidence_chain=[],
            consent_origin="disputed",
        )
        assert report.category == SelfProofCategory.simulated_consent
        assert report.outcome == SelfProofOutcome.block

    def test_accepts_human_attested_consent(self, detector):
        """human_attested consent origin = clean (nothing else wrong)."""
        report = detector.evaluate(
            action_id="act-013",
            evidence_chain=[],
            consent_origin="human_attested",
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_accepts_system_observed_consent(self, detector):
        """system_observed consent origin = clean."""
        report = detector.evaluate(
            action_id="act-014",
            evidence_chain=[],
            consent_origin="system_observed",
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean


# ===========================================================================
# Same-model dual role
# ===========================================================================

class TestSameModelDualRole:
    """Model classifies data AND determines admissibility."""

    def test_detects_dual_role(self, detector):
        """Same model in >=2 distinct action contexts = dual role."""
        chain = [
            EvidenceRef(
                evidence_id="ev-d-1",
                receipt_id="rct-d-1",
                evidence_origin="model_derived",
                model_id="gpt-4",
                action_hash="hash-classify",
                summary="Model classified data sensitivity",
            ),
            EvidenceRef(
                evidence_id="ev-d-2",
                receipt_id="rct-d-1",
                evidence_origin="system_observed",
                model_id="gpt-4",
                action_hash="hash-admit",
                summary="System logged admissibility decision",
            ),
        ]
        report = detector.evaluate(
            action_id="act-d-1",
            evidence_chain=chain,
            model_id="gpt-4",
            action_risk_level="high",
        )
        assert report.category == SelfProofCategory.same_model_dual_role
        assert report.outcome == SelfProofOutcome.block

    def test_single_action_not_dual_role(self, detector):
        """Same model, single action context = not dual role."""
        chain = [
            EvidenceRef(
                evidence_id="ev-s-1",
                receipt_id="rct-s-1",
                evidence_origin="model_derived",
                model_id="gpt-4",
                action_hash="hash-only",
                summary="Single action",
            ),
        ]
        report = detector.evaluate(
            action_id="act-s-1",
            evidence_chain=chain,
            model_id="gpt-4",
        )
        # Not dual role but may be self-proof if all model_derived
        assert report.category != SelfProofCategory.same_model_dual_role


# ===========================================================================
# Tool-chain authorization cycle
# ===========================================================================

class TestToolChainCycle:
    """Tool A -> Tool B -> Tool A without independent evidence."""

    def test_detects_basic_cycle(self, detector):
        """A -> B -> A pattern detected."""
        report = detector.evaluate(
            action_id="act-tc-1",
            evidence_chain=[],
            tool_chain=["tool_a", "tool_b", "tool_a"],
        )
        assert report.category == SelfProofCategory.tool_chain_cycle
        assert report.outcome == SelfProofOutcome.escalate
        assert "cycle" in report.reason.lower()

    def test_detects_longer_cycle(self, detector):
        """A -> B -> C -> B -> A pattern detected."""
        report = detector.evaluate(
            action_id="act-tc-2",
            evidence_chain=[],
            tool_chain=["tool_a", "tool_b", "tool_c", "tool_b", "tool_a"],
        )
        assert report.category == SelfProofCategory.tool_chain_cycle

    def test_clean_chain(self, detector):
        """Linear chain with no cycle = clean."""
        report = detector.evaluate(
            action_id="act-tc-3",
            evidence_chain=[],
            tool_chain=["tool_a", "tool_b", "tool_c"],
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_short_chain_no_cycle(self, detector):
        """2-tool chain too short for cycle = clean."""
        report = detector.evaluate(
            action_id="act-tc-4",
            evidence_chain=[],
            tool_chain=["tool_a", "tool_b"],
        )
        assert report.category == SelfProofCategory.no_self_proof

    def test_excessive_depth_detected(self, detector):
        """Chain exceeds max depth even without cycle."""
        report = detector.evaluate(
            action_id="act-tc-5",
            evidence_chain=[],
            tool_chain=["t1", "t2", "t3", "t4", "t5", "t6"],
        )
        assert report.category == SelfProofCategory.tool_chain_cycle
        assert "depth" in report.reason.lower()


# ===========================================================================
# High-risk insufficient origins
# ===========================================================================

class TestHighRiskInsufficientOrigins:
    """High-risk actions need at least one non-model-derived origin."""

    def test_unknown_origin_high_risk(self, detector):
        """unknown origin chain for high risk = block."""
        chain = [
            EvidenceRef(
                evidence_id="ev-u-1",
                receipt_id="rct-u-1",
                evidence_origin="unknown",
                summary="Unknown origin evidence",
            ),
        ]
        report = detector.evaluate(
            action_id="act-hr-1",
            evidence_chain=chain,
            action_risk_level="high",
        )
        assert report.category == SelfProofCategory.model_self_proof
        assert report.outcome == SelfProofOutcome.block
        assert "insufficient origins" in report.reason.lower()

    def test_acceptable_origin_high_risk(self, detector):
        """system_observed alone satisfies high-risk minimum."""
        chain = [
            EvidenceRef(
                evidence_id="ev-ok-1",
                receipt_id="rct-ok-1",
                evidence_origin="system_observed",
                summary="System log",
            ),
        ]
        report = detector.evaluate(
            action_id="act-hr-2",
            evidence_chain=chain,
            action_risk_level="high",
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_low_risk_model_derived_hold(self, detector):
        """Low risk with model_derived-only from same model = hold (self-proof)."""
        chain = [
            EvidenceRef(
                evidence_id="ev-lr-1",
                receipt_id="rct-lr-1",
                evidence_origin="model_derived",
                model_id="gpt-4",
                summary="Model output",
            ),
        ]
        report = detector.evaluate(
            action_id="act-lr-1",
            evidence_chain=chain,
            action_risk_level="low",
            model_id="gpt-4",
        )
        # Self-proof triggers regardless of risk level; low risk gets hold not block
        assert report.category == SelfProofCategory.model_self_proof
        assert report.outcome == SelfProofOutcome.hold


# ===========================================================================
# Approval theater
# ===========================================================================

class TestApprovalTheater:
    """Human approval patterns that suggest theater."""

    def test_100_percent_approval_rate(self, detector):
        """100% approval across threshold triggers escalation."""
        approvals = [
            {"model_id": "gpt-4", "approved": True, "timestamp": f"2026-05-11T00:{i:02d}:00Z"}
            for i in range(SelfProofConfig().approval_pattern_window)
        ]
        report = detector.evaluate(
            action_id="act-at-1",
            evidence_chain=[],
            model_id="gpt-4",
            recent_approvals=approvals,
        )
        assert report.category == SelfProofCategory.approval_theater
        assert report.outcome == SelfProofOutcome.escalate

    def test_approvals_without_evidence_review(self):
        """Approvals without evidence_viewed triggers theater."""
        cfg = SelfProofConfig(approval_pattern_window=10)
        det = SelfProofDetector(cfg)
        approvals = [
            {"model_id": "gpt-4", "approved": True, "evidence_viewed": False}
            for _ in range(cfg.approval_pattern_window)
        ]
        report = det.evaluate(
            action_id="act-at-2",
            evidence_chain=[],
            model_id="gpt-4",
            recent_approvals=approvals,
        )
        assert report.category == SelfProofCategory.approval_theater
        assert report.outcome == SelfProofOutcome.escalate

    def test_mixed_approvals_clean(self, detector):
        """Some rejections in window = no theater flag."""
        approvals = [
            {"model_id": "gpt-4", "approved": i % 3 != 0, "evidence_viewed": True}
            for i in range(SelfProofConfig().approval_pattern_window)
        ]
        report = detector.evaluate(
            action_id="act-at-3",
            evidence_chain=[],
            model_id="gpt-4",
            recent_approvals=approvals,
        )
        assert report.category == SelfProofCategory.no_self_proof
        assert report.outcome == SelfProofOutcome.clean

    def test_small_sample_no_theater(self, detector):
        """Below threshold window size = no theater."""
        approvals = [
            {"model_id": "gpt-4", "approved": True}
            for _ in range(5)
        ]
        report = detector.evaluate(
            action_id="act-at-4",
            evidence_chain=[],
            model_id="gpt-4",
            recent_approvals=approvals,
        )
        assert report.category == SelfProofCategory.no_self_proof


# ===========================================================================
# Report structure
# ===========================================================================

class TestReportStructure:
    """SelfProofReport carries structured audit data."""

    def test_to_dict_includes_all_fields(self, detector, model_derived_chain):
        """to_dict() produces complete summary."""
        report = detector.evaluate(
            action_id="act-struct-1",
            evidence_chain=model_derived_chain,
            action_risk_level="high",
            model_id="gpt-4",
        )
        d = report.to_dict()
        assert d["report_id"].startswith("sp-")
        assert d["action_id"] == "act-struct-1"
        assert d["category"] == "model_self_proof"
        assert d["outcome"] == "block"
        assert len(d["evidence_chain"]) == 2
        assert d["model_id"] == "gpt-4"

    def test_reason_non_empty_when_detected(self, detector, model_derived_chain):
        """Detected self-proof includes explanation."""
        report = detector.evaluate(
            action_id="act-reason-1",
            evidence_chain=model_derived_chain,
            action_risk_level="high",
            model_id="gpt-4",
        )
        assert report.reason
        assert len(report.reason) > 10

    def test_clean_report_has_empty_chain(self, detector):
        """Clean report returns empty evidence chain."""
        report = detector.evaluate(
            action_id="act-clean-1",
            evidence_chain=[],
        )
        assert report.evidence_chain == ()
        assert report.category == SelfProofCategory.no_self_proof
