"""
WQ-UNI-3453 — NIST AI RMF Third-Party + Foundation-Model Supply Chain Register.

Implements supply chain governance for NIST AI Risk Management Framework (AI RMF),
covering third-party dependency inventory, foundation-model provenance, supplier
risk records, and contingency / fallback plan enforcement.

Trigger: AI system depends on a third-party component, foundation model, dataset,
hardware, or API service without registered contingency, provenance, or supplier
risk treatment.

UCL control: UCL-053
EVF instrument: nist-ai-rmf-supply-chain-v1
Regulatory basis: NIST AI RMF (2023), Govern §6 + Manage §3

NIST subcategories covered:
    G6.1  — third-party inventory
    G6.2  — foundation model provenance
    Mn3.1 — supplier risk treatment
    Mn3.2 — contingency / fallback
"""

from __future__ import annotations

import enum
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover - defensive parity with ai_rmf_govern.py
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore


# ---------------------------------------------------------------------------
# NIST subcategory literals (NOT enum members — WQ-UNI-3463 owns enum expansion)
# ---------------------------------------------------------------------------

NIST_SUBCATEGORY_INVENTORY = "G6.1"
NIST_SUBCATEGORY_FOUNDATION_PROVENANCE = "G6.2"
NIST_SUBCATEGORY_SUPPLIER_RISK = "Mn3.1"
NIST_SUBCATEGORY_CONTINGENCY = "Mn3.2"


_VALID_RISK_LEVELS = frozenset({"low", "medium", "high", "critical"})


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class DependencyType(str, enum.Enum):
    FOUNDATION_MODEL = "foundation_model"
    LIBRARY = "library"
    API_SERVICE = "api_service"
    DATASET = "dataset"
    HARDWARE = "hardware"


class LicenseRisk(str, enum.Enum):
    PERMISSIVE = "permissive"
    COPYLEFT = "copyleft"
    PROPRIETARY = "proprietary"
    UNKNOWN = "unknown"


class SLATier(str, enum.Enum):
    GOLD = "gold"
    SILVER = "silver"
    BRONZE = "bronze"
    NONE = "none"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SupplyChainContingencyError(ValueError):
    """Raised when a ThirdPartyDependency is registered without contingency text."""


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ThirdPartyDependency:
    dependency_id: str
    provider: str
    type: DependencyType
    license: LicenseRisk
    sla: SLATier
    sla_expires_at: Optional[str]
    exit_plan: str
    failure_mode: str
    fallback_plan: str
    registered_at: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["type"] = self.type.value
        d["license"] = self.license.value
        d["sla"] = self.sla.value
        return d


@dataclass(frozen=True)
class FoundationModelInventory:
    model_id: str
    provider: str
    model_family: str
    version: str
    provenance_hash: Optional[str]
    license: LicenseRisk
    dependency_id: str
    registered_at: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["license"] = self.license.value
        return d


@dataclass(frozen=True)
class SupplierRiskRecord:
    dependency_id: str
    risk_level: str
    assessment_notes: str
    assessed_at: str
    assessor: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class SupplyChainAssessment:
    system_id: str
    dependencies: tuple
    foundation_models: tuple
    risk_records: tuple
    violations: tuple
    complete: bool
    generated_at: str

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "dependencies": [d.to_dict() for d in self.dependencies],
            "foundation_models": [m.to_dict() for m in self.foundation_models],
            "risk_records": [r.to_dict() for r in self.risk_records],
            "violations": list(self.violations),
            "complete": self.complete,
            "generated_at": self.generated_at,
        }


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_blank(s: str) -> bool:
    return not isinstance(s, str) or not s.strip()


