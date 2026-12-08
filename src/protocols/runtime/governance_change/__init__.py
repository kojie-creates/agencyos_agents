"""
runtime.governance_change — Governance Change Approval & Version Control.

WQ-270. Provides the full lifecycle for proposing, approving, and versioning
governance rule and policy changes with full auditability.

Public surface:
    ChangeKind             — enum: rule_update | policy_update | mapping_update
    ApprovalStatus         — enum: pending | approved | rejected
    ChangeProposal         — frozen dataclass; the submission record
    ChangeApproval         — frozen dataclass; the decision record
    VersionedChange        — frozen dataclass; approved change with version tag
    ChangeApprovalWorkflow — orchestrator; requires constructor injection
    InMemoryChangeStore    — backing store; requires constructor injection

Layer ownership:
    schema.py          — data model only, no I/O
    change_store.py    — state layer, injectable
    approval_workflow.py — workflow logic, injectable

Hard constraints (all stubs; Engineering must honour on implementation):
    - proposal_id and change_id are UUID4 strings.
    - approved_by must be non-empty (no anonymous approvals).
    - Cannot approve or reject an already-decided proposal.
    - Log writes are fire-and-forget; never block workflow operations.
    - Do not write to context/governance/ — that path is read-only governance.
    - Constructor injection only; no module-level singletons.
"""

from .schema import (
    ApprovalStatus,
    ChangeApproval,
    ChangeKind,
    ChangeProposal,
    VersionedChange,
)
from .change_store import InMemoryChangeStore
from .approval_workflow import ChangeApprovalWorkflow

__all__ = [
    "ApprovalStatus",
    "ChangeApproval",
    "ChangeKind",
    "ChangeProposal",
    "VersionedChange",
    "InMemoryChangeStore",
    "ChangeApprovalWorkflow",
]
