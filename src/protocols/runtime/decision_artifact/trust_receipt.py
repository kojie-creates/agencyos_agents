"""
Trust receipt schema for governed actions.

Action-level review artifact that summarizes decision evidence. It references
canonical artifacts and companion records; it does not replace or mutate them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


class BoundaryState(str, Enum):
    observe = "observe"
    hold = "hold"
    block = "block"
    approve = "approve"
    escalate = "escalate"
    override = "override"
    deny = "deny"


class ReceiptMode(str, Enum):
    """Enforcement mode per WQ-UNI-3312 observe/warn/gate contract.

    Mode is orthogonal to boundary_state: mode describes what the governance
    pipeline was permitted to enforce, while boundary_state records the actual
    decision outcome.
    """
    observe = "observe"
    warn = "warn"
    gate = "gate"


class DecisionOutcomeReason(str, Enum):
    """WQ-UNI-3347: explicit reason for non-standard decision outcomes.

    These replace generic "deny" or "error" outcomes with the specific
    epistemic reason so audit trails, receipts, and evidence bundles
    preserve exactly why a decision could not be made.

    Each value represents a distinct failure mode:
      insufficient_evidence — evidence missing or below risk-level threshold
      authority_unclear    — acting authority cannot be verified
      consent_unresolved   — consent is missing, withdrawn, or ambiguous
      provenance_unknown   — evidence origin cannot be determined
      coverage_degraded    — governance pipeline coverage is incomplete
    """

    insufficient_evidence = "insufficient_evidence"
    authority_unclear = "authority_unclear"
    consent_unresolved = "consent_unresolved"
    provenance_unknown = "provenance_unknown"
    coverage_degraded = "coverage_degraded"


@dataclass(frozen=True)
class TrustReceipt:
    """Machine-readable summary for one governed action."""

    receipt_id: str
    decision_id: str
    action_id: str
    trace_id: str
    boundary_state: BoundaryState
    production_event: bool
    simulated: bool
    action_type: str
    reason_code: str
    decision_outcome: str
    generated_at: str
    artifact_content_hash: str
    truth_record_hash: Optional[str] = None
    consent_record_hash: Optional[str] = None
    accountability_hash: Optional[str] = None
    evidence_bundle_id: Optional[str] = None
    evidence_bundle_hash: Optional[str] = None
    policy_pack_id: Optional[str] = None
    policy_pack_version: Optional[str] = None
    sovereignty_status: str = "unknown"
    resource_pressure_status: str = "unknown"
    contestation_status: str = "unknown"
    remedy_status: str = "unknown"
    next_action: Optional[str] = None
    contestation_id: Optional[str] = None
    override_request_id: Optional[str] = None
    appeal_deadline: Optional[str] = None
    remedy_deadline: Optional[str] = None
    subject_notification_status: Optional[str] = None
    # -- WQ-UNI-3333: Mode entitlement fields (observe/warn/gate) --
    mode: Optional[str] = None               # "observe" | "warn" | "gate" per WQ-UNI-3312
    coverage_mode: Optional[str] = None       # "full" | "partial" | "degraded" (orthogonal to mode)
    would_have_blocked: Optional[bool] = None  # observe-mode: what enforcement would have decided
    delivery_confirmed: Optional[bool] = None  # warn-mode: user notification acknowledged
    overdue_observe: Optional[bool] = None     # observe binding past ramp deadline
    claim_entitlements: tuple[str, ...] = ()   # claims this receipt is entitled to make
    # -- WQ-UNI-3347: Unknown-is-outcome enforcement --
    outcome_reason: Optional[str] = None       # DecisionOutcomeReason value when outcome is
                                               # not standard pass/fail. Preserves exact
                                               # epistemic reason for audit and UI.
    # -- WQ-UNI-3346: Provider visibility claim binding --
    provider_visibility: Optional[dict[str, Any]] = None  # ProviderVisibilitySnapshot.to_dict()
    # -- WQ-UNI-3375: Reviewer calibration status --
    reviewer_calibration_status: Optional[str] = None  # "current" | "stale" | "unknown" | "disputed" | "out_of_scope" | "recalibration_required"
    # -- WQ-UNI-3407: Upstream monitor verification status (AssuranceStatus.value) --
    monitor_verification_status: Optional[str] = None  # "current" | "stale" | "failed" | "saturated" | "unknown"
    # -- WQ-UNI-3362: Authority scope drift findings --
    authority_drift: Optional[list[dict[str, object]]] = None  # list of AuthorityDriftFinding.to_dict()
    # -- WQ-SEC-017: integrity-hash rule version. "v1" = legacy (authority_drift
    # excluded from receipt_hash); "v2" = authority_drift covered. Defaults "v1"
    # so receipts reconstructed from historical serializations (no marker) verify
    # under the original rule. generate_trust_receipt seals new receipts as "v2".
    hash_rule_version: str = "v1"
    receipt_hash: Optional[str] = None

    def __post_init__(self) -> None:
        for field_name in (
            "receipt_id",
            "decision_id",
            "action_id",
            "trace_id",
            "action_type",
            "reason_code",
            "decision_outcome",
            "artifact_content_hash",
        ):
            if not getattr(self, field_name):
                raise ValueError(f"{field_name} must be non-empty")
        if self.production_event and self.simulated:
            raise ValueError("production_event and simulated cannot both be true")
        if self.hash_rule_version not in ("v1", "v2"):
            raise ValueError(
                f"hash_rule_version must be 'v1' or 'v2', got {self.hash_rule_version!r}"
            )
        # -- WQ-UNI-3333: mode entitlement validation --
        mode = self.mode
        bs = self.boundary_state
        if mode == "observe":
            if bs in (BoundaryState.block, BoundaryState.deny):
                raise ValueError(
                    f"observe-mode receipt cannot have boundary_state={bs.value}; "
                    "observe may not claim enforced/blocked/prevented"
                )
        elif mode == "warn":
            if bs in (BoundaryState.block, BoundaryState.deny):
                raise ValueError(
                    f"warn-mode receipt cannot have boundary_state={bs.value}; "
                    "warn may not claim blocked/prevented"
                )
        elif mode is not None and mode not in ("observe", "warn", "gate"):
            raise ValueError(f"invalid mode={mode!r}; expected observe, warn, gate, or None")

    def to_dict(self) -> dict:
        return {
            "receipt_id": self.receipt_id,
            "decision_id": self.decision_id,
            "action_id": self.action_id,
            "trace_id": self.trace_id,
            "boundary_state": self.boundary_state.value,
            "production_event": self.production_event,
            "simulated": self.simulated,
            "action_type": self.action_type,
            "reason_code": self.reason_code,
            "decision_outcome": self.decision_outcome,
            "generated_at": self.generated_at,
            "artifact_content_hash": self.artifact_content_hash,
            "truth_record_hash": self.truth_record_hash,
            "consent_record_hash": self.consent_record_hash,
            "accountability_hash": self.accountability_hash,
            "evidence_bundle_id": self.evidence_bundle_id,
            "evidence_bundle_hash": self.evidence_bundle_hash,
            "policy_pack_id": self.policy_pack_id,
            "policy_pack_version": self.policy_pack_version,
            "sovereignty_status": self.sovereignty_status,
            "resource_pressure_status": self.resource_pressure_status,
            "contestation_status": self.contestation_status,
            "remedy_status": self.remedy_status,
            "next_action": self.next_action,
            "contestation_id": self.contestation_id,
            "override_request_id": self.override_request_id,
            "appeal_deadline": self.appeal_deadline,
            "remedy_deadline": self.remedy_deadline,
            "subject_notification_status": self.subject_notification_status,
            "mode": self.mode,
            "coverage_mode": self.coverage_mode,
            "would_have_blocked": self.would_have_blocked,
            "delivery_confirmed": self.delivery_confirmed,
            "overdue_observe": self.overdue_observe,
            "claim_entitlements": list(self.claim_entitlements),
            "outcome_reason": self.outcome_reason,
            "provider_visibility": self.provider_visibility,
            "reviewer_calibration_status": self.reviewer_calibration_status,
            "monitor_verification_status": self.monitor_verification_status,
            "authority_drift": self.authority_drift,
            "hash_rule_version": self.hash_rule_version,
            "receipt_hash": self.receipt_hash,
        }

    def for_export(self) -> dict:
        d = self.to_dict()
        d["receipt_hash"] = self.receipt_hash or compute_receipt_hash(d)
        return d


def generate_trust_receipt(
    receipt_id: str,
    decision_id: str,
    action_id: str,
    trace_id: str,
    boundary_state: BoundaryState,
    production_event: bool,
    simulated: bool,
    action_type: str,
    reason_code: str,
    decision_outcome: str,
    artifact_content_hash: str,
    truth_record_hash: Optional[str] = None,
    consent_record_hash: Optional[str] = None,
    accountability_hash: Optional[str] = None,
    evidence_bundle_id: Optional[str] = None,
    evidence_bundle_hash: Optional[str] = None,
    policy_pack_id: Optional[str] = None,
    policy_pack_version: Optional[str] = None,
    sovereignty_status: str = "unknown",
    resource_pressure_status: str = "unknown",
    contestation_status: str = "unknown",
    remedy_status: str = "unknown",
    next_action: Optional[str] = None,
    contestation_id: Optional[str] = None,
    override_request_id: Optional[str] = None,
    appeal_deadline: Optional[str] = None,
    remedy_deadline: Optional[str] = None,
    subject_notification_status: Optional[str] = None,
    # -- WQ-UNI-3333: mode entitlement fields --
    mode: Optional[str] = None,
    coverage_mode: Optional[str] = None,
    would_have_blocked: Optional[bool] = None,
    delivery_confirmed: Optional[bool] = None,
    overdue_observe: Optional[bool] = None,
    claim_entitlements: tuple[str, ...] = (),
    # -- WQ-UNI-3347 --
    outcome_reason: Optional[str] = None,
    # -- WQ-UNI-3346 --
    provider_visibility: Optional[dict[str, Any]] = None,
    # -- WQ-UNI-3375 --
    reviewer_calibration_status: Optional[str] = None,
    # -- WQ-UNI-3407 --
    monitor_verification_status: Optional[str] = None,
    # -- WQ-UNI-3362 --
    authority_drift: Optional[list[dict[str, object]]] = None,
    # -- WQ-SEC-017: new receipts seal under v2 (authority_drift covered) --
    hash_rule_version: str = "v2",
) -> TrustReceipt:
    generated_at = datetime.now(timezone.utc).isoformat()
    receipt = TrustReceipt(
        receipt_id=receipt_id,
        decision_id=decision_id,
        action_id=action_id,
        trace_id=trace_id,
        boundary_state=boundary_state,
        production_event=production_event,
        simulated=simulated,
        action_type=action_type,
        reason_code=reason_code,
        decision_outcome=decision_outcome,
        generated_at=generated_at,
        artifact_content_hash=artifact_content_hash,
        truth_record_hash=truth_record_hash,
        consent_record_hash=consent_record_hash,
        accountability_hash=accountability_hash,
        evidence_bundle_id=evidence_bundle_id,
        evidence_bundle_hash=evidence_bundle_hash,
        policy_pack_id=policy_pack_id,
        policy_pack_version=policy_pack_version,
        sovereignty_status=sovereignty_status,
        resource_pressure_status=resource_pressure_status,
        contestation_status=contestation_status,
        remedy_status=remedy_status,
        next_action=next_action,
        contestation_id=contestation_id,
        override_request_id=override_request_id,
        appeal_deadline=appeal_deadline,
        remedy_deadline=remedy_deadline,
        subject_notification_status=subject_notification_status,
        mode=mode,
        coverage_mode=coverage_mode,
        would_have_blocked=would_have_blocked,
        delivery_confirmed=delivery_confirmed,
        overdue_observe=overdue_observe,
        claim_entitlements=claim_entitlements,
        outcome_reason=outcome_reason,
        provider_visibility=provider_visibility,
        reviewer_calibration_status=reviewer_calibration_status,
        monitor_verification_status=monitor_verification_status,
        authority_drift=authority_drift,
        hash_rule_version=hash_rule_version,
    )
    return TrustReceipt(
        **{
            **receipt.to_dict(),
            "boundary_state": boundary_state,
            "receipt_hash": compute_receipt_hash(receipt.to_dict()),
        }
    )


def compute_claim_entitlements(
    mode: Optional[str],
    delivery_confirmed: Optional[bool] = None,
    boundary_state: Optional[BoundaryState] = None,
) -> tuple[str, ...]:
    """Return claim entitlements for a given mode per WQ-UNI-3312 §2.

    observe -> only "evaluated", "logged". Never "enforced", "blocked", "prevented".
    warn    -> observe claims + "warned". "user_notified" only when delivery_confirmed.
    gate    -> all warn claims + "blocked", "prevented", "enforced" for actual binding.
    None    -> empty (unbound / legacy receipt).

    Args:
        mode: Receipt mode ("observe", "warn", "gate", or None).
        delivery_confirmed: True if user notification was acknowledged (warn mode).
        boundary_state: Actual decision boundary state for gate enforcement check.

    Returns:
        Tuple of claim strings the receipt is entitled to make.
    """
    if mode is None:
        return ()

    claims: list[str] = []
    if mode == "observe":
        claims = ["evaluated", "logged"]
        claims.append("would_have_blocked")
    elif mode == "warn":
        claims = ["evaluated", "logged", "warned"]
        if delivery_confirmed:
            claims.append("user_notified")
    elif mode == "gate":
        claims = ["evaluated", "logged", "warned", "enforced"]
        if delivery_confirmed:
            claims.append("user_notified")
        # Enforcement claims depend on actual disposition
        if boundary_state in (BoundaryState.block, BoundaryState.deny):
            claims.append("blocked")
            claims.append("prevented")

    return tuple(sorted(set(claims)))


def compute_receipt_hash(receipt_dict: dict) -> str:
    # WQ-SEC-017: rule-aware. v1 (legacy/absent marker) reproduces the original
    # digest exactly — exclude receipt_hash, authority_drift, AND the version
    # marker (absent when historical receipts were sealed). v2 covers
    # authority_drift and the marker; only receipt_hash is excluded.
    version = receipt_dict.get("hash_rule_version", "v1")
    if version == "v2":
        drop = {"receipt_hash"}
    else:
        drop = {"receipt_hash", "authority_drift", "hash_rule_version"}
    content = {k: v for k, v in receipt_dict.items() if k not in drop}
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# ---------------------------------------------------------------------------
# Post-generation reflection gate integration (WQ-UNI-3427)
# ---------------------------------------------------------------------------


def _trust_receipt_to_boundary_result(
    receipt: TrustReceipt,
) -> "BoundaryResult":
    """Construct a BoundaryResult from a TrustReceipt (WQ-UNI-3427)."""
    from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode

    boundary_state = ExecutionBoundaryState(receipt.boundary_state.value)
    created_at = datetime.fromisoformat(receipt.generated_at)
    mode = SimulationMode.simulated if receipt.simulated else SimulationMode.production
    source_rule_refs: tuple[str, ...]
    if receipt.policy_pack_id:
        source_rule_refs = (receipt.policy_pack_id,)
    else:
        source_rule_refs = (receipt.reason_code,)
    return BoundaryResult(
        state=boundary_state,
        reason_code=receipt.reason_code,
        reason=(
            f"Trust receipt for {receipt.action_type}: {receipt.decision_outcome}"
        ),
        next_action=receipt.next_action,
        source_rule_refs=source_rule_refs,
        decision_id=receipt.decision_id,
        mode=mode,
        created_at=created_at,
    )


def reflect_trust_receipt(
    receipt: TrustReceipt,
    rules: "Mapping[str, Any]",
    *,
    monitor_registry: "Any | None" = None,
    config: "Any | None" = None,
) -> "Any | None":
    """Post-generation reflection gate for trust receipts (WQ-UNI-3427).

    Constructs a BoundaryResult from the trust receipt and calls
    ``reflect()`` for production receipts. Simulated receipts explicitly
    bypass the gate (return ``None``).

    Fire-and-forget: never blocks receipt generation. If ``reflect()``
    or ``observe_drift()`` raise, the exception is logged and the caller
    proceeds.

    Returns the ``ReflectionResult`` if the gate was invoked, ``None``
    if bypassed (simulated receipt).
    """
    from src.protocols.runtime.governance.reflection_gate import (
        ReflectionVerdict,
        observe_drift,
        reflect,
    )

    if receipt.simulated:
        return None

    boundary_result = _trust_receipt_to_boundary_result(receipt)

    try:
        result = reflect(
            boundary_result=boundary_result,
            rules=rules,
            config=config,
            monitor_registry=monitor_registry,
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "reflect() failed for trust receipt %s", receipt.receipt_id,
        )
        return None

    if result.verdict == ReflectionVerdict.DRIFTED:
        try:
            observe_drift(result)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "observe_drift() failed for trust receipt %s",
                receipt.receipt_id,
            )
    elif result.verdict == ReflectionVerdict.DRIFTED_UNRELIABLE:
        import logging
        logging.getLogger(__name__).warning(
            "DRIFTED_UNRELIABLE for trust receipt %s: %s",
            receipt.receipt_id,
            result.note,
        )
        try:
            observe_drift(result)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "observe_drift() failed for trust receipt %s",
                receipt.receipt_id,
            )

    return result
