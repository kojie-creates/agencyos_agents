"""PatternSignature schema for cluster 5c action memory (WQ-UNI-3290).

REQ 3290-R1 — `PatternKind` 6-member enum.
REQ 3290-R2 — `PatternSignature` frozen dataclass with hashed `dimension_key`.
REQ 3290-R3 — PII invariant on `dimension_labels`; raw inputs never persisted.
REQ 3290-R14 — Custom exception hierarchy rooted at `ActionMemoryError`.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Mapping


# --------------------------------------------------------------------- exceptions
class ActionMemoryError(Exception):
    """Root of all cluster 5c action-memory exceptions (REQ 3290-R14)."""


class PiiLeakError(ActionMemoryError):
    """Raised when `dimension_labels` contain default-blocked PII (REQ 3290-R3)."""


class ThresholdConfigError(ActionMemoryError):
    """Raised on invalid AlertThreshold configuration."""


class MemoryRoutingError(ActionMemoryError):
    """Raised when learning-lifecycle routing fails (REQ 3290-R11)."""


# --------------------------------------------------------------------- enum
class PatternKind(str, Enum):
    """REQ 3290-R1 — fixed taxonomy of observed governance patterns."""

    consent_gap = "consent_gap"
    adapter_evidence_gap = "adapter_evidence_gap"
    override_frequency = "override_frequency"
    stale_lan_receipt = "stale_lan_receipt"
    policy_pack_hold = "policy_pack_hold"
    model_derived_only_evidence = "model_derived_only_evidence"
    rule_drift = "rule_drift"


# --------------------------------------------------------------------- PII patterns
_DEFAULT_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Email
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    # Phone (loose): 7+ digit run, optional +, separators .- or space
    re.compile(r"(?:\+?\d[\s.\-]?){7,}\d"),
)


def _label_contains_pii(label: str, patterns: Iterable[re.Pattern[str]]) -> bool:
    return any(p.search(label) for p in patterns)


def compute_dimension_key(dimensions: Mapping[str, str], *, salt: str = "obexgate-3290") -> str:
    """Stable salted sha256 hash over sorted ``key:value`` pairs."""
    canonical = "|".join(f"{k}:{dimensions[k]}" for k in sorted(dimensions))
    digest = hashlib.sha256()
    digest.update(salt.encode("utf-8"))
    digest.update(b"::")
    digest.update(canonical.encode("utf-8"))
    return digest.hexdigest()


# --------------------------------------------------------------------- dataclass
@dataclass(frozen=True)
class PatternSignature:
    """Frozen pattern signature (REQ 3290-R2).

    `dimension_key` is the sha256-only hash of pattern-defining dimensions.
    `dimension_labels` are display-only and MUST NOT contain raw PII.
    """

    kind: PatternKind
    dimension_key: str
    dimension_labels: tuple[str, ...]
    source_ref: str

    def __post_init__(self) -> None:
        for label in self.dimension_labels:
            if _label_contains_pii(label, _DEFAULT_PII_PATTERNS):
                raise PiiLeakError(
                    f"dimension_labels entry rejected by default PII pattern: {label!r}"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "dimension_key": self.dimension_key,
            "dimension_labels": list(self.dimension_labels),
            "source_ref": self.source_ref,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PatternSignature":
        return cls(
            kind=PatternKind(payload["kind"]),
            dimension_key=str(payload["dimension_key"]),
            dimension_labels=tuple(payload["dimension_labels"]),
            source_ref=str(payload["source_ref"]),
        )
