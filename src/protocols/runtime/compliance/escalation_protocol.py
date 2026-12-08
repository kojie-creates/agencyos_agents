"""
Domain-Agnostic Classification Protocol — WQ-UNI-3475.

Defines the protocol types that sit ABOVE any specific classification
domain. Any domain classifier can satisfy ClassificationProtocol via
PEP 544 structural subtyping — no inheritance required.

Design authority: team/handoffs/WQ-UNI-3475_architect_design.md
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Protocol


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# GovernanceEscalationLevel
# ---------------------------------------------------------------------------

@enum.unique
class GovernanceEscalationLevel(str, enum.Enum):
    """Tiered escalation level for governed data operations.

    Determined by the triple: (classification, authority, operation).
    This is a governance enforcement level, not a data classification.
    """
    GREEN = "green"
    YELLOW = "yellow"
    AMBER = "amber"
    RED = "red"
    BLACK = "black"


# ---------------------------------------------------------------------------
# ClassificationProtocol (PEP 544 structural Protocol)
# ---------------------------------------------------------------------------

class ClassificationProtocol(Protocol):
    """Structural protocol for domain classification results.

    Any object with these attributes satisfies this protocol — no
    inheritance required. Decision rules access classification data
    through this protocol. The engine never inspects the concrete type.
    """
    data_category: str
    requires_collective_authority: bool
    authority_passed: bool
    severity_indicators: dict[str, Any]
    domain: str


# ---------------------------------------------------------------------------
# AuthorityResult (structural Protocol)
# ---------------------------------------------------------------------------

class AuthorityResult(Protocol):
    """Minimal protocol for authority validation results.

    Decision rules receive this alongside ClassificationProtocol.
    For most rules, classification.authority_passed is sufficient.
    """
    passed: bool


# ---------------------------------------------------------------------------
# DecisionRule (type alias)
# ---------------------------------------------------------------------------

DecisionRule = Callable[
    [ClassificationProtocol, AuthorityResult, "OperationContext"],
    Optional["GovernanceEscalationLevel"],
]
"""A single row in a domain decision table.

Returns GovernanceEscalationLevel if this rule matches, None to fall
through to the next rule. First non-None return wins.
"""


# ---------------------------------------------------------------------------
# OperationContext
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OperationContext:
    """Describes what operation is being requested on classified data."""
    operation_type: str
    scope: str
    purpose: str
    vendor_involved: bool = False
    offshore_transfer: bool = False
    commercial_use: bool = False
    model_training: bool = False
    data_sale: bool = False
    is_scraping: bool = False
    tenant_id: Optional[str] = None
    request_id: Optional[str] = None


# ---------------------------------------------------------------------------
# EscalationResult
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EscalationResult:
    """Result of determining the governance escalation level for an operation."""
    element_id: str
    level: GovernanceEscalationLevel
    classification: ClassificationProtocol
    authority_result: AuthorityResult
    operation: OperationContext
    rationale: str
    requires_hold: bool = False
    requires_crypto_proof: bool = False
    is_hard_stop: bool = False
    allow_admin_override: bool = True
    determined_at: str = field(default_factory=_now_iso)


# ---------------------------------------------------------------------------
# UnknownDomainError
# ---------------------------------------------------------------------------

class UnknownDomainError(ValueError):
    """Raised when determine_level() is called with an unregistered domain."""
    pass
