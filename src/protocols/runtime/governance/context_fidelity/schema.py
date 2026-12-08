"""WQ-UNI-3373 REQ-3373-1 — Context drift event schema.

Schemas for ContextManifest and ContextDriftEvent per design doc §5.4.
Round-trip serializable via to_dict / from_dict.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    INFO = "info"
    WARN = "warn"
    CRITICAL = "critical"


@dataclass(frozen=True)
class LastVerifiedGroundTruth:
    ref: str
    as_of: str  # ISO-8601

    def to_dict(self) -> dict[str, Any]:
        return {"ref": self.ref, "as_of": self.as_of}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LastVerifiedGroundTruth":
        return cls(ref=data["ref"], as_of=data["as_of"])


@dataclass(frozen=True)
class RequiredFields:
    ticket_ids: tuple[str, ...]
    current_stage: str
    open_commitments: tuple[str, ...]
    unresolved_blockers: tuple[str, ...]
    last_verified_ground_truth: LastVerifiedGroundTruth

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticket_ids": list(self.ticket_ids),
            "current_stage": self.current_stage,
            "open_commitments": list(self.open_commitments),
            "unresolved_blockers": list(self.unresolved_blockers),
            "last_verified_ground_truth": self.last_verified_ground_truth.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RequiredFields":
        return cls(
            ticket_ids=tuple(data["ticket_ids"]),
            current_stage=data["current_stage"],
            open_commitments=tuple(data["open_commitments"]),
            unresolved_blockers=tuple(data["unresolved_blockers"]),
            last_verified_ground_truth=LastVerifiedGroundTruth.from_dict(
                data["last_verified_ground_truth"]
            ),
        )


@dataclass(frozen=True)
class ContextManifest:
    manifest_id: str
    session_id: str
    generated_at: str  # ISO-8601
    required_fields: RequiredFields
    optional_fields: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "session_id": self.session_id,
            "generated_at": self.generated_at,
            "required_fields": self.required_fields.to_dict(),
            "optional_fields": dict(self.optional_fields),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextManifest":
        return cls(
            manifest_id=data["manifest_id"],
            session_id=data["session_id"],
            generated_at=data["generated_at"],
            required_fields=RequiredFields.from_dict(data["required_fields"]),
            optional_fields=dict(data.get("optional_fields") or {}),
        )


@dataclass(frozen=True)
class MutatedField:
    field: str
    before: Any
    after: Any

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "before": self.before, "after": self.after}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MutatedField":
        return cls(field=data["field"], before=data["before"], after=data["after"])


@dataclass(frozen=True)
class ContextDriftEvent:
    event_id: str
    session_id: str
    pre_manifest_id: str
    post_manifest_id: str
    dropped_required_fields: tuple[str, ...]
    mutated_required_fields: tuple[MutatedField, ...]
    severity: Severity
    detected_at: str  # ISO-8601

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "session_id": self.session_id,
            "pre_manifest_id": self.pre_manifest_id,
            "post_manifest_id": self.post_manifest_id,
            "dropped_required_fields": list(self.dropped_required_fields),
            "mutated_required_fields": [m.to_dict() for m in self.mutated_required_fields],
            "severity": self.severity.value,
            "detected_at": self.detected_at,
            # Identifier for SSE consumers to route via useEventStream.
            "event_type": "context_drift.v1",
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextDriftEvent":
        return cls(
            event_id=data["event_id"],
            session_id=data["session_id"],
            pre_manifest_id=data["pre_manifest_id"],
            post_manifest_id=data["post_manifest_id"],
            dropped_required_fields=tuple(data["dropped_required_fields"]),
            mutated_required_fields=tuple(
                MutatedField.from_dict(m) for m in data["mutated_required_fields"]
            ),
            severity=Severity(data["severity"]),
            detected_at=data["detected_at"],
        )
