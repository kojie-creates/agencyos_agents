"""ActionProfile — per-agent action surface (WQ-HARNESS-02).

Records which ActionClasses a discovered agent exhibits, with what
confidence, on what evidence, and at what verification status. Separate
FK-linked record (by agent_id), same pattern as RiskClassification — the
frozen DiscoveredAgent core is not widened.

Verification bridge (D0.3): a ``deterministic`` assessment (signal directly
observed) needs no gate; an AI-inferred one starts ``unconfirmed`` and only
becomes ``verified`` after the finding-verification gate
(runtime/discovery/verification/) returns CONFIRMED. An unconfirmed
assessment may never be reported as a confirmed capability.

Admissibility rules (mirroring runtime/discovery/schema.py):
frozen, explicit string enums/sets, ISO8601 UTC, scores validated 0.0-1.0,
deterministic, to_dict() serialization.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.protocols.runtime.discovery.action_taxonomy import ActionClass


VALID_VERIFICATION_STATUSES = frozenset({"deterministic", "verified", "unconfirmed"})


@dataclass(frozen=True)
class ActionAssessment:
    """One action-class capability assessment for an agent.

    Fields:
        action_class        -- the capability assessed (WQ-HARNESS-01 enum).
        present             -- whether the capability is exhibited.
        confidence          -- 0.0-1.0.
        evidence_refs       -- observable signals that fired (from
                               ACTION_CLASS_SIGNALS), re-derivable by the
                               verification gate.
        verification_status -- deterministic | verified | unconfirmed.
                               Defaults unconfirmed (safe-by-default).
    """
    action_class: ActionClass
    present: bool
    confidence: float
    evidence_refs: tuple[str, ...]
    verification_status: str = "unconfirmed"

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(
                f"confidence must be 0.0-1.0, got {self.confidence}"
            )
        if self.verification_status not in VALID_VERIFICATION_STATUSES:
            raise ValueError(
                f"verification_status must be one of "
                f"{sorted(VALID_VERIFICATION_STATUSES)}, "
                f"got {self.verification_status!r}"
            )

    def to_dict(self) -> dict:
        return {
            "action_class": self.action_class.value,
            "present": self.present,
            "confidence": self.confidence,
            "evidence_refs": list(self.evidence_refs),
            "verification_status": self.verification_status,
        }


@dataclass(frozen=True)
class ActionProfile:
    """Per-agent action surface record.

    Fields:
        agent_id         -- FK to DiscoveredAgent.agent_id in the same scan.
        actions          -- assessments (multi-class agents carry several).
        profiled_at      -- ISO8601 UTC timestamp.
        profiler_version -- contract version string.
    """
    agent_id: str
    actions: tuple[ActionAssessment, ...]
    profiled_at: str
    profiler_version: str = "action_profile.v1"

    def __post_init__(self) -> None:
        if not self.agent_id:
            raise ValueError("agent_id must be non-empty")

    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "actions": [a.to_dict() for a in self.actions],
            "profiled_at": self.profiled_at,
            "profiler_version": self.profiler_version,
        }
