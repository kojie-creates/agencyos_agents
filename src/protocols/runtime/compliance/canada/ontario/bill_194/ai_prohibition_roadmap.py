"""
Ontario Bill 194 — AI Prohibition Roadmap (Stub).

WQ-UNI-2968

Roadmap stub — zero enforcement logic.
Control ID: BILL194-AI-PROHIBIT
PENDING_PROCLAMATION: True
"""

from __future__ import annotations

from dataclasses import dataclass

PENDING_PROCLAMATION: bool = True

CONTROL_ID = "BILL194-AI-PROHIBIT"


@dataclass(frozen=True)
class ComplianceResult:
    """Result of an AI prohibition roadmap evaluation."""

    compliant: bool
    reason: str = ""


class AIProhibitionRoadmap:
    """
    Bill 194 AI Prohibition Roadmap stub.

    This provision is pending proclamation. No enforcement logic is implemented.
    All evaluations return the pending_proclamation sentinel.
    """

    def evaluate(self, *args, **kwargs) -> ComplianceResult:
        """
        Evaluate AI prohibition roadmap compliance.

        Always returns the pending_proclamation sentinel — zero enforcement logic.
        """
        return ComplianceResult(
            compliant=True,
            reason="pending_proclamation: evaluation deferred — AI prohibition roadmap regulations not yet proclaimed.",
        )
