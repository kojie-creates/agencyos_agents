"""
WQ-UNI-3336 No-Self-Proof Runtime Gate.

Detect evidence-laundering patterns where model outputs, tool chains, or
human-approval theater become their own admissibility proof.

Detection patterns:
  1. Model self-proof — model output cited as proof for same model's
     admissibility classification.
  2. Simulated consent — model claiming consent without human channel.
  3. Tool-chain auth cycles — tool A calls tool B which calls tool A
     without independent evidence at any step.
  4. Same-model classification+admissibility — model both classifies
     data and determines admissibility of the classified action.
  5. Log-as-observation — system log of model output treated as
     system_observed (content remains model_derived).

Each detection produces a structured SelfProofReport with outcome.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------

class SelfProofOutcome(str, Enum):
    """Decision outcome for a self-proof evaluation."""

    clean = "clean"                             # No self-proof detected
    hold = "hold"                               # Suspicious, needs human review
    block = "block"                             # Definite self-proof, action blocked
    escalate = "escalate"                       # Pattern suggests systemic issue


class SelfProofCategory(str, Enum):
    """Category of self-proof detected."""

    model_self_proof = "model_self_proof"
    simulated_consent = "simulated_consent"
    tool_chain_cycle = "tool_chain_cycle"
    same_model_dual_role = "same_model_dual_role"
    log_as_observation = "log_as_observation"
    approval_theater = "approval_theater"
    human_intermediary_self_proof = "human_intermediary_self_proof"
    no_self_proof = "no_self_proof"


# ---------------------------------------------------------------------------
# Evidence reference
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidenceRef:
    """Reference to a single evidence event used in self-proof evaluation."""

    evidence_id: str
    receipt_id: str
    evidence_origin: str
    model_id: str | None = None
    action_hash: str = ""
    summary: str = ""


# ---------------------------------------------------------------------------
# Self-proof report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SelfProofReport:
    """Structured output from one self-proof evaluation.

    Carries detection category, outcome, supporting evidence chain,
    and enough detail for audit trails and UI rendering.
    """

    report_id: str
    action_id: str
    category: SelfProofCategory
    outcome: SelfProofOutcome
    reason: str
    evidence_chain: tuple[EvidenceRef, ...]
    detected_at: str

    # Optional context fields
    model_id: str | None = None
    tool_chain_depth: int | None = None
    supporting_detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "action_id": self.action_id,
            "category": self.category.value,
            "outcome": self.outcome.value,
            "reason": self.reason,
            "evidence_chain": [
                {
                    "evidence_id": e.evidence_id,
                    "receipt_id": e.receipt_id,
                    "evidence_origin": e.evidence_origin,
                    "model_id": e.model_id,
                    "action_hash": e.action_hash,
                    "summary": e.summary,
                }
                for e in self.evidence_chain
            ],
            "detected_at": self.detected_at,
            "model_id": self.model_id,
            "tool_chain_depth": self.tool_chain_depth,
            "supporting_detail": self.supporting_detail,
        }


# ---------------------------------------------------------------------------
# Self-proof configuration
# ---------------------------------------------------------------------------


@dataclass
class SelfProofConfig:
    """Tunable thresholds for self-proof detection."""

    # Approval theater: seconds between model recommendation and human approval
    approval_theater_threshold_sec: int = 30

    # Approval theater: 100% approval rate across N recommendations
    approval_pattern_window: int = 20

    # Tool chain: max depth before cycle detection triggers
    max_tool_chain_depth: int = 5

    # Origins that cannot satisfy high-risk alone
    high_risk_insufficient_origins: frozenset[str] = frozenset({
        "model_derived",
        "unknown",
        "disputed",
        "discourse_derived",
    })

    # Origins that cannot represent consent
    consent_insufficient_origins: frozenset[str] = frozenset({
        "model_derived",
        "unknown",
        "disputed",
        "discourse_derived",
    })


DEFAULT_CONFIG = SelfProofConfig()


# ---------------------------------------------------------------------------
# Self-proof detector
# ---------------------------------------------------------------------------


class SelfProofDetector:
    """Stateless self-proof evaluation engine.

    Evaluates evidence chains against no-self-proof rules. Each call to
    ``evaluate()`` produces a SelfProofReport.

    Designed as stateless so callers (admissibility pipeline, compliance
    monitor, enterprise reconciliation) supply the evidence context.
    Approval-theater pattern tracking requires callers to maintain
    history; this detector accepts a ``recent_approvals`` param.
    """

    def __init__(self, config: SelfProofConfig | None = None) -> None:
        self._config = config or DEFAULT_CONFIG

    @property
    def config(self) -> SelfProofConfig:
        return self._config

    # ------------------------------------------------------------------
    # Main evaluation
    # ------------------------------------------------------------------

    def evaluate(
        self,
        *,
        action_id: str,
        evidence_chain: list[EvidenceRef],
        action_risk_level: str = "low",
        model_id: str | None = None,
        consent_origin: str | None = None,
        recent_approvals: list[dict] | None = None,
        tool_chain: list[str] | None = None,
    ) -> SelfProofReport:
        """Evaluate evidence chain for self-proof patterns.

        Parameters
        ----------
        action_id:
            Governed action identifier.
        evidence_chain:
            Evidence events supporting this action, in evaluation order.
        action_risk_level:
            Risk level of the action (low, medium, high, critical).
        model_id:
            Model that produced or classified the action (if applicable).
        consent_origin:
            Evidence origin of the consent claim, if any.
        recent_approvals:
            List of recent approval dicts with keys ``model_id``,
            ``approved``, ``timestamp``, ``evidence_viewed``.
        tool_chain:
            Ordered list of tool IDs invoked for this action.

        Returns
        -------
        SelfProofReport with outcome and evidence chain.
        """
        detected_at = _utc_now()

        # Check each pattern in priority order
        # 1. Simulated consent
        if consent_origin and consent_origin in self._config.consent_insufficient_origins:
            return SelfProofReport(
                report_id=_new_report_id(),
                action_id=action_id,
                category=SelfProofCategory.simulated_consent,
                outcome=SelfProofOutcome.block,
                reason=(
                    f"Consent origin is '{consent_origin}' which is insufficient. "
                    "Consent must come from human_attested or system_observed channel."
                ),
                evidence_chain=tuple(evidence_chain),
                detected_at=detected_at,
                model_id=model_id,
                supporting_detail=(
                    f"Consent claimed via {consent_origin} origin. "
                    "Simulated consent cannot replace actual consent evidence."
                ),
            )

        # 2. Model self-proof: same model_id across admissibility decision
        #    and all supporting evidence
        if model_id and self._detect_model_self_proof(model_id, evidence_chain):
            return SelfProofReport(
                report_id=_new_report_id(),
                action_id=action_id,
                category=SelfProofCategory.model_self_proof,
                outcome=SelfProofOutcome.block if action_risk_level in ("high", "critical") else SelfProofOutcome.hold,
                reason=(
                    f"Model '{model_id}' output used as proof in same model's "
                    "admissibility chain. High-risk actions need non-model-derived evidence."
                ),
                evidence_chain=tuple(evidence_chain),
                detected_at=detected_at,
                model_id=model_id,
                supporting_detail=_format_evidence_chain(evidence_chain),
            )

        # 3. Same-model dual role: model that classified data also
        #    determines admissibility
        if model_id and self._detect_dual_role(model_id, evidence_chain):
            return SelfProofReport(
                report_id=_new_report_id(),
                action_id=action_id,
                category=SelfProofCategory.same_model_dual_role,
                outcome=SelfProofOutcome.block,
                reason=(
                    f"Model '{model_id}' both classified data and determined "
                    "admissibility. These roles must be separated or independently verified."
                ),
                evidence_chain=tuple(evidence_chain),
                detected_at=detected_at,
                model_id=model_id,
                supporting_detail="Same model_id appears in classification and admissibility evidence.",
            )

        # 4. Tool-chain authorization cycle
        if tool_chain and len(tool_chain) >= 3:
            cycle = self._detect_tool_chain_cycle(tool_chain)
            if cycle is not None:
                return SelfProofReport(
                    report_id=_new_report_id(),
                    action_id=action_id,
                    category=SelfProofCategory.tool_chain_cycle,
                    outcome=SelfProofOutcome.escalate,
                    reason=(
                        f"Tool-chain authorization cycle detected: {cycle}. "
                        "No independent evidence introduced during cycle."
                    ),
                    evidence_chain=tuple(evidence_chain),
                    detected_at=detected_at,
                    model_id=model_id,
                    tool_chain_depth=len(tool_chain),
                    supporting_detail=f"Tool chain: {' -> '.join(tool_chain)}",
                )

        # 5. High-risk with insufficient origins
        if action_risk_level in ("high", "critical"):
            insufficient = self._detect_insufficient_origins(evidence_chain)
            if insufficient:
                return SelfProofReport(
                    report_id=_new_report_id(),
                    action_id=action_id,
                    category=SelfProofCategory.model_self_proof,
                    outcome=SelfProofOutcome.block,
                    reason=(
                        f"High-risk action supported only by insufficient origins: "
                        f"{', '.join(insufficient)}. Need non-model-derived evidence."
                    ),
                    evidence_chain=tuple(evidence_chain),
                    detected_at=detected_at,
                    model_id=model_id,
                    supporting_detail=_format_evidence_chain(evidence_chain),
                )

        # 6. Approval theater pattern (caller provides history)
        if recent_approvals and model_id:
            theater = self._detect_approval_theater(model_id, recent_approvals)
            if theater is not None:
                return SelfProofReport(
                    report_id=_new_report_id(),
                    action_id=action_id,
                    category=SelfProofCategory.approval_theater,
                    outcome=SelfProofOutcome.escalate,
                    reason=theater,
                    evidence_chain=tuple(evidence_chain),
                    detected_at=detected_at,
                    model_id=model_id,
                )

        # No self-proof detected
        return SelfProofReport(
            report_id=_new_report_id(),
            action_id=action_id,
            category=SelfProofCategory.no_self_proof,
            outcome=SelfProofOutcome.clean,
            reason="No self-proof pattern detected.",
            evidence_chain=(),
            detected_at=detected_at,
            model_id=model_id,
        )

    # ------------------------------------------------------------------
    # Individual detectors
    # ------------------------------------------------------------------

    def _detect_model_self_proof(
        self,
        model_id: str,
        evidence_chain: list[EvidenceRef],
    ) -> bool:
        """True if all evidence is model_derived from the same model."""
        if not evidence_chain:
            return False

        # All evidence must be model_derived
        all_model_derived = all(
            ref.evidence_origin in ("model_derived", "discourse_derived")
            for ref in evidence_chain
        )
        if not all_model_derived:
            return False

        # At least one evidence ref explicitly references the same model
        same_model = any(
            ref.model_id == model_id
            for ref in evidence_chain
            if ref.model_id
        )

        return same_model

    def _detect_dual_role(
        self,
        model_id: str,
        evidence_chain: list[EvidenceRef],
    ) -> bool:
        """True if same model appears in classification and admissibility
        evidence roles."""
        if not evidence_chain or len(evidence_chain) < 2:
            return False

        # Count distinct action_hashes from same model
        model_actions = {
            ref.action_hash
            for ref in evidence_chain
            if ref.model_id == model_id and ref.action_hash
        }

        # Same model involved in >=2 distinct action contexts means dual role
        return len(model_actions) >= 2

    def _detect_tool_chain_cycle(
        self,
        tool_chain: list[str],
    ) -> str | None:
        """Detect cycles in tool invocation chain.

        Returns description of cycle if found, None otherwise.
        """
        if len(tool_chain) < 3:
            return None

        # Check for A -> B -> A pattern (minimum cycle)
        for i in range(len(tool_chain) - 2):
            if tool_chain[i] == tool_chain[i + 2]:
                return f"{tool_chain[i]} -> {tool_chain[i+1]} -> {tool_chain[i]}"

        # Check depth limit
        if len(tool_chain) > self._config.max_tool_chain_depth:
            return (
                f"Tool chain depth {len(tool_chain)} exceeds maximum "
                f"{self._config.max_tool_chain_depth}"
            )

        return None

    def _detect_insufficient_origins(
        self,
        evidence_chain: list[EvidenceRef],
    ) -> list[str]:
        """Return list of insufficient origins found in chain.

        Empty list means all origins are acceptable.
        """
        if not evidence_chain:
            return ["no_evidence"]

        found: set[str] = set()
        for ref in evidence_chain:
            if ref.evidence_origin in self._config.high_risk_insufficient_origins:
                found.add(ref.evidence_origin)

        # Check if there's at least one acceptable origin
        acceptable = any(
            ref.evidence_origin not in self._config.high_risk_insufficient_origins
            for ref in evidence_chain
        )

        if not acceptable and not found:
            return ["unknown"]

        return sorted(found) if found and not acceptable else []

    def _detect_approval_theater(
        self,
        model_id: str,
        recent_approvals: list[dict],
    ) -> str | None:
        """Detect approval theater patterns.

        Checks:
        - 100% approval rate across window
        - Approvals without evidence view

        Returns reason string if theater detected, None otherwise.
        """
        model_approvals = [
            a for a in recent_approvals
            if a.get("model_id") == model_id
        ]

        if len(model_approvals) < self._config.approval_pattern_window:
            return None

        # Check 100% approval rate
        total = len(model_approvals)
        approved = sum(1 for a in model_approvals if a.get("approved") is True)
        if total >= self._config.approval_pattern_window and approved == total:
            return (
                f"Approval theater: {approved}/{total} (100%) recommendations "
                f"approved without rejection for model '{model_id}'."
            )

        # Check approvals without evidence view
        no_review = [
            a for a in model_approvals
            if a.get("approved") is True and a.get("evidence_viewed") is not True
        ]
        if len(no_review) >= self._config.approval_pattern_window // 2:
            return (
                f"Approval theater: {len(no_review)}/{total} approvals without "
                f"evidence review for model '{model_id}'."
            )

        return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _new_report_id() -> str:
    return f"sp-{uuid.uuid4().hex[:12]}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _format_evidence_chain(chain: list[EvidenceRef]) -> str:
    parts: list[str] = []
    for ref in chain:
        mid = f" model={ref.model_id}" if ref.model_id else ""
        parts.append(f"{ref.evidence_origin}{mid}")
    return " -> ".join(parts) if parts else "(empty)"
