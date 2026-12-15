"""
WQ-UNI-175 — EU AI Act Article 9 Data Governance ControlViolationRecord Emission.

Implements EU AI Act Article 9 data governance obligations for high-risk AI systems.
Emits ControlViolationRecord via ControlViolationWriter when a data governance
violation is detected.

Governed artifact — do not modify without architectural review.

Article 9 requires high-risk AI systems to implement data governance policies
covering: data acquisition, data labelling, data classification, data curation,
and data retention. Violations are emitted as eu_ai_act_art9_data_quality_violation.

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §4
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DataGovernanceAssessment:
    """
    Immutable record of a data governance assessment for a high-risk AI system.

    Fields:
        system_id:              Identifier of the AI system under assessment.
        governance_policy_gap:  Specific element of the governance policy that is missing.
        data_quality_finding:   Specific data quality issue detected.
        actor_id:               System or actor that generated the violation.
        compliant:             True if data governance requirements are satisfied.
        detected_at:           ISO8601 UTC timestamp of detection.
    """
    system_id: str
    governance_policy_gap: str
    data_quality_finding: str
    actor_id: str
    compliant: bool
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART9DataGovernanceEngine:
    """
    Assesses data governance compliance for high-risk AI systems under EU AI Act Art. 9.

    Responsibilities:
      - assess_data_governance(): Assess a data submission against Art. 9 requirements.
        Returns True if compliant; emits ControlViolationRecord and returns False if not.
      - check_governance_policy(): Verify a data governance policy exists and is documented.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §4
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-019"  # Art. 9 data governance control

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        governance_policy_gap: str,
        data_quality_finding: str,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 9 data governance gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art9",
            actor_id=actor_id,
            violation_type="eu_ai_act_art9_data_governance_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-9 engine emission",
        )
        trace_id = f"art9-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def assess_data_governance(
        self,
        system_id: str,
        governance_policy_gap: str,
        data_quality_finding: str,
        actor_id: str,
    ) -> bool:
        """
        Assess whether a data submission satisfies Art. 9 governance requirements.

        Returns True if the submission satisfies the governance policy (compliant).
        Returns False and emits a ControlViolationRecord if it does not.

        Args:
            system_id:              Identifier of the AI system under assessment.
            governance_policy_gap:  Which element of the governance policy is missing
                                     (e.g. "data_provenance_missing", "bias_mitigation_absent").
            data_quality_finding:    Specific data quality issue detected.
            actor_id:               System or actor that generated the violation.

        Returns:
            True if compliant; False if a violation was detected and emitted.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        # A governance policy gap or data quality finding indicates non-compliance
        non_compliant = bool(governance_policy_gap or data_quality_finding)

        if non_compliant and self._control_writer:
            self._emit_violation(
                system_id=system_id,
                governance_policy_gap=governance_policy_gap,
                data_quality_finding=data_quality_finding,
                actor_id=actor_id,
                detected_at=detected_at,
            )

        return not non_compliant

    def check_governance_policy(
        self,
        system_id: str,
        policy_exists: bool,
        actor_id: str,
    ) -> bool:
        """
        Check whether a data governance policy is documented for the system (Art. 9(1)).

        Returns True if the policy exists and is documented.
        Returns False and emits a ControlViolationRecord if it is missing.

        Args:
            system_id:     Identifier of the AI system under assessment.
            policy_exists: True if a data governance policy is documented.
            actor_id:      System or actor that generated the violation.

        Returns:
            True if policy exists; False if a violation was detected and emitted.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        if not policy_exists and self._control_writer:
            self._emit_violation(
                system_id=system_id,
                governance_policy_gap="data_governance_policy_not_documented",
                data_quality_finding="Art. 9(1) governance policy gap",
                actor_id=actor_id,
                detected_at=detected_at,
            )

        return policy_exists