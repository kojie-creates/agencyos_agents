"""
Control Inventory Schema — WQ-UNI-024.

Declarative schema for control inventory entries.
Governance-layer artifact, not runtime logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# Valid status values for a control
VALID_STATUSES = ("active", "deprecated", "superseded")


@dataclass
class ControlEntry:
    """
    Schema for a single control inventory entry.

    Attributes:
        control_id: Unique identifier (e.g., "CTRL-001")
        title: Human-readable title
        description: Detailed description of the control
        EU_AI_Act_article: Optional EU AI Act article reference
        NIST_AI_RMF_function: Optional NIST AI RMF function reference
        version: Semantic version string
        created_at: ISO8601 creation timestamp
        updated_at: ISO8601 last-update timestamp
        provenance: List of source document IDs
        status: Lifecycle status ("active", "deprecated", "superseded")
    """

    control_id: str
    title: str
    description: str
    version: str
    created_at: str
    updated_at: str
    provenance: list[str]
    status: str
    EU_AI_Act_article: Optional[str] = None
    NIST_AI_RMF_function: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary representation."""
        return {
            "control_id": self.control_id,
            "title": self.title,
            "description": self.description,
            "EU_AI_Act_article": self.EU_AI_Act_article,
            "NIST_AI_RMF_function": self.NIST_AI_RMF_function,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> ControlEntry:
        """Create from dictionary representation."""
        return cls(
            control_id=data["control_id"],
            title=data["title"],
            description=data["description"],
            EU_AI_Act_article=data.get("EU_AI_Act_article"),
            NIST_AI_RMF_function=data.get("NIST_AI_RMF_function"),
            version=data["version"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            provenance=data["provenance"],
            status=data["status"],
        )


def validate_control_entry(data: dict) -> tuple[bool, str]:
    """
    Validate a control entry dictionary.

    Returns (is_valid, error_message).
    """
    required_fields = {
        "control_id": str,
        "title": str,
        "description": str,
        "version": str,
        "created_at": str,
        "updated_at": str,
        "provenance": list,
        "status": str,
    }

    for field_name, expected_type in required_fields.items():
        if field_name not in data:
            return False, f"Missing required field: {field_name}"
        if not isinstance(data[field_name], expected_type):
            return False, f"Field '{field_name}' must be of type {expected_type.__name__}"

    if data["status"] not in VALID_STATUSES:
        return False, f"status must be one of {VALID_STATUSES}"

    if not data["provenance"]:
        return False, "provenance must be a non-empty list"

    return True, ""


def utc_now() -> str:
    """Return current UTC time in ISO8601 format."""
    return datetime.now(timezone.utc).isoformat()
