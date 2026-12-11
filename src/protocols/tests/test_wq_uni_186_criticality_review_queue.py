"""
Tests for WQ-UNI-186 — Criticality Review Queue
================================================

Success criteria:
  1. Review request can be created for Tier-2/3 controls
  2. Duplicate pending requests are rejected
  3. Tier change decision validates escalation (no downgrades)
  4. Tier change decision validates basis (non-empty, valid Q1/Q2/Q3)
  5. Decision is written to audit trail file
  6. Unknown control raises UnknownControlError
"""

from __future__ import annotations

import json
import os
import pytest
from pathlib import Path

from src.protocols.runtime.compliance.invariant.criticality_review_queue import (
    CriticalityReviewQueue,
    CriticalityReviewRequest,
    TierChangeRecord,
    ReviewRequestStatus,
    ReviewRequestError,
    InvalidTierChangeError,
    InvalidBasisError,
    UnknownControlError,
)
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
)
from src.protocols.runtime.compliance.invariant.exception_registry import (
    ExceptionEscalationState,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def queue():
    """Create a fresh review queue for each test."""
    return CriticalityReviewQueue()


# ---------------------------------------------------------------------------
# Criterion 1: Review request creation
# ---------------------------------------------------------------------------

class TestReviewRequestCreation:
    """Review requests can be created for Tier-2/3 controls."""

    def test_create_request_for_tier2_control(self, queue):
        """Tier-2 control (UCL-003) can have review request created."""
        request = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        assert isinstance(request, CriticalityReviewRequest)
        assert request.control_id == "UCL-003"
        assert request.current_tier == CriticalityTier.T2
        assert request.trigger_pattern == "REPEAT_VIOLATION"
        assert request.exception_count == 3
        assert request.status == ReviewRequestStatus.PENDING

    def test_create_request_for_tier3_control(self, queue):
        """Tier-3 control (UCL-009) can have review request created."""
        request = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        assert isinstance(request, CriticalityReviewRequest)
        assert request.control_id == "UCL-009"
        assert request.current_tier == CriticalityTier.T3
        assert request.trigger_pattern == "EXHAUSTED"
        assert request.escalation_state == ExceptionEscalationState.EXHAUSTED

    def test_request_has_unique_id(self, queue):
        """Each request has a unique CSPRNG-generated ID."""
        req1 = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        req2 = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        assert req1.request_id != req2.request_id


# ---------------------------------------------------------------------------
# Criterion 2: Duplicate request rejection
# ---------------------------------------------------------------------------

class TestDuplicateRequestRejection:
    """Duplicate pending requests are rejected."""

    def test_duplicate_pending_request_raises(self, queue):
        """Second pending request for same control raises ReviewRequestError."""
        queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(ReviewRequestError) as exc_info:
            queue.add_request(
                control_id="UCL-003",
                trigger_pattern="EXHAUSTED",
                exception_count=5,
                escalation_state=ExceptionEscalationState.EXHAUSTED,
            )
        assert "already exists" in str(exc_info.value)

    def test_request_after_decision_allowed(self, queue):
        """New request can be created after previous request was decided."""
        # Create first request
        req1 = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        # Record decision
        queue.record_decision(
            request_id=req1.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Repeated exceptions indicate systematic bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority over tier assignments",
            authorized_by="Architect",
        )
        # Create new request (should succeed because previous is DECIDED)
        req2 = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        assert req2.request_id != req1.request_id
        assert req2.status == ReviewRequestStatus.PENDING


# ---------------------------------------------------------------------------
# Criterion 3: Tier change escalation validation
# ---------------------------------------------------------------------------

class TestTierChangeEscalation:
    """Tier change must be escalation (no downgrades)."""

    def test_t2_to_t1_allowed(self, queue):
        """T2 → T1 escalation is allowed."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Repeated exceptions indicate systematic bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority over tier assignments",
            authorized_by="Architect",
        )
        assert record.old_tier == CriticalityTier.T2
        assert record.new_tier == CriticalityTier.T1

    def test_t3_to_t2_allowed(self, queue):
        """T3 → T2 escalation is allowed."""
        req = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T2,
            basis=("Q2",),
            derivation="Scope bypass detected",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )
        assert record.old_tier == CriticalityTier.T3
        assert record.new_tier == CriticalityTier.T2

    def test_t3_to_t1_allowed(self, queue):
        """T3 → T1 escalation is allowed."""
        req = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q1", "Q3"),
            derivation="Audit and integrity bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )
        assert record.old_tier == CriticalityTier.T3
        assert record.new_tier == CriticalityTier.T1

    def test_t2_to_t3_raises(self, queue):
        """T2 → T3 downgrade raises InvalidTierChangeError."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(InvalidTierChangeError) as exc_info:
            queue.record_decision(
                request_id=req.request_id,
                new_tier=CriticalityTier.T3,
                basis=("Q1",),
                derivation="Downgrade not allowed",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="Architect has policy authority",
                authorized_by="Architect",
            )
        assert "Invalid tier change" in str(exc_info.value)
        assert "T2 → T3" in str(exc_info.value)

    def test_t1_to_t2_raises(self, queue):
        """T1 → T2 downgrade raises InvalidTierChangeError."""
        req = queue.add_request(
            control_id="UCL-001",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(InvalidTierChangeError) as exc_info:
            queue.record_decision(
                request_id=req.request_id,
                new_tier=CriticalityTier.T2,
                basis=("Q1",),
                derivation="Downgrade not allowed",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="Architect has policy authority",
                authorized_by="Architect",
            )
        assert "Invalid tier change" in str(exc_info.value)

    def test_same_tier_raises(self, queue):
        """T2 → T2 (no-op) raises InvalidTierChangeError."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(InvalidTierChangeError) as exc_info:
            queue.record_decision(
                request_id=req.request_id,
                new_tier=CriticalityTier.T2,
                basis=("Q1",),
                derivation="No-op not allowed",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="Architect has policy authority",
                authorized_by="Architect",
            )
        assert "Invalid tier change" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Criterion 4: Basis validation
# ---------------------------------------------------------------------------

class TestBasisValidation:
    """Basis must be non-empty and contain valid bypass questions."""

    def test_empty_basis_raises(self, queue):
        """Empty basis raises InvalidBasisError."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(InvalidBasisError) as exc_info:
            queue.record_decision(
                request_id=req.request_id,
                new_tier=CriticalityTier.T1,
                basis=(),
                derivation="No basis provided",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="Architect has policy authority",
                authorized_by="Architect",
            )
        assert "must include at least one bypass question" in str(exc_info.value)

    def test_invalid_basis_raises(self, queue):
        """Invalid bypass question raises InvalidBasisError."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        with pytest.raises(InvalidBasisError) as exc_info:
            queue.record_decision(
                request_id=req.request_id,
                new_tier=CriticalityTier.T1,
                basis=("INVALID_QUESTION",),
                derivation="Invalid basis",
                consequence_owner="engineering",
                accountable_role="architect",
                ownership_basis="Architect has policy authority",
                authorized_by="Architect",
            )
        assert "Invalid bypass question" in str(exc_info.value)

    def test_valid_q1_basis(self, queue):
        """Q1 alone is valid basis."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q1",),
            derivation="Audit bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )
        assert record.basis == ("Q1",)

    def test_valid_multi_basis(self, queue):
        """Multiple bypass questions (Q1, Q3) is valid."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q1", "Q3"),
            derivation="Audit and integrity bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )
        assert record.basis == ("Q1", "Q3")


# ---------------------------------------------------------------------------
# Criterion 5: Audit trail file
# ---------------------------------------------------------------------------

class TestAuditTrailFile:
    """Decision is written to audit trail file."""

    def test_audit_file_created(self, queue, tmp_path, monkeypatch):
        """Decision creates JSON file in audit directory."""
        # Monkeypatch audit directory to temp path
        monkeypatch.setattr(queue, "_audit_dir", tmp_path)

        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Integrity bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )

        # Find the JSON file
        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1

        # Verify content
        with open(files[0], "r") as f:
            data = json.load(f)

        assert data["control_id"] == "UCL-003"
        assert data["old_tier"] == "T2"
        assert data["new_tier"] == "T1"
        assert data["basis"] == ["Q3"]
        assert data["consequence_owner"] == "engineering"

    def test_audit_file_filename_format(self, queue, tmp_path, monkeypatch):
        """Audit file follows {control_id}-{timestamp}.json format."""
        monkeypatch.setattr(queue, "_audit_dir", tmp_path)

        req = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q1",),
            derivation="Audit bypass",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect has policy authority",
            authorized_by="Architect",
        )

        files = list(tmp_path.glob("UCL-009*.json"))
        assert len(files) == 1


# ---------------------------------------------------------------------------
# Criterion 6: Unknown control
# ---------------------------------------------------------------------------

class TestUnknownControl:
    """Unknown control raises UnknownControlError."""

    def test_unknown_control_raises(self, queue):
        """Request for unknown control raises UnknownControlError."""
        with pytest.raises(UnknownControlError) as exc_info:
            queue.add_request(
                control_id="UCL-999",
                trigger_pattern="REPEAT_VIOLATION",
                exception_count=3,
                escalation_state=ExceptionEscalationState.NOMINAL,
            )
        assert "not in the UCL criticality registry" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Additional tests: Queue operations
# ---------------------------------------------------------------------------

class TestQueueOperations:
    """Additional queue operation tests."""

    def test_get_pending_requests(self, queue):
        """get_pending_requests returns only PENDING requests."""
        req1 = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        req2 = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        # Decide req2
        queue.record_decision(
            request_id=req2.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect",
            authorized_by="Architect",
        )

        pending = queue.get_pending_requests()
        assert len(pending) == 1
        assert pending[0].request_id == req1.request_id
        assert pending[0].status == ReviewRequestStatus.PENDING

    def test_get_request_by_id(self, queue):
        """get_request returns specific request by ID."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        found = queue.get_request(req.request_id)
        assert found is not None
        assert found.request_id == req.request_id

    def test_get_request_not_found(self, queue):
        """get_request returns None for unknown ID."""
        found = queue.get_request("unknown-id")
        assert found is None

    def test_get_all_requests(self, queue):
        """get_all_requests returns all requests."""
        queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        all_requests = queue.get_all_requests()
        assert len(all_requests) == 2

    def test_get_decision(self, queue):
        """get_decision returns decision by request ID."""
        req = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        record = queue.record_decision(
            request_id=req.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Test",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect",
            authorized_by="Architect",
        )
        found = queue.get_decision(req.request_id)
        assert found is not None
        assert found.record_id == record.record_id

    def test_get_all_decisions(self, queue):
        """get_all_decisions returns all decisions."""
        req1 = queue.add_request(
            control_id="UCL-003",
            trigger_pattern="REPEAT_VIOLATION",
            exception_count=3,
            escalation_state=ExceptionEscalationState.NOMINAL,
        )
        req2 = queue.add_request(
            control_id="UCL-009",
            trigger_pattern="EXHAUSTED",
            exception_count=5,
            escalation_state=ExceptionEscalationState.EXHAUSTED,
        )
        queue.record_decision(
            request_id=req1.request_id,
            new_tier=CriticalityTier.T1,
            basis=("Q3",),
            derivation="Test 1",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect",
            authorized_by="Architect",
        )
        queue.record_decision(
            request_id=req2.request_id,
            new_tier=CriticalityTier.T2,
            basis=("Q2",),
            derivation="Test 2",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="Architect",
            authorized_by="Architect",
        )
        all_decisions = queue.get_all_decisions()
        assert len(all_decisions) == 2
