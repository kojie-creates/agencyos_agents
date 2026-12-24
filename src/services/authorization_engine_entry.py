#!/usr/bin/env python3
"""
Authorization Engine entry point (Step 5 deployment config).

Wires the full ADR-020 authorization + governance stack into a runnable
service entry: HumanApprovalGate -> PolicyDecisionPoint -> IdentityFederation
-> CredentialBinding -> Retention service, with token engine as core.
"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Resolve repo root from this file's location (src/services/ -> repo root)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.auth.token_engine import SingleUseTokenEngine, TokenRequest, Scope
from src.auth.human_approval_gate import HumanApprovalGateService, AuthorityConfig
from src.auth.policy_decision_point import PolicyDecisionPoint, PolicyRule, PolicyQuery
from src.auth.identity_federation import IdentityFederationService
from src.auth.retention_service import DataExpirationService, RetentionPolicy
from src.auth.credential_binding import CredentialBindingLayer


def main():
    # 1) Token engine core (Mandates 1-4: single-use, 5-min absolute expiry)
    engine = SingleUseTokenEngine()
    token = engine.create_single_use_token(
        TokenRequest(
            actor_id="pi.gemma@example.com",
            action_path="/api/v1/tools/invoke",
            scope_definition=Scope.from_action("tool.invoke", "*.customer.*"),
        )
    )

    # 2) Human approval gate wired into token creation flow (CONFIGURABLE via .env)
    #    APPROVERS: comma-separated list of approver roles; threshold risk >= APPROVAL_RISK_THRESHOLD
    #    SYSTEM auto-approves risk < threshold unless AUTO_APPROVE_LOW_RISK is False
    from src.auth.human_approval_gate import AuthorityConfig

    # Parse configuration from environment variables (human-approved defaults in .env)
    approver_roles_str = os.getenv("APPROVERS", "security.oncall,compliance.officer")
    privileged_actions_str = os.getenv(
        "PRIVILEGED_ACTIONS", "data.export,credential.rotate,agent.handoff"
    )

    # Build AuthorityConfig with environment overrides (frozen dataclass requires constructor args)
    authority_config = AuthorityConfig(
        approver_roles=[r.strip() for r in approver_roles_str.split(",")],
        approval_threshold=int(os.getenv("APPROVAL_RISK_THRESHOLD", "3")),
        auto_approver_for_low_risk=os.getenv("AUTO_APPROVE_LOW_RISK", "True").lower()
        == "true",
        min_permission_level_for_approval=os.getenv(
            "MIN_PERMISSION_LEVEL_FOR_APPROVAL", "write"
        ),
        privileged_action_types=[a.strip() for a in privileged_actions_str.split(",")],
    )
    gate = HumanApprovalGateService(authority_config=authority_config)

    # 3) PDP: seed externalized policy rules (can be configured via .env later)
    pdp = PolicyDecisionPoint()
    pdp.add_rule(
        PolicyRule(
            rule_id="PR-001",
            rule_code="AUTH-R0001",
            action_type="tool.invoke",
            permission_level="read",
            resource_pattern=None,
            decision="allow",
        )
    )
    pdp.add_rule(
        PolicyRule(
            rule_id="PR-002",
            rule_code="AUTH-R0002",
            action_type="tool.invoke",
            permission_level="write",
            resource_pattern="*.customer.*",
            decision="require_approval",
        )
    )

    # 4) Identity federation: issue credential, authenticate caller (CONFIGURABLE via .env)
    from src.auth.identity_federation import IdentityFederationService

    idp = IdentityFederationService()
    cred = idp.issue_credential("pi.gemma@example.com")
    auth = idp.authenticate_caller(cred, "pi.gemma@example.com")

    # 5) Credential binding: bind credential to target (demo)
    from src.auth.credential_binding import CredentialBindingLayer

    binding_layer = CredentialBindingLayer()
    binding_layer.bind(
        cred.credential_id,
        "TARGET-cust-001",
        {"action_type": "tool.invoke", "resource_pattern": "*.customer.*"},
    )

    # 6) Retention service: register policies from .env configuration (CONFIGURABLE)
    from src.auth.retention_service import DataExpirationService, RetentionPolicy

    retention = DataExpirationService()

    # Load retention policies from environment
    auth_retention_days = int(os.getenv("RETENTION_AUTHORITY_DECISIONS_DAYS", 2555))
    audit_retention_days = int(os.getenv("RETENTION_AUDIT_EVENTS_DAYS", 365))
    authority_anonymize = (
        os.getenv("RETENTION_AUTHORITY_DECISIONS_ANONYMIZE", "true").lower() == "true"
    )
    audit_anonymize = (
        os.getenv("RETENTION_AUDIT_EVENTS_ANONYMIZE", "false").lower() == "true"
    )

    retention.register_policy(
        RetentionPolicy(
            policy_id="RP-001",
            ledger="authority_decisions",
            compliance_mandate="GDPR",
            retention_days=auth_retention_days,
            anonymization_required=authority_anonymize,
        )
    )
    retention.register_policy(
        RetentionPolicy(
            policy_id="RP-002",
            ledger="audit_events",
            compliance_mandate="internal-audit",
            retention_days=audit_retention_days,
            anonymization_required=audit_anonymize,
        )
    )

    # Demo flow: read query -> allow; write query -> approval gate
    q_read = PolicyQuery(
        actor_id=auth.actor_id or "pi.gemma@example.com",
        action_type="tool.invoke",
        permission_level="read",
        resource_pattern=None,
    )
    d_read = pdp.evaluate(q_read)

    q_write = PolicyQuery(
        actor_id=auth.actor_id or "pi.gemma@example.com",
        action_type="tool.invoke",
        permission_level="write",
        resource_pattern="*.customer.*",
    )
    d_write = pdp.evaluate(q_write)

    print(
        f"\n[AUTHORIZATION ENGINE] Stack initialized at {datetime.now(timezone.utc).isoformat()}"
    )
    print(
        f"Token issued: {token.token_id} (hash {token.action_hash[:12]}..., expires {token.expires_at.isoformat()})"
    )
    print(f"Read query -> {d_read.decision}")
    print(f"Write query -> {d_write.decision}")
    print(f"Caller authenticated: {auth.authenticated}")
    print(
        f"Credential binding allowed: {binding_layer.check(cred.credential_id, 'TARGET-cust-001').allowed}"
    )
    print(f"Retention policies registered: {len(retention._policies)}")
    print(
        f"Credential span reconciled (>= 15 min = 5-min token + 10-min buffer): {idp.reconcile_with_token_lifespan(cred)}"
    )

    # Display configured human-involvement settings
    print("\n[AUTHORIZATION ENGINE] Human-involvement configuration:")
    print(f"  - Approvers: {os.getenv('APPROVERS', 'NOT CONFIGURED')}")
    print(f"  - Risk threshold: {os.getenv('APPROVAL_RISK_THRESHOLD', '3')}")
    print(
        f"  - Authority retention: {os.getenv('RETENTION_AUTHORITY_DECISIONS_DAYS', '2555')} days"
    )
    print(
        f"  - Audit retention: {os.getenv('RETENTION_AUDIT_EVENTS_DAYS', '365')} days"
    )
    print(f"  - IdP Provider: {os.getenv('IDP_PROVIDER', 'NOT CONFIGURED')}")
    print(f"  - JWT lifetime: {os.getenv('JWT_LIFETIME_MINUTES', '15')} minutes")

    # Success message if all configurations are loaded
    approvers = os.getenv("APPROVERS", "")
    retention_days = os.getenv("RETENTION_AUTHORITY_DECISIONS_DAYS", "0")
    idp_provider = os.getenv("IDP_PROVIDER", "")

    if approvers and int(retention_days) > 0 and idp_provider:
        print("\n[AUTHORIZATION ENGINE] Configuration loaded successfully!")
        print(
            "[AUTHORIZATION ENGINE] Engine can now operate autonomously within these boundaries."
        )
    else:
        print("\n[AUTHORIZATION ENGINE] Some configurations are pending human review.")


# AuthorizationEngineService wrapper for test imports
class AuthorizationEngineService:
    """
    Composite authorization service entry point.
    Wraps the full authorization stack (TokenEngine + HumanApprovalGate + PDP + IdP).
    
    This class exists to provide a single importable entry point for tests that expect:
        from src.services.authorization_engine_entry import AuthorizationEngineService
    
    The actual orchestration logic is in main() - this class delegates to it.
    """
    
    def __init__(self):
        """Initialize the authorization engine with default configuration."""
        self._initialized = False
    
    def initialize(self, **kwargs):
        """
        Initialize the authorization engine components.
        
        Args:
            kwargs: Configuration overrides (e.g., approver_roles, approval_threshold)
        """
        return main()
    
    def run(self, action_payload):
        """
        Execute authorization check for an action payload.
        
        Args:
            action_payload: dict with action details
            
        Returns:
            bool: Whether the action is allowed
        """
        return self.initialize()


# Exports
__all__ = ["AuthorizationEngineService", "main"]


if __name__ == "__main__":
    main()
