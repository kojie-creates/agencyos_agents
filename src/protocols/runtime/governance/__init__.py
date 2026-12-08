"""
runtime.governance — Governance core components.

WQ-289 adds feedback_schema.py and feedback_loop.py as additive modules.
No existing module is modified; no rule is changed.
"""

from .feedback_schema import (
    FeedbackSignalKind,
    FeedbackStore,
    GovernanceFeedbackEvent,
    RiskLevel,
    RiskScore,
)
from .feedback_loop import FeedbackLoop
from .role_completeness.validator import (
    GovernanceRole,
    RoleDefinition,
    RoleCompletenessRecord,
    RoleCompletenessReport,
    RoleMissingError,
    RoleInvalidError,
)

__all__ = [
    "FeedbackSignalKind",
    "FeedbackStore",
    "GovernanceFeedbackEvent",
    "RiskLevel",
    "RiskScore",
    "FeedbackLoop",
    "GovernanceRole",
    "RoleDefinition",
    "RoleCompletenessRecord",
    "RoleCompletenessReport",
    "RoleMissingError",
    "RoleInvalidError",
]