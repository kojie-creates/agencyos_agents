"""Retention policy for receipt archival (WQ-UNI-3297).

See docs/architecture/cluster_5c_memory_archival.md §3.2 REQ 3297-R1.

Defines :class:`RetentionPolicy` with a 90-day default and additive-only
jurisdiction overrides. Override values strictly less than ``default_days``
raise :class:`RetentionRegressionError` at construction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


class ReceiptArchivalError(Exception):
    """Base class for receipt archival errors."""


class RetentionRegressionError(ReceiptArchivalError):
    """Raised when a jurisdiction override would shorten retention."""


class UnsyncedReceiptError(ReceiptArchivalError):
    """Raised when an input receipt is not synced+acknowledged."""


class ArchiveTamperError(ReceiptArchivalError):
    """Raised when an archive's gzip bytes do not match the manifest sha256."""


class ArchiveNotFoundError(ReceiptArchivalError):
    """Raised when an expected archive or manifest file is missing."""


@dataclass(frozen=True)
class RetentionPolicy:
    """Retention configuration. All overrides are additive (longer-only).

    REQ 3297-R1: ``jurisdiction_overrides`` value MUST be ``>= default_days``;
    otherwise :class:`RetentionRegressionError` is raised in ``__post_init__``.
    """

    default_days: int = 90
    jurisdiction_overrides: Mapping[str, int] = field(default_factory=dict)
    void_retention_days: int = 365
    dispute_extension_days: int = 365

    def __post_init__(self) -> None:
        if self.default_days <= 0:
            raise RetentionRegressionError(
                f"default_days must be positive; got {self.default_days}"
            )
        if self.void_retention_days < self.default_days:
            raise RetentionRegressionError(
                "void_retention_days "
                f"({self.void_retention_days}) must be >= default_days "
                f"({self.default_days})"
            )
        if self.dispute_extension_days < self.default_days:
            raise RetentionRegressionError(
                "dispute_extension_days "
                f"({self.dispute_extension_days}) must be >= default_days "
                f"({self.default_days})"
            )
        for jurisdiction, days in self.jurisdiction_overrides.items():
            if days < self.default_days:
                raise RetentionRegressionError(
                    f"jurisdiction_overrides[{jurisdiction!r}]={days} "
                    f"is below default_days={self.default_days}; "
                    "overrides MUST be additive (longer-only)"
                )
        # Freeze the mapping so callers can't mutate after construction.
        object.__setattr__(
            self,
            "jurisdiction_overrides",
            MappingProxyType(dict(self.jurisdiction_overrides)),
        )

    def retention_days_for(self, jurisdiction: str | None) -> int:
        """Return retention days for a jurisdiction; default if not overridden."""
        if jurisdiction is None:
            return self.default_days
        return int(self.jurisdiction_overrides.get(jurisdiction, self.default_days))

    def to_snapshot(self) -> dict:
        """Return a JSON-serializable snapshot for embedding in manifests."""
        return {
            "default_days": self.default_days,
            "jurisdiction_overrides": dict(self.jurisdiction_overrides),
            "void_retention_days": self.void_retention_days,
            "dispute_extension_days": self.dispute_extension_days,
        }
