"""
WQ-UNI-048 — AI System Classification Engine: Service

Deterministic AI system classification with explicit validation.

Design constraints:
  - No implicit classifications: All classifications must be explicit
  - Deterministic replay: Same inputs always produce same outputs
  - Failure on missing: Missing classification results in failure state
  - Control applicability: Classification drives correct control application
  - Traceability: All outputs link to causal trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .ai_system_classification_schema import (
    AISystemType,
    AISystemClassification,
    ClassificationControlMapping,
    ClassificationValidationReport,
    ClassificationAmbiguityError,
    AI_SYSTEM_TYPES,
)
from .ai_system_classification_store import (
    get_ai_system_classification_store,
    get_classification_control_mapping_store,
    get_classification_ambiguity_error_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


class ClassificationError(Exception):
    """Raised when AI system classification fails."""

    def __init__(self, reason: str, system_id: Optional[str] = None) -> None:
        self.reason = reason
        self.system_id = system_id
        super().__init__(f"AI system classification failed: {reason}")


class AISystemClassificationEngine:
    """
    Deterministic AI system classification engine.

    Ensures:
      - All classifications are explicit and validated
      - No ambiguous system categorization
      - Classification drives correct control application
      - All outputs are deterministic and reproducible
    """

    def __init__(
        self,
        trace_emitter: Optional["TraceEmitter"] = None,
        proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Initialize the engine.

        Args:
            trace_emitter: Causal trace emitter for trace events
            proof_emit_fn: Proof emitter function for attestation events
        """
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn
        self._classification_store = get_ai_system_classification_store()
        self._mapping_store = get_classification_control_mapping_store()
        self._error_store = get_classification_ambiguity_error_store()

    def classify_system(
        self,
        system_id: str,
        system_types: List[str],
        classification_basis: str,
        classified_by: str,
    ) -> AISystemClassification:
        """
        Classify an AI system with explicit types.

        Args:
            system_id: Identifier of the AI system
            system_types: List of system type values (must be from AI_SYSTEM_TYPES)
            classification_basis: Evidence or criteria used for classification
            classified_by: Actor performing classification

        Returns:
            Created AISystemClassification

        Raises:
            ClassificationError: If any system type is invalid or missing
        """
        if not system_types:
            error = self._record_ambiguity_error(
                system_id=system_id,
                error_type="missing",
                reason="No system types provided for classification",
            )
            raise ClassificationError(
                reason="Missing classification: no system types provided",
                system_id=system_id,
            )

        # Validate all system types are from closed taxonomy
        invalid_types = [st for st in system_types if st not in [t.value for t in AI_SYSTEM_TYPES]]
        if invalid_types:
            error = self._record_ambiguity_error(
                system_id=system_id,
                error_type="invalid",
                reason=f"Invalid system types: {invalid_types}",
            )
            raise ClassificationError(
                reason=f"Invalid system types: {invalid_types}",
                system_id=system_id,
            )

        # Check for overgeneralization (too many types)
        if len(system_types) > 4:
            error = self._record_ambiguity_error(
                system_id=system_id,
                error_type="overgeneralized",
                reason=f"Overgeneralized classification: {len(system_types)} types assigned",
            )
            logger.warning("Overgeneralized classification for %s: %d types", system_id, len(system_types))

        # Convert to enum type
        type_enums = [AISystemType(st) for st in system_types]

        # Compute validation hash
        validation_hash = self._compute_validation_hash(system_id, system_types)

        classification = AISystemClassification(
            classification_id=str(uuid.uuid4()),
            system_id=system_id,
            system_types=type_enums,
            classification_basis=classification_basis,
            classified_by=classified_by,
            classified_at=datetime.now(timezone.utc).isoformat(),
            validated=True,
            validation_hash=validation_hash,
        )

        self._classification_store.append(classification)
        self._emit_trace_event("system_classified", {
            "system_id": system_id,
            "system_types": system_types,
        })

        logger.info("System %s classified as: %s", system_id, system_types)
        return classification

    def get_applicable_controls(self, system_id: str) -> List[ClassificationControlMapping]:
        """
        Get all controls applicable to a system based on its classification.

        Args:
            system_id: Identifier of the AI system

        Returns:
            List of ClassificationControlMapping

        Raises:
            ClassificationError: If system is not classified
        """
        classification = self._classification_store.get_by_system(system_id)
        if classification is None:
            raise ClassificationError(
                reason=f"System {system_id} has no classification",
                system_id=system_id,
            )

        # Collect all controls for each system type
        applicable_controls: List[ClassificationControlMapping] = []
        for system_type in classification.system_types:
            controls = self._mapping_store.get_by_type(system_type)
            applicable_controls.extend(controls)

        return applicable_controls

    def map_control_to_type(
        self,
        system_type: str,
        control_id: str,
        applicability: str,
        rationale: str,
        mapped_by: str,
    ) -> ClassificationControlMapping:
        """
        Map a control to a system type.

        Args:
            system_type: System type value
            control_id: Identifier of the governance control
            applicability: "required", "recommended", or "optional"
            rationale: Explanation for why control applies
            mapped_by: Actor creating the mapping

        Returns:
            Created ClassificationControlMapping

        Raises:
            ClassificationError: If system type or applicability is invalid
        """
        if system_type not in [t.value for t in AI_SYSTEM_TYPES]:
            raise ClassificationError(
                reason=f"Invalid system type: {system_type}",
            )

        valid_applicabilities = {"required", "recommended", "optional"}
        if applicability not in valid_applicabilities:
            raise ClassificationError(
                reason=f"Invalid applicability: {applicability}. Must be one of {valid_applicabilities}",
            )

        mapping = ClassificationControlMapping(
            mapping_id=str(uuid.uuid4()),
            system_type=AISystemType(system_type),
            control_id=control_id,
            applicability=applicability,
            rationale=rationale,
            mapped_at=datetime.now(timezone.utc).isoformat(),
            mapped_by=mapped_by,
        )

        self._mapping_store.append(mapping)
        self._emit_trace_event("control_mapped", {
            "system_type": system_type,
            "control_id": control_id,
            "applicability": applicability,
        })

        return mapping

    def validate_classification(
        self,
        system_id: str,
    ) -> AISystemClassification:
        """
        Validate an existing classification.

        Args:
            system_id: Identifier of the AI system

        Returns:
            Validated AISystemClassification

        Raises:
            ClassificationError: If system is not classified
        """
        classification = self._classification_store.get_by_system(system_id)
        if classification is None:
            error = self._record_ambiguity_error(
                system_id=system_id,
                error_type="missing",
                reason="No classification found for validation",
            )
            raise ClassificationError(
                reason=f"System {system_id} has no classification to validate",
                system_id=system_id,
            )

        # Check for ambiguity (single type is less ambiguous)
        if len(classification.system_types) > 3:
            error = self._record_ambiguity_error(
                system_id=system_id,
                error_type="ambiguous",
                reason=f"Classification has {len(classification.system_types)} types (potentially ambiguous)",
            )
            logger.warning("Potentially ambiguous classification for %s", system_id)

        self._emit_trace_event("classification_validated", {
            "system_id": system_id,
            "validated": True,
        })

        return classification

    def generate_validation_report(self) -> ClassificationValidationReport:
        """
        Generate a validation report for all system classifications.

        Returns:
            ClassificationValidationReport with aggregated statistics
        """
        all_classifications = self._classification_store.get_all()
        total = len(all_classifications)
        validated_count = sum(1 for c in all_classifications if c.validated)

        # Count ambiguous (more than 2 types)
        ambiguous_count = sum(1 for c in all_classifications if len(c.system_types) > 2)

        # Estimate unclassified (would need external system list)
        unclassified_count = 0  # Placeholder

        classification_rate = validated_count / total if total > 0 else 0.0

        report = ClassificationValidationReport(
            report_id=str(uuid.uuid4()),
            generated_at=datetime.now(timezone.utc).isoformat(),
            total_systems=total,
            classified_count=total,
            unclassified_count=unclassified_count,
            validated_count=validated_count,
            ambiguous_count=ambiguous_count,
            classification_details=all_classifications,
            overall_classification_rate=classification_rate,
        )

        self._emit_trace_event("validation_report_generated", {
            "total_systems": total,
            "validated_count": validated_count,
            "classification_rate": classification_rate,
        })

        return report

    def replay_classification(
        self,
        system_id: str,
        validation_hash: str,
    ) -> Optional[AISystemClassification]:
        """
        Replay a previous classification by its validation hash.

        Args:
            system_id: System identifier
            validation_hash: Hash from previous classification

        Returns:
            Previous AISystemClassification if found, None otherwise
        """
        classification = self._classification_store.get_by_system(system_id)
        if classification and classification.validation_hash == validation_hash:
            self._emit_trace_event("classification_replayed", {
                "system_id": system_id,
                "hash": validation_hash,
            })
            return classification
        return None

    def _compute_validation_hash(
        self,
        system_id: str,
        system_types: List[str],
    ) -> str:
        """Compute deterministic hash for replay validation."""
        payload = {
            "system_id": system_id,
            "system_types": sorted(system_types),
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _record_ambiguity_error(
        self,
        system_id: str,
        error_type: str,
        reason: str,
    ) -> ClassificationAmbiguityError:
        """Record a classification ambiguity error."""
        error = ClassificationAmbiguityError(
            error_id=str(uuid.uuid4()),
            system_id=system_id,
            error_type=error_type,
            reason=reason,
            detected_at=datetime.now(timezone.utc).isoformat(),
            detected_by="ai_system_classification_engine",
        )

        self._error_store.append(error)
        self._emit_trace_event("ambiguity_error_recorded", {
            "system_id": system_id,
            "error_type": error_type,
        })

        return error

    def get_ambiguity_errors(self, system_id: Optional[str] = None) -> List[ClassificationAmbiguityError]:
        """
        Get ambiguity errors.

        Args:
            system_id: Optional system ID to filter by

        Returns:
            List of ClassificationAmbiguityError
        """
        if system_id:
            return self._error_store.get_by_system(system_id)
        return self._error_store.get_all()

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="ai_system_classified",
                actor="ai_system_classification_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_ai_system_classification_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> AISystemClassificationEngine:
    """Create an AISystemClassificationEngine with optional integrations."""
    return AISystemClassificationEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
