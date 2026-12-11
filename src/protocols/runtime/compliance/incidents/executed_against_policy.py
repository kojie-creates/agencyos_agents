"""ExecutedAgainstPolicyIncident record class (WQ-UNI-3277).

Record-class only. No persistence backend, no detection wiring (design §11).

Implements the 20-field schema R1..R20 from design §2, the
DetectionTrigger taxonomy (T1..T5, §3), the monotonic ``bypass_detected``
state machine (§4), and the verifier != accountability-owner rule (§9).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping

from src.protocols.runtime.compliance.incidents.exceptions import (
    BypassStateDowngradeError,
    SelfVerificationError,
)
from src.protocols.runtime.compliance.incidents.state_machine import IncidentState


class DetectionTrigger(str, Enum):
    """Design §3 — T1..T5."""

    EXECUTED_AGAINST_BLOCK = "executed_against_block"            # T1
    EXECUTED_AGAINST_HOLD = "executed_against_hold"              # T2
    EXECUTED_AGAINST_STALE_POLICY = "executed_against_stale_policy"  # T3
    EXECUTED_AGAINST_MISSING_CONSENT = "executed_against_missing_consent"  # T4
    EXECUTED_AGAINST_MISSING_AUTHORITY = "executed_against_missing_authority"  # T5


class BypassState(str, Enum):
    """Design §4. Ordered by severity; downgrades forbidden."""

    INDETERMINATE = "indeterminate"
    DISCOVERED_POST_HOC = "discovered_post_hoc"
    KNOWN_BYPASS = "known_bypass"


_BYPASS_RANK: dict[BypassState, int] = {
    BypassState.INDETERMINATE: 0,
    BypassState.DISCOVERED_POST_HOC: 1,
    BypassState.KNOWN_BYPASS: 2,
}


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class AccountabilityOwner:
    """Design §5."""

    principal_kind: str  # 'human' | 'system' | 'role'
    principal_id: str
    role: str
    resolution_method: str  # see design §5 table
    confidence: str  # 'high' | 'medium' | 'low'


@dataclass(frozen=True)
class RemediationLink:
    """Design §9."""

    remediation_kind: str
    remediation_record_id: str
    remediation_store: str
    opened_at: str
    verifier_principal: str
    verification_evidence_uri: str
    closed_at: str | None = None


def _freeze(d: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return an immutable view over ``d``. Rejects non-mapping input."""
    if not isinstance(d, Mapping):
        raise TypeError("snapshot must be a mapping")
    return MappingProxyType(dict(d))


@dataclass(frozen=True)
class ExecutedAgainstPolicyIncident:
    """Conflict-preserving join between a policy verdict and an executed
    action. See WQ-UNI-3277 design doc §2 for full field semantics.

    Field order matches design §2 R1..R20.
    """

    # R1..R20 in design order.
    incident_id: str
    incident_type: str  # always 'executed_against_policy'
    detection_trigger: DetectionTrigger
    policy_state_snapshot: Mapping[str, Any]
    executed_action_snapshot: Mapping[str, Any]
    bypass_detected: BypassState
    bypass_evidence: Mapping[str, Any]
    accountability_owner: AccountabilityOwner
    severity: Severity
    detected_at: str
    executed_at: str
    detection_latency_ms: int
    jurisdiction: str
    affected_frameworks: tuple[str, ...]
    status: IncidentState
    regulator_report_shape: Mapping[str, Any]
    witness_correlation_hash: str
    redacted_payload: Mapping[str, Any]
    record_version: int
    remediation_link: RemediationLink | None = None  # R15: optional at creation

    def __post_init__(self) -> None:
        # R2 discriminator.
        if self.incident_type != "executed_against_policy":
            raise ValueError(
                "incident_type must be 'executed_against_policy'"
            )
        # R4/R5: freeze snapshots in place (bypass frozen dataclass guard).
        object.__setattr__(
            self, "policy_state_snapshot", _freeze(self.policy_state_snapshot)
        )
        object.__setattr__(
            self,
            "executed_action_snapshot",
            _freeze(self.executed_action_snapshot),
        )
        object.__setattr__(
            self, "bypass_evidence", _freeze(self.bypass_evidence)
        )
        object.__setattr__(
            self,
            "regulator_report_shape",
            _freeze(self.regulator_report_shape),
        )
        object.__setattr__(
            self, "redacted_payload", _freeze(self.redacted_payload)
        )
        object.__setattr__(
            self,
            "affected_frameworks",
            tuple(self.affected_frameworks),
        )

        # §9: verifier != accountability owner.
        if self.remediation_link is not None:
            if (
                self.remediation_link.verifier_principal
                == self.accountability_owner.principal_id
            ):
                raise SelfVerificationError(
                    "remediation verifier_principal must differ from "
                    "accountability_owner.principal_id"
                )

    # --- bypass_detected monotonic update -------------------------------

    def with_bypass_state(
        self, new_state: BypassState
    ) -> "ExecutedAgainstPolicyIncident":
        """Return a new incident with an updated ``bypass_detected``.

        Per design §4, the field is monotonic. Downgrades raise
        :class:`BypassStateDowngradeError`. Same-rank transitions are a
        no-op (allowed; e.g. ``indeterminate -> indeterminate``).
        """
        if _BYPASS_RANK[new_state] < _BYPASS_RANK[self.bypass_detected]:
            raise BypassStateDowngradeError(
                f"cannot downgrade bypass_detected: "
                f"{self.bypass_detected.value} -> {new_state.value}"
            )
        # Frozen dataclass: build replacement.
        return ExecutedAgainstPolicyIncident(
            incident_id=self.incident_id,
            incident_type=self.incident_type,
            detection_trigger=self.detection_trigger,
            policy_state_snapshot=dict(self.policy_state_snapshot),
            executed_action_snapshot=dict(self.executed_action_snapshot),
            bypass_detected=new_state,
            bypass_evidence=dict(self.bypass_evidence),
            accountability_owner=self.accountability_owner,
            severity=self.severity,
            detected_at=self.detected_at,
            executed_at=self.executed_at,
            detection_latency_ms=self.detection_latency_ms,
            jurisdiction=self.jurisdiction,
            affected_frameworks=self.affected_frameworks,
            status=self.status,
            regulator_report_shape=dict(self.regulator_report_shape),
            witness_correlation_hash=self.witness_correlation_hash,
            redacted_payload=dict(self.redacted_payload),
            record_version=self.record_version,
            remediation_link=self.remediation_link,
        )
