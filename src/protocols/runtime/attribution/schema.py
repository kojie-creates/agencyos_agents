"""
Actor attribution schema — WQ-269.

Defines ActorAttribution and AttributionRecord dataclasses for capturing
all actors that influenced a decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# Actor type taxonomy (closed set)
ACTOR_TYPE_HUMAN = "human"
ACTOR_TYPE_MODEL = "model"
ACTOR_TYPE_SYSTEM = "system"

ACTOR_TYPES = frozenset({ACTOR_TYPE_HUMAN, ACTOR_TYPE_MODEL, ACTOR_TYPE_SYSTEM})


@dataclass(frozen=True)
class ActorAttribution:
    """
    A single actor that contributed to a decision.

    Fields:
        actor_id:    Unique identifier for the actor (e.g. user_id, model name, service name).
        actor_type:  One of: human | model | system.
        role:        Descriptive role of the actor (e.g. "approver", "evaluator", "trigger").
        confidence:  Optional float [0.0, 1.0] indicating certainty of attribution.
                     None when confidence is not applicable or unknown.
    """

    actor_id: str
    actor_type: str
    role: str
    confidence: Optional[float] = None

    def __post_init__(self) -> None:
        if self.actor_type not in ACTOR_TYPES:
            raise ValueError(
                f"actor_type {self.actor_type!r} must be one of {sorted(ACTOR_TYPES)}"
            )
        if self.confidence is not None:
            if not (0.0 <= self.confidence <= 1.0):
                raise ValueError(
                    f"confidence must be in [0.0, 1.0], got {self.confidence}"
                )


@dataclass(frozen=True)
class AttributionRecord:
    """
    Full attribution record for a decision.

    Fields:
        decision_id:  Identifier of the decision this record belongs to.
        actors:       All actors that contributed, in attribution order.
        recorded_at:  UTC datetime when this record was created.
    """

    decision_id: str
    actors: tuple  # tuple[ActorAttribution, ...] — frozen for hashability
    recorded_at: datetime

    @classmethod
    def create(
        cls,
        decision_id: str,
        actors: list[ActorAttribution],
        recorded_at: Optional[datetime] = None,
    ) -> "AttributionRecord":
        """
        Factory constructor.

        Args:
            decision_id: ID of the decision being attributed.
            actors:      List of ActorAttribution instances.
            recorded_at: Optional datetime; defaults to UTC now.
        """
        if recorded_at is None:
            recorded_at = datetime.now(timezone.utc)
        return cls(
            decision_id=decision_id,
            actors=tuple(actors),
            recorded_at=recorded_at,
        )

    def to_dict(self) -> dict:
        """Serialize to a plain dict suitable for JSON encoding."""
        return {
            "decision_id": self.decision_id,
            "actors": [
                {
                    "actor_id": a.actor_id,
                    "actor_type": a.actor_type,
                    "role": a.role,
                    "confidence": a.confidence,
                }
                for a in self.actors
            ],
            "recorded_at": self.recorded_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AttributionRecord":
        """Deserialize from a plain dict (e.g. from JSON)."""
        actors = [
            ActorAttribution(
                actor_id=a["actor_id"],
                actor_type=a["actor_type"],
                role=a["role"],
                confidence=a.get("confidence"),
            )
            for a in data.get("actors", [])
        ]
        recorded_at_raw = data.get("recorded_at")
        if recorded_at_raw:
            recorded_at = datetime.fromisoformat(recorded_at_raw)
        else:
            recorded_at = datetime.now(timezone.utc)
        return cls.create(
            decision_id=data["decision_id"],
            actors=actors,
            recorded_at=recorded_at,
        )
