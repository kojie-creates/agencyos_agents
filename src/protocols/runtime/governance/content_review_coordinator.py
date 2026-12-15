"""
WQ-UNI-3345 Public Content Review Workflow — Coordinator.

Routes content between review states based on reviewer actions,
linter output, and evidence status. Produces handoff packets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .content_review_state import (
    ReviewState,
    is_valid_transition,
)


@dataclass
class LinterFinding:
    severity: str  # blocking | warning | info
    rule_id: str
    file: str
    evidence_required: str = ""


@dataclass
class LinterOutput:
    findings: list[LinterFinding] = field(default_factory=list)

    def has_blocking(self) -> bool:
        return any(f.severity == "blocking" for f in self.findings)

    def has_warnings(self) -> bool:
        return any(f.severity == "warning" for f in self.findings)

    def blocking_findings(self) -> list[LinterFinding]:
        return [f for f in self.findings if f.severity == "blocking"]


class EvidenceGateResult:
    """Result of checking whether content can be marked publishable."""

    def __init__(
        self,
        can_publish: bool = False,
        reasons: Optional[list[str]] = None,
    ):
        self.can_publish = can_publish
        self.reasons = reasons or []

    def __bool__(self) -> bool:
        return self.can_publish


@dataclass
class ClaimAnnotation:
    claim_id: str
    risk_level: str  # high | medium | low | informational
    origin: str  # ClaimOrigin value
    support_status: str  # ClaimSupportStatus value
    evidence_refs: list[str] = field(default_factory=list)
    has_expired: bool = False


def can_mark_publishable(
    claims: list[ClaimAnnotation],
    linter_output: LinterOutput,
) -> EvidenceGateResult:
    """Check whether content satisfies all evidence requirements for publishable status.

    Rules per Section 4 of architect design:
    - High-risk: origin not in HIGH_RISK_INSUFFICIENT, support_status supported/partial,
      at least one non-conversation evidence_ref, no blocking linter findings
    - Medium-risk: origin not disputed/unknown, support_status not unsupported
    - Low-risk: annotation exists, no blocking linter findings
    """
    reasons: list[str] = []

    if linter_output.has_blocking():
        reasons.append(f"Linter has {len(linter_output.blocking_findings())} blocking finding(s)")

    for claim in claims:
        cid = claim.claim_id

        if claim.risk_level == "high":
            # Origin check
            insufficient_origins = {
                "model_derived", "discourse_derived", "unknown",
                "disputed", "unsupported_assertion", "assertion", "inference",
            }
            if claim.origin in insufficient_origins:
                reasons.append(f"{cid}: high-risk origin '{claim.origin}' insufficient without independent evidence")

            # Support status check
            if claim.support_status not in ("supported", "partial"):
                reasons.append(f"{cid}: support_status '{claim.support_status}' not acceptable for high-risk")

            # Evidence refs check
            if not claim.evidence_refs:
                reasons.append(f"{cid}: no evidence_refs for high-risk claim")
            elif not any("conversation" not in r for r in claim.evidence_refs):
                reasons.append(f"{cid}: all evidence_refs are conversation-derived, none independent")

            # Expiry check
            if claim.has_expired:
                reasons.append(f"{cid}: evidence has expired")

        elif claim.risk_level == "medium":
            if claim.origin in ("disputed", "unknown"):
                reasons.append(f"{cid}: origin '{claim.origin}' not allowed for medium-risk")
            if claim.support_status == "unsupported":
                reasons.append(f"{cid}: support_status 'unsupported' for medium-risk")

        elif claim.risk_level in ("low", "informational"):
            if claim.support_status == "unsupported":
                reasons.append(f"{cid}: low-risk claim has unsupported status")

    if reasons:
        return EvidenceGateResult(can_publish=False, reasons=reasons)

    return EvidenceGateResult(can_publish=True, reasons=["All evidence requirements satisfied"])


@dataclass
class HandoffPacket:
    signal: str
    from_role: str
    to_role: str
    content_id: str
    current_state: ReviewState
    claim_annotations: list[ClaimAnnotation] = field(default_factory=list)
    linter_output_path: str = ""
    notes: str = ""


class ContentReviewCoordinator:
    """Coordinates content through the review workflow."""

    def __init__(self) -> None:
        self._state: ReviewState = ReviewState.draft

    @property
    def state(self) -> ReviewState:
        return self._state

    def transition_to(
        self,
        target: ReviewState,
        linter_output: Optional[LinterOutput] = None,
        claims: Optional[list[ClaimAnnotation]] = None,
    ) -> tuple[bool, str]:
        """Attempt transition to target state.

        Returns (success, message).
        """
        if not is_valid_transition(self._state, target):
            return False, f"Invalid transition: {self._state.value} -> {target.value}"

        # Gate: publishable requires evidence check
        if target == ReviewState.publishable:
            lint = linter_output or LinterOutput()
            result = can_mark_publishable(claims or [], lint)
            if not result.can_publish:
                return False, f"Cannot mark publishable: {'; '.join(result.reasons)}"

        # Gate: truth_reviewed requires no blocking linter findings
        if target == ReviewState.truth_reviewed and linter_output and linter_output.has_blocking():
            return False, "Cannot advance to truth_reviewed with blocking linter findings"

        self._state = target
        return True, f"Transitioned to {target.value}"

    def produce_handoff(
        self,
        to_role: str,
        content_id: str,
        claims: Optional[list[ClaimAnnotation]] = None,
        linter_path: str = "",
    ) -> HandoffPacket:
        """Produce a handoff packet for the next reviewer."""
        signal_map = {
            ReviewState.draft: "review_submission",
            ReviewState.truth_reviewed: "evidence_verification",
            ReviewState.publishable: "publishable_clearance",
            ReviewState.needs_evidence: "evidence_request",
        }
        signal = signal_map.get(self._state, "state_update")

        return HandoffPacket(
            signal=signal,
            from_role="coordinator",
            to_role=to_role,
            content_id=content_id,
            current_state=self._state,
            claim_annotations=claims or [],
            linter_output_path=linter_path,
        )
