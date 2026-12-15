"""
WQ-UNI-413 — PL-2338/2023 Enforcement Module.

Implements the enforcement layer for Brazil's Artificial Intelligence
Legal Framework (PL-2338/2023). This module checks whether an AI system
is operating without having completed the required risk classification
under the law.

Whereas BrazilRiskClassificationEngine (engine.py) determines risk level,
PL2338EnforcementEngine verifies that operation only occurs after
classification has been completed.

Control: UCL-023
Violation type: brazil_pl2338_ai_violation
Trigger: AI system operates without required risk classification

Integration:
  - Classification registry maintained in-memory (per-instance)
  - callers register classification results via register_classification()
  - enforce_operation() checks registry before allowing operation
  - Violation emitted when system operates without valid classification record
"""

# WQ-UNI-413

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

# Import control violation writer from WQ-UNI-073
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore

from src.protocols.runtime.compliance.brazil.schema import BrazilRiskLevel


# ---------------------------------------------------------------------------
# Registry entry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClassificationRegistryEntry:
    """
    Frozen record of a system's classification status.

    Fields:
        system_id:           Unique identifier for the AI system.
        risk_level:          BrazilRiskLevel classification result (or None if unclassified).
        classification_ref: Reference to the classification record (cbom_ref or system_id).
        registered_at:       ISO8601 UTC timestamp of registration.
        operating:           True if the system is currently in operational use.
    """
    system_id: str
    risk_level: Optional[BrazilRiskLevel]
    classification_ref: str
    registered_at: str
    operating: bool


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class PL2338EnforcementEngine:
    """
    Enforcement engine for Brazil PL-2338/2023 operational compliance.

    Responsibilities:
      - register_classification(): Record a system's classification result.
      - enforce_operation(): Check whether a system may operate; emit violation if not.
      - get_registry_entry(): Retrieve classification status for a system.
      - set_operating(): Mark a system as operational (triggers enforcement check).

    Thread-safe. All registry state is held in the instance.

    Control traceability:
      - Violations use control_id="UCL-023"
      - rule_id="brazil-pl2338-unclassified-operation"
      - violation_type="brazil_pl2338_ai_violation"
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._registry: Dict[str, ClassificationRegistryEntry] = {}
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def _emit_violation(
        self,
        system_id: str,
        detected_at: str,
    ) -> None:
        """
        Emit ControlViolationRecord for unclassified operation.

        Args:
            system_id:  The AI system attempting to operate without classification.
            detected_at: ISO8601 UTC timestamp of detection.
        """
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id="UCL-023",
            rule_id="brazil-pl2338-unclassified-operation",
            actor_id=system_id,
            violation_type="brazil_pl2338_ai_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; PL-2338 enforcement engine emission",
        )
        trace_id = f"pl2338-enforcement-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        canonical_incident_emit(record, engine=self._incident_engine)

    def register_classification(
        self,
        system_id: str,
        risk_level: BrazilRiskLevel,
        classification_ref: str,
    ) -> None:
        """
        Register a system's classification result in the enforcement registry.

        After registration, the system may operate provided its risk level
        does not require additional compliance steps.

        Args:
            system_id:         Unique identifier for the AI system.
            risk_level:        BrazilRiskLevel from BrazilRiskClassificationEngine.classify().
            classification_ref: Reference to the classification record (cbom_ref or system_id).
        """
        with self._lock:
            registered_at = datetime.now(timezone.utc).isoformat()
            entry = ClassificationRegistryEntry(
                system_id=system_id,
                risk_level=risk_level,
                classification_ref=classification_ref,
                registered_at=registered_at,
                operating=False,
            )
            self._registry[system_id] = entry

    def enforce_operation(
        self,
        system_id: str,
    ) -> bool:
        """
        Enforce that a system may only operate with a valid classification record.

        Returns True if operation is permitted (system is registered and classified).
        Returns False if the system is not in the registry (unclassified operation).

        When operation is not permitted, a control violation is emitted via
        _emit_violation().

        Args:
            system_id: Unique identifier for the AI system attempting to operate.

        Returns:
            True if operation is permitted; False if violation was emitted.
        """
        with self._lock:
            if system_id not in self._registry:
                detected_at = datetime.now(timezone.utc).isoformat()
                # Violation path: system has no classification record
                self._emit_violation(system_id, detected_at)
                return False

            # Compliant path: system is registered
            return True

    def set_operating(
        self,
        system_id: str,
        operating: bool = True,
    ) -> bool:
        """
        Mark a system as operational (or cease operations).

        If operating=True, enforces that the system has a valid classification
        record. Emits violation if the system is not registered.

        Args:
            system_id: Unique identifier for the AI system.
            operating: True to mark as operational (triggers enforcement check).

        Returns:
            True if the system may operate (registered and classified);
            False if violation was emitted.
        """
        with self._lock:
            if operating:
                if system_id not in self._registry:
                    detected_at = datetime.now(timezone.utc).isoformat()
                    self._emit_violation(system_id, detected_at)
                    # Do not mark as operating if violation emitted
                    return False

                # Update operating flag
                entry = self._registry[system_id]
                updated = ClassificationRegistryEntry(
                    system_id=entry.system_id,
                    risk_level=entry.risk_level,
                    classification_ref=entry.classification_ref,
                    registered_at=entry.registered_at,
                    operating=True,
                )
                self._registry[system_id] = updated
                return True
            else:
                # Ceasing operations -- update flag only
                if system_id in self._registry:
                    entry = self._registry[system_id]
                    updated = ClassificationRegistryEntry(
                        system_id=entry.system_id,
                        risk_level=entry.risk_level,
                        classification_ref=entry.classification_ref,
                        registered_at=entry.registered_at,
                        operating=False,
                    )
                    self._registry[system_id] = updated
                return True

    def get_registry_entry(
        self,
        system_id: str,
    ) -> Optional[ClassificationRegistryEntry]:
        """
        Retrieve the classification registry entry for a system.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            ClassificationRegistryEntry if registered; None otherwise.
        """
        with self._lock:
            return self._registry.get(system_id)

    def is_registered(self, system_id: str) -> bool:
        """
        Return True if the system has a classification record in the registry.

        Args:
            system_id: Unique identifier for the AI system.

        Returns:
            True if registered; False otherwise.
        """
        with self._lock:
            return system_id in self._registry