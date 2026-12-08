"""Regulatory pack data model (design §4).

Packs are data, not code. A pack carries applicability rules expressed as
declarative predicate dicts and a controls_ref pointing into existing
runtime/compliance modules. v1 packs do not ship executable rule code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


_SEMVER_RE = re.compile(
    r"^(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)"
    r"(?:[+\-](?P<build>[A-Za-z0-9.\-]+))?$"
)


@dataclass(frozen=True)
class PackVersion:
    """Parsed semantic version with optional build/pre-release tag."""

    major: int
    minor: int
    patch: int
    build: Optional[str] = None

    @classmethod
    def parse(cls, raw: str) -> "PackVersion":
        if not isinstance(raw, str) or not raw:
            raise ValueError("PackVersion.parse requires non-empty string")
        m = _SEMVER_RE.match(raw)
        if not m:
            raise ValueError(f"PackVersion.parse: {raw!r} is not valid semver")
        return cls(
            major=int(m.group("major")),
            minor=int(m.group("minor")),
            patch=int(m.group("patch")),
            build=m.group("build"),
        )

    def as_tuple(self) -> Tuple[int, int, int, str]:
        return (self.major, self.minor, self.patch, self.build or "")

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        return f"{base}+{self.build}" if self.build else base


@dataclass(frozen=True)
class RegulatoryPack:
    """A regulatory pack per design §4.

    Fields mirror the logical schema in the design doc. `signature` is a
    placeholder string; real ed25519 verification is deferred (registry
    accepts the field but does not cryptographically validate it in v1).
    """

    pack_id: str
    pack_version: PackVersion
    schema_version: PackVersion
    jurisdiction: str
    regime_family: str
    effective_from: str
    effective_until: Optional[str]
    applicability_rules: Tuple[Dict[str, Any], ...]
    precedence_hints: Dict[str, Any]
    controls_ref: str
    signature: str  # placeholder; real ed25519 verification deferred
    provenance: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "RegulatoryPack":
        required = (
            "pack_id",
            "pack_version",
            "schema_version",
            "jurisdiction",
            "regime_family",
            "effective_from",
            "controls_ref",
            "signature",
        )
        missing = [k for k in required if k not in raw]
        if missing:
            raise ValueError(f"RegulatoryPack missing required keys: {missing}")
        rules_raw = raw.get("applicability_rules") or []
        if not isinstance(rules_raw, list):
            raise ValueError("applicability_rules must be a list")
        return cls(
            pack_id=str(raw["pack_id"]),
            pack_version=PackVersion.parse(str(raw["pack_version"])),
            schema_version=PackVersion.parse(str(raw["schema_version"])),
            jurisdiction=str(raw["jurisdiction"]),
            regime_family=str(raw["regime_family"]),
            effective_from=str(raw["effective_from"]),
            effective_until=(
                str(raw["effective_until"])
                if raw.get("effective_until") is not None
                else None
            ),
            applicability_rules=tuple(dict(r) for r in rules_raw),
            precedence_hints=dict(raw.get("precedence_hints") or {}),
            controls_ref=str(raw["controls_ref"]),
            signature=str(raw["signature"]),
            provenance=dict(raw.get("provenance") or {}),
        )

    def regime_id(self) -> str:
        """Stable identifier for the regime this pack represents."""
        return f"{self.jurisdiction}:{self.regime_family}:{self.pack_id}"
