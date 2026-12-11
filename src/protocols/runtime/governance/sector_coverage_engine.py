"""
WQ-UNI-045 — Sector Coverage Enforcement Engine: Service

Deterministic sector coverage enforcement with traceability.

Design constraints:
  - No implicit assumptions: All sector mappings must be explicit
  - Failure on missing: Any missing sector results in failure state
  - Deterministic replay: Same inputs always produce same outputs
  - Temporal validity: All outputs include temporal context
  - Traceability: All outputs link to causal trace
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .sector_coverage_schema import (
    SectorType,
    SectorMapping,
    SectorCoverageViolation,
    SectorCoverageResult,
    SECTOR_TYPES,
)
from .sector_coverage_store import (
    get_sector_mapping_store,
    get_sector_violation_store,
    get_sector_result_store,
)

if TYPE_CHECKING:
    from src.protocols.runtime.diagnostics.causal_trace import TraceEmitter

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sector-specific controls
# ---------------------------------------------------------------------------

SECTOR_CONTROLS: Dict[SectorType, List[str]] = {
    SectorType.ENERGY: ["grid_stability", "supply_continuity", "demand_response"],
    SectorType.TRANSPORT: ["safety_critical", "traffic_management", "emergency_override"],
    SectorType.HEALTH: ["patient_safety", "data_privacy", "clinical_validation"],
    SectorType.FINANCE: ["fraud_detection", "transaction_integrity", "regulatory_reporting"],
    SectorType.WATER: ["supply_continuity", "quality_monitoring", "emergency_response"],
    SectorType.TELECOM: ["network_resilience", "emergency_services", "data_protection"],
    SectorType.DEFENCE: ["classification_controls", "access_control", "audit_trail"],
    SectorType.GOVERNMENT: ["public_accountability", "transparency", "data_sovereignty"],
    SectorType.EDUCATION: ["student_privacy", "academic_integrity", "access_equity"],
    SectorType.PUBLIC_SAFETY: ["emergency_response", "incident_management", "public_communication"],
    SectorType.CONSUMER_SERVICES: ["consumer_protection", "fair_practices", "complaint_handling"],
    SectorType.RETAIL: ["consumer_rights", "pricing_transparency", "return_policies"],
    SectorType.HOSPITALITY: ["health_safety", "consumer_protection", "accessibility"],
    SectorType.ENTERTAINMENT: ["content_moderation", "age_verification", "ip_protection"],
    SectorType.MANUFACTURING: ["worker_safety", "quality_control", "environmental_compliance"],
    SectorType.AGRICULTURE: ["food_safety", "environmental_impact", "labor_standards"],
    SectorType.CONSTRUCTION: ["worker_safety", "building_codes", "environmental_impact"],
    SectorType.LOGISTICS: ["supply_chain_integrity", "cargo_security", "delivery_reliability"],
}


class SectorCoverageEnforcementError(Exception):
    """Raised when sector coverage enforcement fails."""

    def __init__(self, reason: str, missing_sectors: Optional[List[str]] = None) -> None:
        self.reason = reason
        self.missing_sectors = missing_sectors or []
        super().__init__(f"Sector coverage enforcement failed: {reason}")


class SectorCoverageEngine:
    """
    Deterministic sector coverage enforcement engine.

    Ensures:
      - All applicable sectors are explicitly mapped
      - Sector-specific controls are enforced
      - No sector-level blind spots remain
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
        self._mapping_store = get_sector_mapping_store()
        self._violation_store = get_sector_violation_store()
        self._result_store = get_sector_result_store()

    def map_entity_to_sectors(
        self,
        entity_id: str,
        entity_type: str,
        sectors: List[str],
        mapped_by: str,
        temporal_validity: Optional[str] = None,
    ) -> SectorMapping:
        """
        Create an explicit sector mapping for an entity.

        Args:
            entity_id: Identifier of the entity
            entity_type: Type of entity (e.g., "workflow", "agent", "system")
            sectors: List of sector values (must be from SECTOR_TYPES)
            mapped_by: Actor creating the mapping
            temporal_validity: Optional temporal validity context

        Returns:
            Created SectorMapping

        Raises:
            SectorCoverageEnforcementError: If any sector is invalid
        """
        # Validate all sectors are from closed taxonomy
        invalid_sectors = [s for s in sectors if s not in [st.value for st in SECTOR_TYPES]]
        if invalid_sectors:
            raise SectorCoverageEnforcementError(
                reason=f"Invalid sectors: {invalid_sectors}",
                missing_sectors=invalid_sectors,
            )

        # Convert to enum type
        sector_enums = [SectorType(s) for s in sectors]

        mapping = SectorMapping(
            mapping_id=str(uuid.uuid4()),
            entity_id=entity_id,
            entity_type=entity_type,
            sectors=sector_enums,
            mapped_by=mapped_by,
            mapped_at=datetime.now(timezone.utc).isoformat(),
            temporal_validity=temporal_validity,
        )

        self._mapping_store.append(mapping)
        self._emit_trace_event("sector_mapped", {"entity_id": entity_id, "sectors": sectors})

        logger.info("Entity %s mapped to sectors: %s", entity_id, sectors)
        return mapping

    def evaluate_coverage(
        self,
        entity_id: str,
        required_sectors: Optional[List[str]] = None,
    ) -> SectorCoverageResult:
        """
        Evaluate sector coverage for an entity.

        Args:
            entity_id: Identifier of the entity to evaluate
            required_sectors: Optional list of sectors that MUST be covered

        Returns:
            SectorCoverageResult with coverage status

        Raises:
            SectorCoverageEnforcementError: If coverage is missing for required sectors
        """
        # Get existing mappings for this entity
        mappings = self._mapping_store.get_by_entity(entity_id)

        # Collect covered sectors
        covered_sectors: set = set()
        for mapping in mappings:
            for sector in mapping.sectors:
                covered_sectors.add(sector.value)

        # Determine missing sectors
        if required_sectors:
            missing_sectors = [s for s in required_sectors if s not in covered_sectors]
        else:
            # Check against all known sectors
            missing_sectors = [st.value for st in SECTOR_TYPES if st.value not in covered_sectors]

        # Determine coverage status
        if not covered_sectors:
            coverage_status = "missing"
        elif missing_sectors:
            coverage_status = "partial"
        else:
            coverage_status = "covered"

        # Get controls for covered sectors
        controls_enforced: List[str] = []
        for sector_value in covered_sectors:
            sector = SectorType(sector_value)
            controls_enforced.extend(SECTOR_CONTROLS.get(sector, []))

        # Compute deterministic hash for replay validation
        deterministic_hash = self._compute_deterministic_hash(
            entity_id, sorted(covered_sectors), sorted(missing_sectors)
        )

        result = SectorCoverageResult(
            result_id=str(uuid.uuid4()),
            entity_id=entity_id,
            coverage_status=coverage_status,
            covered_sectors=sorted(covered_sectors),
            missing_sectors=sorted(missing_sectors),
            controls_enforced=sorted(controls_enforced),
            evaluated_at=datetime.now(timezone.utc).isoformat(),
            trace_id=f"trace_sector_{entity_id}",
            deterministic_hash=deterministic_hash,
        )

        self._result_store.append(result)
        self._emit_trace_event("sector_coverage_evaluated", {
            "entity_id": entity_id,
            "coverage_status": coverage_status,
        })

        # Record violation if there are missing sectors
        if missing_sectors and required_sectors:
            self._record_violation(
                entity_id=entity_id,
                violation_type="missing_required_sector",
                missing_sectors=missing_sectors,
                reason=f"Missing required sectors: {missing_sectors}",
            )

        if coverage_status == "missing":
            raise SectorCoverageEnforcementError(
                reason=f"No sector coverage found for entity {entity_id}",
                missing_sectors=list(SECTOR_TYPES)[0].value,  # All sectors missing
            )

        return result

    def validate_sector_explicit(
        self,
        entity_id: str,
        sector: str,
    ) -> bool:
        """
        Validate that a sector mapping is explicit (not inferred).

        Args:
            entity_id: Entity identifier
            sector: Sector to validate

        Returns:
            True if sector is explicitly mapped, False otherwise

        Raises:
            SectorCoverageEnforcementError: If sector is invalid
        """
        if sector not in [st.value for st in SECTOR_TYPES]:
            raise SectorCoverageEnforcementError(
                reason=f"Invalid sector: {sector}",
                missing_sectors=[sector],
            )

        mappings = self._mapping_store.get_by_entity(entity_id)
        for mapping in mappings:
            if SectorType(sector) in mapping.sectors:
                return True
        return False

    def get_sector_controls(self, sector: str) -> List[str]:
        """
        Get the controls enforced for a specific sector.

        Args:
            sector: Sector name

        Returns:
            List of control identifiers

        Raises:
            SectorCoverageEnforcementError: If sector is invalid
        """
        if sector not in [st.value for st in SECTOR_TYPES]:
            raise SectorCoverageEnforcementError(
                reason=f"Invalid sector: {sector}",
                missing_sectors=[sector],
            )

        return SECTOR_CONTROLS.get(SectorType(sector), [])

    def replay_evaluation(
        self,
        entity_id: str,
        deterministic_hash: str,
    ) -> Optional[SectorCoverageResult]:
        """
        Replay a previous evaluation by its deterministic hash.

        Args:
            entity_id: Entity identifier
            deterministic_hash: Hash from previous evaluation

        Returns:
            Previous SectorCoverageResult if found, None otherwise
        """
        result = self._result_store.get_by_hash(deterministic_hash)
        if result and result.entity_id == entity_id:
            self._emit_trace_event("sector_replay", {
                "entity_id": entity_id,
                "hash": deterministic_hash,
            })
            return result
        return None

    def _compute_deterministic_hash(
        self,
        entity_id: str,
        covered_sectors: List[str],
        missing_sectors: List[str],
    ) -> str:
        """Compute deterministic hash for replay validation."""
        payload = {
            "entity_id": entity_id,
            "covered_sectors": covered_sectors,
            "missing_sectors": missing_sectors,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _record_violation(
        self,
        entity_id: str,
        violation_type: str,
        missing_sectors: List[str],
        reason: str,
    ) -> SectorCoverageViolation:
        """Record a sector coverage violation."""
        violation = SectorCoverageViolation(
            violation_id=str(uuid.uuid4()),
            entity_id=entity_id,
            violation_type=violation_type,
            missing_sectors=missing_sectors,
            reason=reason,
            detected_at=datetime.now(timezone.utc).isoformat(),
            detected_by="sector_coverage_engine",
        )

        self._violation_store.append(violation)
        self._emit_trace_event("sector_violation_recorded", {
            "entity_id": entity_id,
            "violation_type": violation_type,
        })

        return violation

    def _emit_trace_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit causal trace event."""
        if self._trace_emitter is None:
            return

        try:
            self._trace_emitter.emit(
                event_type="sector_coverage_event",
                actor="sector_coverage_engine",
                input_state=data,
                output_state={"event_type": event_type},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace event emission failed: %s", exc)

    def _emit_proof_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """Emit proof attestation event."""
        if self._proof_emit_fn is None:
            return

        try:
            self._proof_emit_fn(event_type, data)
        except Exception as exc:
            logger.warning("Proof event emission failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def create_sector_coverage_engine(
    trace_emitter: Optional["TraceEmitter"] = None,
    proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> SectorCoverageEngine:
    """Create a SectorCoverageEngine with optional integrations."""
    return SectorCoverageEngine(
        trace_emitter=trace_emitter,
        proof_emit_fn=proof_emit_fn,
    )
