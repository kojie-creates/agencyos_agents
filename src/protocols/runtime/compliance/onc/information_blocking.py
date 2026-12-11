"""
WQ-UNI-452 — ONC Information Blocking (45 CFR Part 171).

Implements an access-request evaluation engine satisfying the ONC information
blocking provisions of 45 CFR Part 171 (21st Century Cures Act, Section 4004).
Covered actors — health IT developers, health information networks (HINs), and
health information exchanges (HIEs) — must not engage in practices that are
likely to interfere with access, exchange, or use of electronic health
information (EHI), except where a recognized exception applies.

This engine is DISTINCT from the FDA 21 CFR 171 information blocking engine at
runtime/compliance/fda/information_blocking.py. The ONC engine covers:
  - Health IT developer obligations under 45 CFR Part 171
  - Health Information Network (HIN) and HIE obligations
  - The eight recognized exceptions under 45 CFR Part 171 Subpart B/C

Covered actors under 45 CFR §171.102:
  health_it_developer  — Certified health IT developers of certified HIT
  health_information_network — HINs as defined in §171.102
  health_information_exchange — HIEs as defined in §171.102

Valid exceptions (45 CFR Part 171):
  preventing_harm      — Preventing Harm Exception (§171.201)
  privacy              — Privacy Exception (§171.202)
  security             — Security Exception (§171.203)
  infeasibility        — Infeasibility Exception (§171.204)
  health_it_performance — Health IT Performance Exception (§171.205)
  content_and_manner   — Content and Manner Exception (§171.301)
  fees                 — Fees Exception (§171.302)
  licensing            — Licensing Exception (§171.303)

Admissibility rules:
  1. All outputs strictly derived from validated inputs (no inference).
  2. All outputs deterministic and reproducible under identical conditions.
  3. Empty practice description is always a violation regardless of actor type.
  4. Any practice that interferes with EHI access without a documented
     recognized exception is a violation.
  5. Uncovered actor types are flagged as violations (actor scope is bounded).

Control ID: ONC-INFO-BLOCK
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
import uuid

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VALID_ACTOR_TYPES: frozenset[str] = frozenset({
    "health_it_developer",
    "health_information_network",
    "health_information_exchange",
})

_VALID_EXCEPTIONS: frozenset[str] = frozenset({
    "preventing_harm",    # §171.201
    "privacy",            # §171.202
    "security",           # §171.203
    "infeasibility",      # §171.204
    "health_it_performance",  # §171.205
    "content_and_manner",     # §171.301
    "fees",               # §171.302
    "licensing",          # §171.303
})


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class ComplianceResult:
    """Result of an ONC information blocking compliance evaluation."""
    compliant: bool
    reason: str = ""


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ONCInformationBlockingEngine:
    """
    Evaluates health IT actor practices against ONC Information Blocking
    requirements under 45 CFR Part 171 (21st Century Cures Act).

    This engine covers health IT developers, health information networks
    (HINs), and health information exchanges (HIEs). It is distinct from
    the FDA 21 CFR 171 information blocking engine.

    Args:
        control_writer: Optional ControlViolationWriter for emitting violation
                        events to the ImmutableEventLog.
    """

    FRAMEWORK_ID = "ONC-INFO-BLOCK"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    def _emit_violation(self, actor_id: str, reason: str) -> None:
        """Emit a ControlViolationRecord when a violation is detected."""
        if not self._control_writer or not _CONTROL_VIOLATION_AVAILABLE:
            return

        record = ControlViolationRecord(
            control_id="ONC-INFO-BLOCK",
            rule_id="onc-info-blocking-45cfr171",
            actor_id=actor_id,
            violation_type="information_blocking",
            detected_at=datetime.now(timezone.utc).isoformat(),
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Engineering",
            ownership_basis=(
                "role_descriptions.md: Engineering owns ONC information blocking "
                "compliance gate; ONC-INFO-BLOCK fires when a covered actor engages "
                "in a practice that interferes with EHI access without a recognized "
                "exception under 45 CFR Part 171"
            ),
        )
        trace_id = f"onc-info-block-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        # WQ-UNI-3154: promote to canonical IncidentRecord
        canonical_incident_emit(record, engine=self._incident_engine)

    def evaluate_practice(
        self,
        actor_id: str,
        actor_type: str,
        practice_description: str,
        interferes_with_ehi_access: bool,
        exception_claimed: Optional[str] = None,
        exception_documented: bool = False,
    ) -> ComplianceResult:
        """
        Evaluate a described health IT actor practice for ONC information
        blocking compliance under 45 CFR Part 171.

        Args:
            actor_id:                  Unique identifier for the actor.
            actor_type:                Type of covered actor — must be one of
                                       "health_it_developer",
                                       "health_information_network", or
                                       "health_information_exchange".
            practice_description:      Plain-text description of the practice.
            interferes_with_ehi_access: True if the practice interferes with
                                        access, exchange, or use of EHI.
            exception_claimed:         Name of the exception claimed (optional).
                                       Must be one of the eight recognized
                                       exceptions under 45 CFR Part 171 if
                                       provided.
            exception_documented:      True if the claimed exception is
                                       documented per the applicable sub-rule.
                                       Default False.

        Returns:
            ComplianceResult with compliant=True if the practice does not
            constitute information blocking, or compliant=False with reason.

        Violation conditions:
            - Empty practice description.
            - Actor type not in covered actor set.
            - Practice interferes with EHI access and no valid documented
              exception is claimed.
            - Exception claimed is not one of the eight recognized exceptions.
        """
        # Rule 1: Non-empty description required
        if not practice_description or not practice_description.strip():
            result = ComplianceResult(
                compliant=False,
                reason="practice_description must not be empty",
            )
            self._emit_violation(actor_id, result.reason)
            return result

        # Rule 2: Actor must be a covered type
        if actor_type not in _VALID_ACTOR_TYPES:
            result = ComplianceResult(
                compliant=False,
                reason=(
                    f"actor_type {actor_type!r} is not a recognized covered actor "
                    f"under 45 CFR §171.102; valid types: "
                    f"{sorted(_VALID_ACTOR_TYPES)}"
                ),
            )
            self._emit_violation(actor_id, result.reason)
            return result

        # Rule 3: If practice does not interfere with EHI access, no violation
        if not interferes_with_ehi_access:
            return ComplianceResult(compliant=True, reason="")

        # Rule 4: Interference requires a valid documented exception
        if exception_claimed is None:
            result = ComplianceResult(
                compliant=False,
                reason=(
                    "practice interferes with EHI access but no exception is claimed; "
                    "a recognized exception under 45 CFR Part 171 is required"
                ),
            )
            self._emit_violation(actor_id, result.reason)
            return result

        if exception_claimed not in _VALID_EXCEPTIONS:
            result = ComplianceResult(
                compliant=False,
                reason=(
                    f"exception_claimed {exception_claimed!r} is not one of the "
                    f"eight recognized exceptions under 45 CFR Part 171; "
                    f"valid exceptions: {sorted(_VALID_EXCEPTIONS)}"
                ),
            )
            self._emit_violation(actor_id, result.reason)
            return result

        if not exception_documented:
            result = ComplianceResult(
                compliant=False,
                reason=(
                    f"exception {exception_claimed!r} is claimed but not documented; "
                    f"exception_documented must be True to satisfy 45 CFR Part 171"
                ),
            )
            self._emit_violation(actor_id, result.reason)
            return result

        return ComplianceResult(compliant=True, reason="")
