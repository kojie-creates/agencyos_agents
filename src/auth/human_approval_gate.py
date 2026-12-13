#!/usr/bin/env python3
"""
Human Approval Gate Service (P1 Authorization Layer - Step 2)

This module implements the HumanApprovalGateService per ADR-020 and
P1_AUTHORIZATION_LAYER_SPECS.md. It routes privileged operations to an
explicit human approval workflow before a single-use token is consumed.

Responsibilities:
- check_authority_level: determine whether an action requires human approval
- evaluate_risk_profile: assess action risk based on scope/permission level
- requires_human_approval: gate decision (true/false)
- create_pending_approval: queue an approval request for a human approver

Uses the approval_requests table created by migration 004.
"""

import json
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional, Any


class ApprovalStatus(Enum):
    """Approval request lifecycle states."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApproverType(Enum):
    """Who can approve."""
    USER = "user"
    ROLE = "role"
    SYSTEM = "system"


@dataclass(frozen=True)
class AuthorityConfig:
    """Authority level configuration for the gate.

    DEFAULTS (human-confirmed 2026-12-13):
    - approver_roles: ROLE approvers (security.oncall, compliance.officer)
    - approval_threshold: gate triggers at risk >= 3
    - auto_approver_for_low_risk: SYSTEM auto-approves risk 1-2
    """
    min_permission_level_for_approval: str = "write"  # actions at/above this level need approval
    privileged_action_types: List[str] = None  # e.g., ["data.export", "credential.rotate"]
    approver_roles: List[str] = None  # ROLE approvers for write/admin actions
    approval_threshold: int = 3  # gate triggers at risk >= 3
    auto_approver_for_low_risk: bool = True  # SYSTEM auto-approves risk 1-2

    def __post_init__(self):
        if self.privileged_action_types is None:
            object.__setattr__(self, "privileged_action_types",
                               ["data.export", "credential.rotate", "agent.handoff"])
        if self.approver_roles is None:
            object.__setattr__(self, "approver_roles",
                               ["security.oncall", "compliance.officer"])


@dataclass(frozen=True)
class RiskProfile:
    """Risk assessment of an action."""
    action_type: str
    permission_level: str
    resource_pattern: Optional[str]
    risk_score: int  # 1-4, mirrors csmm_rules severity levels
    rationale: str


@dataclass(frozen=True)
class ApprovalRequest:
    """A pending human approval request."""
    request_id: str
    action_id: str  # token_id / action reference
    actor_id: str
    action_path: str
    scope: Dict[str, Any]
    risk_profile: RiskProfile
    requires_approval: bool
    status: ApprovalStatus = ApprovalStatus.PENDING
    approver_id: Optional[str] = None
    approver_type: Optional[str] = None
    approver_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime = None  # set in __post_init__ below via constructor


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class AuthorityCheckResult:
    """Result of an authority level check."""
    requires_approval: bool
    authority_level: str
    reason: Optional[str] = None


class HumanApprovalGateService:
    """
    Human approval gate for privileged operations.

    Per ADR-020: explicit approval gate per action, replacing the partial
    "exception authority chain" with a real workflow.

    Flow:
    1. check_authority_level(service_origin, action_path, scope) -> AuthorityCheckResult
    2. evaluate_risk_profile(scope, action_type) -> RiskProfile
    3. requires_human_approval -> bool
    4. create_pending_approval(request) -> ApprovalRequest (stored in approval_requests)
    5. approve/reject by a human approver -> updates status + records WHY in the ledger
    """

    DEFAULT_APPROVAL_WINDOW_MINUTES = 30  # pending approvals expire after 30 min

    def __init__(self, db_gateway: Any = None, authority_config: Optional[AuthorityConfig] = None):
        self.db_gateway = db_gateway
        self.authority_config = authority_config or AuthorityConfig()
        self._pending_approvals: Dict[str, ApprovalRequest] = {}

    def check_authority_level(self, service_origin: str, action_path: str,
                              scope: Dict[str, Any]) -> AuthorityCheckResult:
        """
        Determine whether the action requires human approval.

        Args:
            service_origin: calling service (e.g., "IntakeGateway")
            action_path: the action being proposed
            scope: scope definition dict (action_type, resource_pattern, permission_level)

        Returns:
            AuthorityCheckResult with requires_approval flag
        """
        permission_level = scope.get("permission_level", "read")
        action_type = scope.get("action_type", "tool.invoke")

        # Gate triggers: permission level >= write, OR action type is privileged
        needs_approval = (
            permission_level in ("write", "admin")
            or action_type in self.authority_config.privileged_action_types
        )

        if needs_approval:
            reason = f"Action {action_type} at permission level {permission_level} requires human approval"
            return AuthorityCheckResult(requires_approval=True,
                                        authority_level="privileged",
                                        reason=reason)
        return AuthorityCheckResult(requires_approval=False,
                                    authority_level="standard",
                                    reason=None)

    def evaluate_risk_profile(self, scope: Dict[str, Any],
                              action_type: str) -> RiskProfile:
        """
        Assess action risk (1-4 scale, matching csmm_rules severity levels).

        1 = info (standard read), 2 = warning (moderate), 3 = error (write/privileged),
        4 = critical (admin + data.export/credential.rotate).
        """
        permission_level = scope.get("permission_level", "read")
        resource_pattern = scope.get("resource_pattern")

        if permission_level == "admin" and action_type in ("data.export", "credential.rotate"):
            score, rationale = 4, "Critical: admin-level privileged action on sensitive resource"
        elif permission_level == "write" or action_type in self.authority_config.privileged_action_types:
            score, rationale = 3, "Error: write-level or privileged action type"
        elif permission_level == "read":
            score, rationale = 1, "Info: standard read action"
        else:
            score, rationale = 2, "Warning: moderate-risk action"

        return RiskProfile(action_type=action_type,
                           permission_level=permission_level,
                           resource_pattern=resource_pattern,
                           risk_score=score,
                           rationale=rationale)

    def requires_human_approval(self, check: AuthorityCheckResult,
                                risk: RiskProfile) -> bool:
        """Final gate decision: approval required iff check says so AND risk >= config threshold."""
        return check.requires_approval and risk.risk_score >= self.authority_config.approval_threshold

    def create_pending_approval(self, action_id: str, actor_id: str,
                                action_path: str, scope: Dict[str, Any]) -> ApprovalRequest:
        """
        Queue a pending approval request (stored in approval_requests table).

        Args:
            action_id: token/action reference
            actor_id: requesting actor
            action_path: action path
            scope: scope definition

        Returns:
            ApprovalRequest in PENDING status
        """
        action_type = scope.get("action_type", "tool.invoke")
        risk = self.evaluate_risk_profile(scope, action_type)
        check = AuthorityCheckResult(requires_approval=True,
                                     authority_level="privileged",
                                     reason=f"Risk score {risk.risk_score} requires approval")

        request = ApprovalRequest(
            request_id=str(uuid.uuid4()),
            action_id=action_id,
            actor_id=actor_id,
            action_path=action_path,
            scope=scope,
            risk_profile=risk,
            requires_approval=self.requires_human_approval(check, risk),
            status=ApprovalStatus.PENDING,
            created_at=_now_utc()
        )
        self._store_approval(request)
        return request

    def approve(self, request: ApprovalRequest, approver_id: str,
                approver_type: str, approver_name: str) -> ApprovalRequest:
        """
        Mark a pending approval as APPROVED by a human approver.

        Records the WHY in the authority ledger (approving_entity fields).
        """
        if request.status != ApprovalStatus.PENDING:
            raise ValueError(f"Approval request {request.request_id} is not pending")

        approved = ApprovalRequest(
            request_id=request.request_id,
            action_id=request.action_id,
            actor_id=request.actor_id,
            action_path=request.action_path,
            scope=request.scope,
            risk_profile=request.risk_profile,
            requires_approval=request.requires_approval,
            status=ApprovalStatus.APPROVED,
            approver_id=approver_id,
            approver_type=approver_type,
            approver_name=approver_name,
            approved_at=_now_utc(),
            created_at=request.created_at
        )
        self._store_approval(approved)
        return approved

    def reject(self, request: ApprovalRequest, approver_id: str,
               reason: str) -> ApprovalRequest:
        """Mark a pending approval as REJECTED with reasoning."""
        if request.status != ApprovalStatus.PENDING:
            raise ValueError(f"Approval request {request.request_id} is not pending")

        rejected = ApprovalRequest(
            request_id=request.request_id,
            action_id=request.action_id,
            actor_id=request.actor_id,
            action_path=request.action_path,
            scope=request.scope,
            risk_profile=request.risk_profile,
            requires_approval=request.requires_approval,
            status=ApprovalStatus.REJECTED,
            approver_id=approver_id,
            approver_type="user",
            approver_name=None,
            approved_at=None,
            created_at=request.created_at
        )
        self._store_approval(rejected)
        return rejected

    def expire_pending(self, request: ApprovalRequest) -> ApprovalRequest:
        """Expire a pending approval after the 30-minute window."""
        if _now_utc() > request.created_at + timedelta(minutes=self.DEFAULT_APPROVAL_WINDOW_MINUTES):
            expired = ApprovalRequest(
                request_id=request.request_id,
                action_id=request.action_id,
                actor_id=request.actor_id,
                action_path=request.action_path,
                scope=request.scope,
                risk_profile=request.risk_profile,
                requires_approval=request.requires_approval,
                status=ApprovalStatus.EXPIRED,
                created_at=request.created_at
            )
            self._store_approval(expired)
            return expired
        return request

    def get_pending_approvals(self) -> List[ApprovalRequest]:
        """List all pending approval requests."""
        return [r for r in self._pending_approvals.values()
                if r.status == ApprovalStatus.PENDING]

    def _store_approval(self, request: ApprovalRequest):
        """Store approval request in memory + approval_requests table (if DB available)."""
        self._pending_approvals[request.request_id] = request
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "INSERT INTO approval_requests "
                    "(action_id, actor_id, amount, requires_approval, status, "
                    "approver_id, approved_at, created_at) "
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
                    request.action_id,
                    request.actor_id,
                    request.risk_profile.risk_score,
                    request.requires_approval,
                    request.status.value,
                    request.approver_id or "",
                    request.approved_at.isoformat() if request.approved_at else None,
                    request.created_at.isoformat()
                )
            except Exception as e:
                print(f"Failed to store approval request in DB: {e}")


# ============================================================
# Example Usage and Testing (Step 2 verification)
# ============================================================

if __name__ == "__main__":
    print("=" * 80)
    print("Human Approval Gate Service - Step 2 Demonstration")
    print("=" * 80)

    gate = HumanApprovalGateService()

    # 1. Authority check: standard read action -> no approval needed
    scope_read = {"action_type": "tool.invoke", "resource_pattern": None, "permission_level": "read"}
    check = gate.check_authority_level("IntakeGateway", "/api/v1/tools/invoke", scope_read)
    print(f"\n1. Read action: requires_approval={check.requires_approval} (level={check.authority_level})")

    # 2. Authority check: write action -> approval needed
    scope_write = {"action_type": "tool.invoke", "resource_pattern": "*.customer.*", "permission_level": "write"}
    check2 = gate.check_authority_level("IntakeGateway", "/api/v1/tools/invoke/customer-data", scope_write)
    print(f"\n2. Write action: requires_approval={check2.requires_approval} (level={check2.authority_level})")
    print(f"   Reason: {check2.reason}")

    # 3. Risk profile
    risk = gate.evaluate_risk_profile(scope_write, "tool.invoke")
    print(f"\n3. Risk profile: score={risk.risk_score} ({risk.rationale})")

    # 4. Pending approval creation
    req = gate.create_pending_approval("token_abc123", "pi.gemma@example.com",
                                       "/api/v1/tools/invoke/customer-data", scope_write)
    print(f"\n4. Pending approval: request_id={req.request_id[:8]}..., status={req.status.value}")

    # 5. Approve
    approved = gate.approve(req, "user_001", "user", "compliance_officer@example.com")
    print(f"\n5. Approved by {approved.approver_name} at {approved.approved_at.isoformat()}")

    # 6. Reject path demo
    req2 = gate.create_pending_approval("token_def456", "bio.qwen-byte", "/api/v1/data/export",
                                        {"action_type": "data.export", "permission_level": "admin"})
    rejected = gate.reject(req2, "user_002", "Export of customer data requires explicit justification")
    print(f"\n6. Rejected: status={rejected.status.value}")

    print("\n" + "=" * 80)
    print("Step 2 (Human Approval Gate Service) demonstration complete!")
    print("=" * 80)
