"""
Scope declaration schema — WQ-276.

Defines the canonical types for governance scope declaration.
A ScopeDeclaration is the unit of record: one org, one version, a tuple of
ScopeEntry items covering all systems/models/workflows the org has explicitly
addressed.

Design constraints:
- All dataclasses are frozen — declarations are immutable once recorded.
- exclusion_reason is required when included=False; the gap detector flags
  entries where included=False and exclusion_reason is None as data errors.
- declared_at / declared_by are mandatory audit fields; no anonymous declarations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class ScopeEntryType(str, Enum):
    """Discriminator for what kind of asset a ScopeEntry describes."""

    system = "system"
    model = "model"
    workflow = "workflow"


@dataclass(frozen=True)
class ScopeEntry:
    """
    A single asset explicitly addressed within a governance scope declaration.

    Fields
    ------
    entry_id        : Stable, opaque identifier supplied by the declaring org.
    entry_type      : system | model | workflow
    name            : Human-readable name of the asset.
    description     : Brief description of what the asset does.
    included        : True = in governance scope. False = explicitly excluded.
    exclusion_reason: Required when included=False. Explains why the asset is
                      out of scope (e.g. "third-party SaaS, no data access").
                      Must be None when included=True.
    declared_at     : UTC timestamp of when this entry was authored.
    declared_by     : Identity (user or service account) that authored the entry.
    """

    entry_id: str
    entry_type: ScopeEntryType
    name: str
    description: str
    included: bool
    exclusion_reason: Optional[str]
    declared_at: datetime
    declared_by: str


@dataclass(frozen=True)
class ScopeDeclaration:
    """
    A complete, versioned governance scope declaration for one organisation.

    Fields
    ------
    org_id      : Stable identifier for the declaring organisation.
    entries     : Immutable tuple of all ScopeEntry items in this declaration.
                  Must be non-empty; an empty declaration is a data error.
    declared_at : UTC timestamp of when this declaration was submitted.
    version     : Caller-supplied semantic version string (e.g. "1.0.0").
                  Used to order declarations when multiple exist for an org.
    """

    org_id: str
    entries: tuple[ScopeEntry, ...]
    declared_at: datetime
    version: str
