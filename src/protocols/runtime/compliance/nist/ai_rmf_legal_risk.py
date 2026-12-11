"""
WQ-UNI-3460 — NIST AI RMF M4.1 Legal-Risk Mapping Module.

Implements subcategory M4.1 (Map function) of NIST AI Risk Management
Framework: mapping AI systems to applicable statutes, regulations, and
cross-framework controls per jurisdiction.

Trigger: AI system in inventory has no LegalRiskMapping, or a registered
mapping declares a jurisdiction with no mapped controls.

UCL control: UCL-046
Regulatory basis: NIST AI RMF (2023), Map function, subcategory M4.1
                  (legal/regulatory risk).
Architect design: team/handoffs/WQ-UNI-3460_architect_design.md
"""

from __future__ import annotations

import enum
import re
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only when writer unavailable
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# Module-level NIST mapping literals (REQ-3460-007)
# ---------------------------------------------------------------------------

NIST_AI_RMF_SUBCATEGORY = "M4.1"
NIST_AI_RMF_FUNCTION = "MAP"
FRAMEWORK_ID = "NIST-AI-RMF"


# ---------------------------------------------------------------------------
# FrameworkID enum (REQ-3460-001)
# ---------------------------------------------------------------------------

class FrameworkID(str, enum.Enum):
    """Cross-reference targets discovered in runtime/compliance/."""
    EU_AI_ACT = "EU_AI_ACT"
    GDPR = "GDPR"
    NIST_AI_RMF = "NIST_AI_RMF"
    SOC2 = "SOC2"
    ISO_42001 = "ISO_42001"
    ISO_27001 = "ISO_27001"
    CA_BILL_194 = "CA_BILL_194"
    LGPD = "LGPD"
    HIPAA = "HIPAA"
    CFR_PART_2 = "CFR_PART_2"
    CCPA = "CCPA"
    UK_REGULATORY = "UK_REGULATORY"
    AU_REGULATORY = "AU_REGULATORY"
    NZ_REGULATORY = "NZ_REGULATORY"
    SG_REGULATORY = "SG_REGULATORY"
    BR_REGULATORY = "BR_REGULATORY"
    EIDAS = "EIDAS"
    FTC = "FTC"
    FDA = "FDA"
    ONC = "ONC"
    FEDRAMP = "FEDRAMP"
    PCI_DSS = "PCI_DSS"
    SR_11_7 = "SR_11_7"
    SEC_REG_SCI = "SEC_REG_SCI"
    NIS2 = "NIS2"
    CRA = "CRA"
    AKU_OKU = "AKU_OKU"


_FRAMEWORK_VALUES: frozenset[str] = frozenset(f.value for f in FrameworkID)


# ---------------------------------------------------------------------------
# Jurisdiction validation (REQ-3460-005)
# ---------------------------------------------------------------------------

_JURISDICTION_RE = re.compile(r"^([A-Z]{2}|EU|GLOBAL)$")


def _is_valid_jurisdiction(jurisdiction: str) -> bool:
    return bool(_JURISDICTION_RE.match(jurisdiction))


# ---------------------------------------------------------------------------
# Dataclasses (REQ-3460-001, REQ-3460-002)
# ---------------------------------------------------------------------------

_ALLOWED_PATH_PREFIXES = ("runtime/compliance/", "framework_library/")


@dataclass(frozen=True)
class ControlReference:
    """Frozen reference to a control in a peer compliance framework."""
    framework_id: str
    control_id: str
    source_module_path: str

    def __post_init__(self) -> None:
        if not self.framework_id:
            raise ValueError("framework_id must be non-empty")
        if self.framework_id not in _FRAMEWORK_VALUES:
            raise ValueError(
                f"framework_id '{self.framework_id}' is not a known FrameworkID"
            )
        if not self.control_id:
            raise ValueError("control_id must be non-empty")
        if not self.source_module_path:
            raise ValueError("source_module_path must be non-empty")
        if not self.source_module_path.startswith(_ALLOWED_PATH_PREFIXES):
            raise ValueError(
                "source_module_path must start with 'runtime/compliance/' "
                "or 'framework_library/'"
            )


@dataclass(frozen=True)
class LegalRiskMapping:
    """Frozen mapping of an AI system to its legal-risk surface."""
    system_id: str
    jurisdiction: str
    statutes: tuple[str, ...]
    regulations: tuple[str, ...]
    mapped_controls: tuple[ControlReference, ...]
    assessed_at: str
    assessor: str

    def __post_init__(self) -> None:
        if not self.system_id:
            raise ValueError("system_id must be non-empty")
        if not _is_valid_jurisdiction(self.jurisdiction):
            raise ValueError(
                f"jurisdiction '{self.jurisdiction}' must match "
                "^([A-Z]{2}|EU|GLOBAL)$"
            )
        if len(self.statutes) + len(self.regulations) < 1:
            raise ValueError(
                "statutes and regulations cannot both be empty"
            )
        if len(self.mapped_controls) < 1:
            raise ValueError("mapped_controls must be non-empty")
        try:
            datetime.fromisoformat(self.assessed_at)
        except (ValueError, TypeError) as exc:
            raise ValueError(
                f"assessed_at '{self.assessed_at}' is not ISO 8601 parseable"
            ) from exc
        if not self.assessor:
            raise ValueError("assessor must be non-empty")


