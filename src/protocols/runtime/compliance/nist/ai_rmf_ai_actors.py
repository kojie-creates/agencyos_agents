"""
WQ-UNI-3461 — NIST AI RMF 1.0 Appendix A — AI Actor taxonomy mapped to RBAC.

Implements the AI Actor categories from NIST AI Risk Management Framework
1.0 Appendix A, bridges them to dashboard AppRole values, and validates
mandatory actor coverage per AI system.

Architect design: team/handoffs/WQ-UNI-3461_architect_design.md

REQs:
- REQ-3461-001: AIActorRole enum covering 10 NIST Appendix A actor categories.
- REQ-3461-002: Frozen AIActorAssignment dataclass.
- REQ-3461-003: map_app_role_to_actor_role(app_role) AppRole → tuple[AIActorRole, ...].
- REQ-3461-004: allocate_accountability(incident_id, system_id, assignments, incident_type).
- REQ-3461-005: validate_actor_coverage(system_id, assignments) — DEPLOYER_OPERATOR + GOVERNANCE_AUTHORITY.
- REQ-3461-006: Emit ControlViolationRecord via injectable writer for missing mandatory roles.
- REQ-3461-007: ≥7 unit tests (see tests/test_wq_uni_3461_ai_actors.py).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Sequence

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationRecord,
        ControlViolationWriter,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only when writer unavailable
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Module-level NIST mapping literals
# ---------------------------------------------------------------------------

NIST_AI_RMF_APPENDIX = "Appendix A"
FRAMEWORK_ID = "NIST-AI-RMF"
CONTROL_FAMILY = "nist_ai_rmf_appendix_a"


# ---------------------------------------------------------------------------
# AIActorRole enum (REQ-3461-001)
# ---------------------------------------------------------------------------


class AIActorRole(str, Enum):
    AI_DESIGNER = "ai_designer"
    AI_DEVELOPER = "ai_developer"
    AI_DEPLOYER_OPERATOR = "ai_deployer_operator"
    AI_END_USER = "ai_end_user"
    AFFECTED_INDIVIDUAL = "affected_individual"
    TEVV_EXPERT = "tevv_expert"
    DOMAIN_EXPERT = "domain_expert"
    GOVERNANCE_AUTHORITY = "governance_authority"
    THIRD_PARTY_PROVIDER = "third_party_provider"
    IMPACT_ASSESSOR = "impact_assessor"


# ---------------------------------------------------------------------------
# AIActorAssignment dataclass (REQ-3461-002)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIActorAssignment:
    """Frozen binding of a party to a system + actor role + accountability scope."""
    system_id: str
    actor_role: AIActorRole
    party_identifier: str
    assigned_at: datetime
    accountability_scope: str


# ---------------------------------------------------------------------------
# RBAC bridge (REQ-3461-003)
# ---------------------------------------------------------------------------

_APP_ROLE_TO_ACTOR_ROLES: dict[str, tuple[AIActorRole, ...]] = {
    "viewer": (AIActorRole.AI_END_USER,),
    "user": (AIActorRole.AI_END_USER, AIActorRole.DOMAIN_EXPERT),
    "manager": (AIActorRole.AI_DEPLOYER_OPERATOR, AIActorRole.DOMAIN_EXPERT),
    "admin": (
        AIActorRole.AI_DEPLOYER_OPERATOR,
        AIActorRole.GOVERNANCE_AUTHORITY,
    ),
    "super_admin": (
        AIActorRole.AI_DEPLOYER_OPERATOR,
        AIActorRole.GOVERNANCE_AUTHORITY,
        AIActorRole.IMPACT_ASSESSOR,
    ),
}


def map_app_role_to_actor_role(app_role: str) -> tuple[AIActorRole, ...]:
    """Bridge AppRole string → tuple of NIST actor roles. Unknown → ()."""
    return _APP_ROLE_TO_ACTOR_ROLES.get(app_role, ())


# ---------------------------------------------------------------------------
# Incident-type → relevant actor roles (REQ-3461-004)
# ---------------------------------------------------------------------------

_INCIDENT_TYPE_ROLES: dict[str, frozenset[AIActorRole]] = {
    "safety": frozenset({
        AIActorRole.AI_DEPLOYER_OPERATOR,
        AIActorRole.GOVERNANCE_AUTHORITY,
        AIActorRole.IMPACT_ASSESSOR,
        AIActorRole.AFFECTED_INDIVIDUAL,
    }),
    "bias": frozenset({
        AIActorRole.AI_DEPLOYER_OPERATOR,
        AIActorRole.DOMAIN_EXPERT,
        AIActorRole.IMPACT_ASSESSOR,
        AIActorRole.AFFECTED_INDIVIDUAL,
    }),
    "security": frozenset({
        AIActorRole.AI_DEPLOYER_OPERATOR,
        AIActorRole.GOVERNANCE_AUTHORITY,
        AIActorRole.THIRD_PARTY_PROVIDER,
    }),
}


def allocate_accountability(
    incident_id: str,
    system_id: str,
    assignments: Sequence[AIActorAssignment],
    incident_type: str = "general",
) -> tuple[AIActorAssignment, ...]:
    """Filter assignments by system_id and incident-type relevance."""
    by_system = [a for a in assignments if a.system_id == system_id]
    relevant = _INCIDENT_TYPE_ROLES.get(incident_type)
    if relevant is None:
        # "general" or unknown → all for system
        return tuple(by_system)
    return tuple(a for a in by_system if a.actor_role in relevant)


# ---------------------------------------------------------------------------
# Validation + violation emission (REQ-3461-005, REQ-3461-006)
# ---------------------------------------------------------------------------

VIOLATION_MISSING_DEPLOYER_OPERATOR = (
    "NIST_AI_RMF_APPENDIX_A_MISSING_DEPLOYER_OPERATOR"
)
VIOLATION_MISSING_GOVERNANCE_AUTHORITY = (
    "NIST_AI_RMF_APPENDIX_A_MISSING_GOVERNANCE_AUTHORITY"
)


def _build_violation(
    system_id: str,
    violation_type: str,
    rule_id: str,
    detected_at: str,
) -> "ControlViolationRecord":
    return ControlViolationRecord(
        control_id="UCL-047",
        rule_id=rule_id,
        actor_id=system_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "NIST AI RMF Appendix A actor coverage validation"
        ),
    )


def validate_actor_coverage(
    system_id: str,
    assignments: Sequence[AIActorAssignment],
    writer: Optional["ControlViolationWriter"] = None,
) -> tuple["ControlViolationRecord", ...]:
    """
    Enforce mandatory actor coverage for system_id.

    Rules:
      1. At least one AI_DEPLOYER_OPERATOR assignment.
      2. At least one GOVERNANCE_AUTHORITY assignment.

    Each failed rule yields one ControlViolationRecord. If writer is provided,
    each record is also written. No exceptions raised on missing roles.
    """
    if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover - import guard
        return ()

    by_system = [a for a in assignments if a.system_id == system_id]
    roles_present = {a.actor_role for a in by_system}
    detected_at = datetime.now(timezone.utc).isoformat()
    records: list["ControlViolationRecord"] = []

    if AIActorRole.AI_DEPLOYER_OPERATOR not in roles_present:
        records.append(
            _build_violation(
                system_id=system_id,
                violation_type=VIOLATION_MISSING_DEPLOYER_OPERATOR,
                rule_id="nist-ai-rmf-appendix-a-missing-deployer-operator",
                detected_at=detected_at,
            )
        )

    if AIActorRole.GOVERNANCE_AUTHORITY not in roles_present:
        records.append(
            _build_violation(
                system_id=system_id,
                violation_type=VIOLATION_MISSING_GOVERNANCE_AUTHORITY,
                rule_id="nist-ai-rmf-appendix-a-missing-governance-authority",
                detected_at=detected_at,
            )
        )

    if writer is not None:
        for rec in records:
            trace_id = f"nist-actor-coverage-{uuid.uuid4().hex[:8]}"
            writer.write(
                violation=rec,
                trace_id=trace_id,
                turn_number=1,
                sequence=1,
            )

    return tuple(records)
