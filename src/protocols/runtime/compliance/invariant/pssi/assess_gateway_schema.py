"""
OBEXGATE PSSI — Assess Gateway Schema Contract
WQ-UNI-403 Phase 1 — Deliverable 2

Defines the schema contract for how DSI enters the Assess gateway and
determines where in the Assess flow DSI is consulted.

Architect guidance: DSI is advisory — low DSI triggers clarification or
elevated monitoring, not a hard block.

DSI Consultation Options:
  - Option A: pre-EVF (DSI gates before regulatory check) — REJECTED by architect
  - Option B: post-EVF advisory (DSI informs consequence model, not compliance gate) — ADOPTED

This module defines:
  1. DSISignalForAssess — the schema for DSI at the Assess gateway
  2. DSIConsultationOption — the resolved consultation mode
  3. PSSIAssessGatewayContract — the full contract definition

Shared coupling point: PSSI and Assess gateway share only these schema types.
No import dependency between PSSI and EVF.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# DSI Signal at the Assess Gateway
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DSISignalForAssess:
    """
    DSI signal as presented to the Assess gateway.

    Produced by PSSI capture hooks (Phase 2) and consumed by the Assess gateway
    schema contract. This is the ONLY shared coupling point between PSSI and
    the Assess/EVF gateway.

    Fields:
        score:       DSI output scalar from derive_dsi() — 0.0 to 1.0.
        factors:    List of signal names that contributed to the score
                    (for explainability in PRISM).
        latency_ms: Raw hesitation latency in ms — forwarded for audit
                    (not used in scoring, only for record).
    """
    score: float
    factors: tuple[str, ...]
    latency_ms: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "factors": list(self.factors),
            "latency_ms": self.latency_ms,
        }

    @classmethod
    def from_dsi_output(cls, dsi_output: "DSIOutput") -> DSISignalForAssess:
        """
        Adapt from the internal DSIOutput type.

        This is the ONLY place where PSSI internal types cross into the
        Assess gateway schema boundary.
        """
        # Avoid circular import — DSIOutput is imported only for type checking
        from src.protocols.runtime.compliance.invariant.pssi.dsi_derivation import DSIOutput
        if not isinstance(dsi_output, DSIOutput):
            raise TypeError(
                f"DSISignalForAssess.from_dsi_output requires DSIOutput, "
                f"got {type(dsi_output).__name__}"
            )
        return cls(
            score=dsi_output.score,
            factors=dsi_output.factors,
            latency_ms=dsi_output.latency_ms,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSISignalForAssess:
        """Validated constructor from dict."""
        if "score" not in data:
            raise ValueError("DSISignalForAssess.from_dict: missing required field 'score'")
        return cls(
            score=float(data["score"]),
            factors=tuple(str(f) for f in data.get("factors", [])),
            latency_ms=int(data.get("latency_ms", 0)),
        )


# ---------------------------------------------------------------------------
# DSI Consultation Mode
# ---------------------------------------------------------------------------


class DSIConsultationOption(Enum):
    """
    Where and how DSI is consulted within the Assess gateway.

    Architect-resolved (per WQ-UNI-403 handoff):
      DSI is advisory only — it informs consequence modelling and can trigger
      a clarification prompt or elevated monitoring, but it does NOT gate or
      block the EVF regulatory compliance check.

    Option A (pre-EVF advisory) was considered but rejected because:
      - EVF is the regulatory compliance gate and must run regardless of DSI.
      - Making DSI a pre-gate would give it blocking authority it is not
        designed to hold.
      - Regulatory compliance (EVF) is orthogonal to decision stability (DSI).

    Option B (post-EVF advisory) is adopted because:
      - EVF runs to completion without DSI influence.
      - DSI is then consulted for consequence-model enrichment and monitoring.
      - Low DSI may trigger clarification prompt or elevated monitoring, but
        the governance decision from EVF stands.
    """
    # REJECTED — DSI would gate before EVF regulatory check
    PRE_EVF_ADVISORY = "pre_evf_advisory"
    # ADOPTED — DSI is advisory after EVF has issued its decision
    POST_EVF_ADVISORY = "post_evf_advisory"


# ---------------------------------------------------------------------------
# DSI Threshold Policy
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DSIThresholdPolicy:
    """
    Configurable thresholds and actions for DSI at the Assess gateway.

    All thresholds are expressed as DSI score cutoffs. When DSI falls below
    a threshold, the corresponding action is triggered.

    Actions are advisory — they do not override EVF decisions.

    Fields:
        low_threshold:    DSI score below which action is triggered. Default 0.4.
        critical_threshold: DSI score below which critical action is triggered. Default 0.2.
        elevated_monitoring_action: Action label when low_threshold triggered.
        clarification_action: Action label when critical_threshold triggered.
        unavailable_is_critical: If True, missing DSI triggers critical_action.
    """
    low_threshold: float = 0.4
    critical_threshold: float = 0.2
    elevated_monitoring_action: str = "elevated_monitoring"
    clarification_action: str = "clarification_prompt"
    unavailable_is_critical: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "low_threshold": self.low_threshold,
            "critical_threshold": self.critical_threshold,
            "elevated_monitoring_action": self.elevated_monitoring_action,
            "clarification_action": self.clarification_action,
            "unavailable_is_critical": self.unavailable_is_critical,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSIThresholdPolicy:
        return cls(
            low_threshold=float(data.get("low_threshold", 0.4)),
            critical_threshold=float(data.get("critical_threshold", 0.2)),
            elevated_monitoring_action=str(data.get("elevated_monitoring_action", "elevated_monitoring")),
            clarification_action=str(data.get("clarification_action", "clarification_prompt")),
            unavailable_is_critical=bool(data.get("unavailable_is_critical", True)),
        )


# ---------------------------------------------------------------------------
# Assess Gateway Contract
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PSSIAssessGatewayContract:
    """
    The full schema contract for PSSI → Assess gateway integration.

    This dataclass documents the integration contract and is used:
      1. As a schema reference for both PSSI and Assess gateway implementations.
      2. As a validation entry point — Assess gateway validates DSI signals
         against this contract on receipt.
      3. As a documentation artifact for the integration pattern.

    Fields:
        consultation_option:    Where DSI is consulted in the Assess flow (adopted: post-EVF).
        dsi_signal_schema:     Frozen dataclass type for the DSI signal at the gateway.
        threshold_policy:       Configurable thresholds and actions.
        failure_mode:           What happens when DSI is unavailable or malformed.
    """

    consultation_option: DSIConsultationOption
    threshold_policy: DSIThresholdPolicy
    failure_mode: str  # e.g. "clarification_prompt", "log_and_continue", "block"

    def to_dict(self) -> dict[str, Any]:
        return {
            "consultation_option": self.consultation_option.value,
            "threshold_policy": self.threshold_policy.to_dict(),
            "failure_mode": self.failure_mode,
            "schema_version": "1.0",
        }

    @classmethod
    def default_contract(cls) -> PSSIAssessGatewayContract:
        """
        Return the default PSSI → Assess gateway contract.

        Adopts Option B (post-EVF advisory) per architect guidance.
        """
        return cls(
            consultation_option=DSIConsultationOption.POST_EVF_ADVISORY,
            threshold_policy=DSIThresholdPolicy(),
            failure_mode="clarification_prompt",
        )


# ---------------------------------------------------------------------------
# Validation helper
# ---------------------------------------------------------------------------


def validate_dsi_signal(data: dict[str, Any]) -> DSISignalForAssess:
    """
    Validate a DSI signal dict against the Assess gateway schema contract.

    Raises:
        ValueError: If the signal is malformed or missing required fields.
    """
    if not isinstance(data, dict):
        raise ValueError(f"DSI signal must be a dict, got {type(data).__name__}")

    if "score" not in data:
        raise ValueError("DSI signal missing required field: 'score'")

    score = float(data["score"])
    if not (0.0 <= score <= 1.0):
        raise ValueError(f"DSI score must be in [0.0, 1.0], got {score}")

    return DSISignalForAssess.from_dict(data)