# ---------------------------------------------------------------------------
# Registry state (REQ-3460-003, REQ-3460-004)
# ---------------------------------------------------------------------------

_REGISTRY: dict[tuple[str, str], LegalRiskMapping] = {}
_LOCK = threading.Lock()


def register_legal_risk_mapping(mapping: LegalRiskMapping) -> None:
    """Insert/replace in the registry, keyed by (system_id, jurisdiction)."""
    key = (mapping.system_id, mapping.jurisdiction)
    with _LOCK:
        _REGISTRY[key] = mapping


def get_mappings_for_system(system_id: str) -> tuple[LegalRiskMapping, ...]:
    """Return all mappings for system_id, ordered by jurisdiction ascending."""
    with _LOCK:
        found = [m for (sid, _), m in _REGISTRY.items() if sid == system_id]
    found.sort(key=lambda m: m.jurisdiction)
    return tuple(found)


def clear_registry() -> None:
    """Test-only helper. Reset the module-level registry."""
    with _LOCK:
        _REGISTRY.clear()


# ---------------------------------------------------------------------------
# Inventory coverage evaluation + violation emission (REQ-3460-006)
# ---------------------------------------------------------------------------

def _emit_missing_mapping_violation(
    system_id: str,
    control_writer: "ControlViolationWriter",
    incident_engine: Any,
    detected_at: str,
) -> None:
    if not _CONTROL_VIOLATION_AVAILABLE:  # pragma: no cover - import guard
        return
    record = ControlViolationRecord(
        control_id="UCL-046",
        rule_id="nist-rmf-m4-1-missing-mapping",
        actor_id=system_id,
        violation_type="nist_rmf_m4_1_missing_mapping",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "legal-risk mapping registry"
        ),
    )
    trace_id = f"legal-risk-violation-{uuid.uuid4().hex[:8]}"
    control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if incident_engine:
        canonical_incident_emit(violation=record, engine=incident_engine)


def _emit_empty_controls_violation(
    system_id: str,
    control_writer: "ControlViolationWriter",
    incident_engine: Any,
    detected_at: str,
) -> None:  # pragma: no cover - guards a runtime-only deserialisation path
    if not _CONTROL_VIOLATION_AVAILABLE:
        return
    record = ControlViolationRecord(
        control_id="UCL-046",
        rule_id="nist-rmf-m4-1-empty-controls",
        actor_id=system_id,
        violation_type="nist_rmf_m4_1_empty_controls",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis=(
            "role_descriptions.md: Engineering §Owns — implementation; "
            "legal-risk mapping registry"
        ),
    )
    trace_id = f"legal-risk-empty-{uuid.uuid4().hex[:8]}"
    control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if incident_engine:
        canonical_incident_emit(violation=record, engine=incident_engine)


def evaluate_inventory_coverage(
    system_ids: Iterable[str],
    control_writer: Optional["ControlViolationWriter"] = None,
    incident_engine: Any = None,
) -> tuple[str, ...]:
    """
    Return system_ids missing any LegalRiskMapping.

    If control_writer is provided, emit a ControlViolationRecord per missing
    system (violation_type='nist_rmf_m4_1_missing_mapping').
    """
    missing: list[str] = []
    detected_at = datetime.now(timezone.utc).isoformat()
    for sid in system_ids:
        if not get_mappings_for_system(sid):
            missing.append(sid)
            if control_writer is not None:
                _emit_missing_mapping_violation(
                    sid, control_writer, incident_engine, detected_at
                )
    return tuple(missing)


# ---------------------------------------------------------------------------
# Crosswalk extension point (REQ-3460-008)
# ---------------------------------------------------------------------------

def crosswalk_provider() -> Optional[Any]:
    """
    Extension point for WQ-UNI-3465 (framework_library/nist_ai_rmf_crosswalk.py).

    When the crosswalk package becomes available, this function will lazily
    import and return a CrosswalkProvider exposing:
        - lookup(framework_id, control_id) -> tuple[ControlReference, ...]
        - candidates_for_statute(statute) -> tuple[ControlReference, ...]

    Until WQ-UNI-3465 lands, this returns None. Callers MUST handle None.
    """
    return None