class SupplyChainRegister:
    FRAMEWORK_ID = "NIST-AI-RMF"
    UCL_CONTROL = "UCL-053"

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine=None,
    ) -> None:
        self._lock = threading.Lock()
        self._dependencies: list = []
        self._foundation_models: list = []
        self._risk_records: list = []
        self._control_writer = control_writer
        self._incident_engine = incident_engine

    # -- registration ------------------------------------------------------

    def register_third_party(
        self,
        provider: str,
        type: DependencyType,
        license: LicenseRisk,
        sla: SLATier,
        exit_plan: str,
        failure_mode: str,
        fallback_plan: str,
        sla_expires_at: Optional[str] = None,
        dependency_id: Optional[str] = None,
    ) -> ThirdPartyDependency:
        if _is_blank(provider):
            raise ValueError("provider must be non-empty")
        if _is_blank(exit_plan):
            raise ValueError("exit_plan must be non-empty")
        if _is_blank(failure_mode):
            raise SupplyChainContingencyError(
                "failure_mode must be non-empty (NIST AI RMF Mn3.2)"
            )
        if _is_blank(fallback_plan):
            raise SupplyChainContingencyError(
                "fallback_plan must be non-empty (NIST AI RMF Mn3.2)"
            )
        if sla is SLATier.NONE:
            expires = None
        else:
            expires = sla_expires_at

        dep_id = dependency_id if dependency_id else uuid.uuid4().hex
        dep = ThirdPartyDependency(
            dependency_id=dep_id,
            provider=provider,
            type=type,
            license=license,
            sla=sla,
            sla_expires_at=expires,
            exit_plan=exit_plan,
            failure_mode=failure_mode,
            fallback_plan=fallback_plan,
            registered_at=_now_iso(),
        )
        with self._lock:
            self._dependencies.append(dep)
        return dep

    def register_foundation_model(
        self,
        model_id: str,
        provider: str,
        model_family: str,
        version: str,
        license: LicenseRisk,
        dependency_id: str,
        provenance_hash: Optional[str] = None,
    ) -> FoundationModelInventory:
        if _is_blank(model_id):
            raise ValueError("model_id must be non-empty")
        if _is_blank(provider):
            raise ValueError("provider must be non-empty")
        if _is_blank(model_family):
            raise ValueError("model_family must be non-empty")
        if _is_blank(version):
            raise ValueError("version must be non-empty")
        if _is_blank(dependency_id):
            raise ValueError("dependency_id must be non-empty")

        fm = FoundationModelInventory(
            model_id=model_id,
            provider=provider,
            model_family=model_family,
            version=version,
            provenance_hash=provenance_hash,
            license=license,
            dependency_id=dependency_id,
            registered_at=_now_iso(),
        )
        with self._lock:
            self._foundation_models.append(fm)
        return fm

    def record_supplier_risk(
        self,
        dependency_id: str,
        risk_level: str,
        assessment_notes: str,
        assessor: str,
    ) -> SupplierRiskRecord:
        if _is_blank(dependency_id):
            raise ValueError("dependency_id must be non-empty")
        if risk_level not in _VALID_RISK_LEVELS:
            raise ValueError(
                f"risk_level must be one of {sorted(_VALID_RISK_LEVELS)}"
            )
        if _is_blank(assessment_notes):
            raise ValueError("assessment_notes must be non-empty")
        if _is_blank(assessor):
            raise ValueError("assessor must be non-empty")

        rec = SupplierRiskRecord(
            dependency_id=dependency_id,
            risk_level=risk_level,
            assessment_notes=assessment_notes,
            assessed_at=_now_iso(),
            assessor=assessor,
        )
        with self._lock:
            self._risk_records.append(rec)
        return rec

    # -- listings ----------------------------------------------------------

    def list_dependencies(self) -> tuple:
        with self._lock:
            return tuple(self._dependencies)

    def list_foundation_models(self) -> tuple:
        with self._lock:
            return tuple(self._foundation_models)

    def list_risk_records(self) -> tuple:
        with self._lock:
            return tuple(self._risk_records)

    # -- evaluation --------------------------------------------------------

    def evaluate(self, system_id: str) -> SupplyChainAssessment:
        with self._lock:
            deps = tuple(self._dependencies)
            fms = tuple(self._foundation_models)
            risks = tuple(self._risk_records)

        violations: list = []
        generated_at = _now_iso()
        now = datetime.now(timezone.utc)

        # Condition 1 — contingency gap (defence-in-depth re-validation)
        for dep in deps:
            if _is_blank(dep.failure_mode) or _is_blank(dep.fallback_plan):
                msg = (
                    f"dependency {dep.dependency_id} missing contingency "
                    f"(failure_mode/fallback_plan)"
                )
                violations.append(msg)
                self._emit(
                    system_id=system_id,
                    rule_id="nist-rmf-supply-chain-contingency-gap",
                    detected_at=generated_at,
                )

        # Condition 2 — foundation model provenance gap
        for fm in fms:
            if _is_blank(fm.provenance_hash or ""):
                msg = (
                    f"foundation model {fm.model_id} missing provenance_hash"
                )
                violations.append(msg)
                self._emit(
                    system_id=system_id,
                    rule_id="nist-rmf-supply-chain-provenance-gap",
                    detected_at=generated_at,
                )

        # Condition 3 — SLA expired
        for dep in deps:
            if dep.sla is SLATier.NONE:
                continue
            if not dep.sla_expires_at:
                continue
            try:
                exp = datetime.fromisoformat(dep.sla_expires_at)
            except ValueError:
                continue
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp < now:
                msg = (
                    f"dependency {dep.dependency_id} SLA expired "
                    f"at {dep.sla_expires_at}"
                )
                violations.append(msg)
                self._emit(
                    system_id=system_id,
                    rule_id="nist-rmf-supply-chain-sla-expired",
                    detected_at=generated_at,
                )

        return SupplyChainAssessment(
            system_id=system_id,
            dependencies=deps,
            foundation_models=fms,
            risk_records=risks,
            violations=tuple(violations),
            complete=len(violations) == 0,
            generated_at=generated_at,
        )

    # -- emission ----------------------------------------------------------

    def _emit(self, system_id: str, rule_id: str, detected_at: str) -> None:
        if not self._control_writer:
            return
        record = ControlViolationRecord(
            control_id="UCL-053",
            rule_id=rule_id,
            actor_id=system_id,
            violation_type="nist_rmf_supply_chain_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis=(
                "role_descriptions.md: Engineering §Owns — implementation; "
                "SupplyChainRegister emission"
            ),
        )
        trace_id = f"supply-chain-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(
                violation=record, engine=self._incident_engine
            )
