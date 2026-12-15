"""
WQ-UNI-3461 — Tests for NIST AI RMF Appendix A AI Actor taxonomy module.

Architect design: team/handoffs/WQ-UNI-3461_architect_design.md
"""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

from src.protocols.runtime.compliance.nist.ai_rmf_ai_actors import (
    AIActorAssignment,
    AIActorRole,
    VIOLATION_MISSING_DEPLOYER_OPERATOR,
    VIOLATION_MISSING_GOVERNANCE_AUTHORITY,
    allocate_accountability,
    map_app_role_to_actor_role,
    validate_actor_coverage,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _assignment(
    system_id: str,
    actor_role: AIActorRole,
    party: str = "party-1",
    scope: str = "general scope",
) -> AIActorAssignment:
    return AIActorAssignment(
        system_id=system_id,
        actor_role=actor_role,
        party_identifier=party,
        assigned_at=_now(),
        accountability_scope=scope,
    )


class FakeControlViolationWriter:
    """Captures write() calls."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def write(self, *, violation, trace_id, turn_number, sequence) -> None:
        self.calls.append(
            {
                "violation": violation,
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
            }
        )


class TestEnum(unittest.TestCase):
    def test_enum_membership(self) -> None:
        """REQ-3461-001: all 10 NIST Appendix A actor roles present."""
        expected = {
            "ai_designer",
            "ai_developer",
            "ai_deployer_operator",
            "ai_end_user",
            "affected_individual",
            "tevv_expert",
            "domain_expert",
            "governance_authority",
            "third_party_provider",
            "impact_assessor",
        }
        actual = {r.value for r in AIActorRole}
        self.assertEqual(actual, expected)
        self.assertEqual(len(AIActorRole), 10)
        # string-valued for serialization stability
        self.assertEqual(AIActorRole.AI_DESIGNER.value, "ai_designer")
        self.assertIsInstance(AIActorRole.AI_DESIGNER, str)


class TestAssignmentImmutability(unittest.TestCase):
    def test_assignment_is_frozen(self) -> None:
        """REQ-3461-002: AIActorAssignment is frozen."""
        a = _assignment("sys-1", AIActorRole.AI_DEPLOYER_OPERATOR)
        with self.assertRaises(FrozenInstanceError):
            a.system_id = "sys-2"  # type: ignore[misc]


class TestRBACBridge(unittest.TestCase):
    def test_map_app_role_admin(self) -> None:
        """REQ-3461-003: admin → DEPLOYER_OPERATOR + GOVERNANCE_AUTHORITY."""
        result = map_app_role_to_actor_role("admin")
        self.assertEqual(
            result,
            (
                AIActorRole.AI_DEPLOYER_OPERATOR,
                AIActorRole.GOVERNANCE_AUTHORITY,
            ),
        )

    def test_map_app_role_unknown(self) -> None:
        """REQ-3461-003: unknown AppRole → empty tuple."""
        self.assertEqual(map_app_role_to_actor_role("not_a_role"), ())
        self.assertEqual(map_app_role_to_actor_role(""), ())


class TestAllocateAccountability(unittest.TestCase):
    def test_allocate_accountability_filters_by_system_and_type(self) -> None:
        """REQ-3461-004: filter by system_id + incident_type."""
        sys_a_deployer = _assignment("sys-A", AIActorRole.AI_DEPLOYER_OPERATOR)
        sys_a_domain = _assignment("sys-A", AIActorRole.DOMAIN_EXPERT)
        sys_a_governance = _assignment("sys-A", AIActorRole.GOVERNANCE_AUTHORITY)
        sys_b_deployer = _assignment("sys-B", AIActorRole.AI_DEPLOYER_OPERATOR)
        all_assignments = [
            sys_a_deployer,
            sys_a_domain,
            sys_a_governance,
            sys_b_deployer,
        ]

        # safety → excludes DOMAIN_EXPERT-only; only sys-A's DEPLOYER + GOVERNANCE
        safety = allocate_accountability(
            incident_id="inc-1",
            system_id="sys-A",
            assignments=all_assignments,
            incident_type="safety",
        )
        self.assertIn(sys_a_deployer, safety)
        self.assertIn(sys_a_governance, safety)
        self.assertNotIn(sys_a_domain, safety)
        self.assertNotIn(sys_b_deployer, safety)

        # general → all for sys-A
        general = allocate_accountability(
            incident_id="inc-2",
            system_id="sys-A",
            assignments=all_assignments,
            incident_type="general",
        )
        self.assertEqual(set(general), {sys_a_deployer, sys_a_domain, sys_a_governance})

        # unknown incident_type → general semantics
        unknown = allocate_accountability(
            incident_id="inc-3",
            system_id="sys-A",
            assignments=all_assignments,
            incident_type="meteor_strike",
        )
        self.assertEqual(set(unknown), {sys_a_deployer, sys_a_domain, sys_a_governance})


class TestValidateActorCoverage(unittest.TestCase):
    def test_validate_coverage_passes_with_required_roles(self) -> None:
        """REQ-3461-005: DEPLOYER_OPERATOR + GOVERNANCE_AUTHORITY present → 0 violations."""
        assignments = [
            _assignment("sys-1", AIActorRole.AI_DEPLOYER_OPERATOR),
            _assignment("sys-1", AIActorRole.GOVERNANCE_AUTHORITY),
            _assignment("sys-1", AIActorRole.DOMAIN_EXPERT),
        ]
        writer = FakeControlViolationWriter()
        violations = validate_actor_coverage("sys-1", assignments, writer=writer)
        self.assertEqual(violations, ())
        self.assertEqual(writer.calls, [])

    def test_validate_coverage_missing_deployer_emits_violation(self) -> None:
        """REQ-3461-006: missing DEPLOYER_OPERATOR → violation + writer called."""
        assignments = [
            _assignment("sys-1", AIActorRole.GOVERNANCE_AUTHORITY),
            _assignment("sys-1", AIActorRole.DOMAIN_EXPERT),
        ]
        writer = FakeControlViolationWriter()
        violations = validate_actor_coverage("sys-1", assignments, writer=writer)
        self.assertEqual(len(violations), 1)
        self.assertEqual(
            violations[0].violation_type, VIOLATION_MISSING_DEPLOYER_OPERATOR
        )
        self.assertEqual(violations[0].actor_id, "sys-1")
        self.assertEqual(len(writer.calls), 1)
        self.assertEqual(
            writer.calls[0]["violation"].violation_type,
            VIOLATION_MISSING_DEPLOYER_OPERATOR,
        )

    def test_validate_coverage_missing_governance_emits_violation(self) -> None:
        """REQ-3461-006: missing GOVERNANCE_AUTHORITY → violation."""
        assignments = [
            _assignment("sys-1", AIActorRole.AI_DEPLOYER_OPERATOR),
            _assignment("sys-1", AIActorRole.DOMAIN_EXPERT),
        ]
        writer = FakeControlViolationWriter()
        violations = validate_actor_coverage("sys-1", assignments, writer=writer)
        self.assertEqual(len(violations), 1)
        self.assertEqual(
            violations[0].violation_type, VIOLATION_MISSING_GOVERNANCE_AUTHORITY
        )
        self.assertEqual(len(writer.calls), 1)

    def test_validate_coverage_no_writer_still_returns_records(self) -> None:
        """REQ-3461-006: writer is optional; records still returned."""
        violations = validate_actor_coverage("sys-1", [], writer=None)
        types = {v.violation_type for v in violations}
        self.assertEqual(
            types,
            {
                VIOLATION_MISSING_DEPLOYER_OPERATOR,
                VIOLATION_MISSING_GOVERNANCE_AUTHORITY,
            },
        )


if __name__ == "__main__":
    unittest.main()
