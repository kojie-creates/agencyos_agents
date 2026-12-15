"""L2 Semantic Type Registry — declares semantic types and constraints.

Part of WQ-UNI-3063 (Semantic Binding Gate). Defines the vocabulary
that all agents must use when recording interpretations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SemanticType:
    """A declared semantic type constraining how a field value is interpreted."""

    name: str
    description: str
    value_type: type
    enumeration: tuple[str, ...] | None = None
    unit: str | None = None
    validation_rule: str | None = None
    _compiled_regex: re.Pattern | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.validation_rule:
            object.__setattr__(self, "_compiled_regex", re.compile(self.validation_rule))

    def validate(self, value: Any) -> str | None:
        """Return None if value conforms, or an error string."""
        if not isinstance(value, self.value_type):
            return (
                f"Expected {self.value_type.__name__}, "
                f"got {type(value).__name__}"
            )
        if self.enumeration is not None and value not in self.enumeration:
            return (
                f"Value {value!r} not in legal enumeration: "
                f"{', '.join(self.enumeration)}"
            )
        if self._compiled_regex is not None and isinstance(value, str):
            if not self._compiled_regex.match(value):
                return f"Value {value!r} does not match pattern {self.validation_rule}"
        return None


# ── MVP Semantic Types ──────────────────────────────────────────────────────

SEMANTIC_TYPES: dict[str, SemanticType] = {
    "patient_id": SemanticType(
        "patient_id", "Unique patient identifier",
        str, None, None, r"^[A-Z0-9]{6,12}$",
    ),
    "risk_score": SemanticType(
        "risk_score", "Numerical risk assessment",
        float, None, "0.0-1.0", None,
    ),
    "system_identifier": SemanticType(
        "system_identifier", "System or agent ID",
        str, None, None, r"^[a-z0-9_-]{3,32}$",
    ),
    "governance_status": SemanticType(
        "governance_status", "Status in governance lifecycle",
        str,
        ("draft", "in_progress", "validated", "submitted", "evaluated"),
        None, None,
    ),
    "timestamp_iso8601": SemanticType(
        "timestamp_iso8601", "ISO8601 UTC timestamp",
        str, None, None,
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$",
    ),
    "evidence_class": SemanticType(
        "evidence_class", "Class of evidence artefact",
        str,
        ("direct", "derived", "attested", "inferred"),
        None, None,
    ),
    "confidence_level": SemanticType(
        "confidence_level", "Interpretation confidence",
        str,
        ("high", "medium", "low"),
        None, None,
    ),
}


class SemanticTypeRegistry:
    """Registry of declared semantic types.

    Extensible — consumers can register custom types at runtime.
    """

    def __init__(self, initial: dict[str, SemanticType] | None = None) -> None:
        self._types: dict[str, SemanticType] = {}
        # Load MVP types by default
        self._types.update(SEMANTIC_TYPES)
        if initial:
            self._types.update(initial)

    def register(self, st: SemanticType) -> None:
        """Register (or overwrite) a semantic type."""
        self._types[st.name] = st

    def get(self, name: str) -> SemanticType | None:
        return self._types.get(name)

    def has(self, name: str) -> bool:
        return name in self._types

    def all(self) -> tuple[SemanticType, ...]:
        return tuple(self._types.values())

    def __contains__(self, name: str) -> bool:
        return name in self._types
