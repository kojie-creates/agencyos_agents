"""
trust/schema.py -- WQ-314: External Dependency Trust Validation.

Defines canonical types for dependency trust declarations.
All dataclasses are frozen -- records are immutable once declared.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class DependencyType(str, Enum):
    """Discriminator for what kind of external dependency."""

    upstream = "upstream"
    downstream = "downstream"
    third_party = "third_party"


class TrustLevel(str, Enum):
    """
    Trust level assigned to a dependency.

    trusted    -- Dependency has been reviewed and meets integrity expectations.
    conditional -- Dependency has known limitations; requires monitoring.
    untrusted  -- Dependency has not been validated or has failed validation.
    """

    trusted = "trusted"
    conditional = "conditional"
    untrusted = "untrusted"


@dataclass(frozen=True)
class DependencyRecord:
    """
    A single declared external dependency.

    Fields
    ------
    dep_id           : Stable opaque identifier for this dependency.
    dep_type         : upstream | downstream | third_party
    name             : Human-readable name.
    description      : Brief description of the dependency role.
    trust_level      : trusted | conditional | untrusted
    trust_rationale  : Explanation of why this trust level was assigned.
                       Required when trust_level is untrusted or conditional.
    enforcement_ack  : True if the consuming team has acknowledged enforcement
                       obligations for this dependency.
    data_integrity_ok: True if the last data integrity check passed; None if
                       not yet checked.
    declared_at      : UTC timestamp of declaration.
    declared_by      : Identity of declarer (user or service account).
    """

    dep_id: str
    dep_type: DependencyType
    name: str
    description: str
    trust_level: TrustLevel
    trust_rationale: Optional[str]
    enforcement_ack: bool
    data_integrity_ok: Optional[bool]
    declared_at: datetime
    declared_by: str


@dataclass(frozen=True)
class DependencyRegistry:
    """
    A versioned set of dependency declarations for one organisation.

    Fields
    ------
    org_id       : Stable identifier for the declaring organisation.
    dependencies : Immutable tuple of DependencyRecord items.
    declared_at  : UTC timestamp of registry submission.
    version      : Caller-supplied semantic version string.
    """

    org_id: str
    dependencies: tuple
    declared_at: datetime
    version: str
