"""
Authority Schema — WQ-UNI-3059.

Core data types for rule authority chain tracing.
Every enforced rule must have a verifiable authority chain:
rule_id -> authority_id -> authority_document -> jurisdiction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class RuleAuthority:
    """Authority declaration for a rule.

    Links a rule to its originating authority, document, and jurisdiction.
    Immutable after construction.
    """

    rule_id: str
    authority_id: str
    authority_document: str  # URL or document reference
    jurisdiction: str
    signature: str  # Signed payload for external injection verification


@dataclass(frozen=True)
class AuthorityDeclaration:
    """A declared authority binding for a compliance module."""

    module_name: str  # e.g. "eu_ai_act", "lgpd"
    authority: RuleAuthority
    declared_at: str  # ISO8601 UTC


@dataclass(frozen=True)
class AuthorityConflict:
    """Represents a detected conflict between authorities."""

    rule_id: str
    primary_authority: RuleAuthority
    conflicting_authority: RuleAuthority
    conflict_reason: str
    detected_at: str


# Standard ownership bases
OWNERSHIP_BASIS_CONTRACTUAL = "contractual"
OWNERSHIP_BASIS_REGULATORY = "regulatory"
OWNERSHIP_BASIS_ORGANISATIONAL = "organisational"
