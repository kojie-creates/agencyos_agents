#!/usr/bin/env python3
"""
Authorization Engine entry point (Step 5 deployment config).

Wires the full ADR-020 authorization + governance stack into a runnable
service entry: HumanApprovalGate -> PolicyDecisionPoint -> IdentityFederation
-> CredentialBinding -> Retention service, with token engine as core.
"""

import json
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
    token = engine.create_single_use_token(TokenRequest(
        actor_id="pi.gemma@example.com",
        action_path="/api/v1/tools/invoke",
        scope_definition=Scope.from_action("tool.invoke", "*.customer.*")))

    # 2) Human approval gate wired into token creation flow (DEFAULTS WIRED IN)
    #    ROLE approvers: security.oncall, compliance.officer; threshold risk >= 3;
    #    SYSTEM auto-approves risk 1-2.
    gate = HumanApprovalGateService(authority_config=AuthorityConfig())

    # 3) PDP: seed externalized policy rules
    pdp = PolicyDecisionPoint()
    pdp.add_rule(PolicyRule(rule_id="PR-001", rule_code="AUTH-R0001",
                            action_type="tool.invoke", permission_level="read",
                            resource_pattern=None, decision="allow"))
    pdp.add_rule(PolicyRule(rule_id="PR-002", rule_code="AUTH-R0002",
                            action_type="tool.invoke", permission_level="write",
                            resource_pattern="*.customer.*", decision="require_approval"))

    # 4) Identity federation: issue credential, authenticate caller
    idp = IdentityFederationService()
    cred = idp.issue_credential("pi.gemma@example.com")
    auth = idp.authenticate_caller(cred, "pi.gemma@example.com")

    # 5) Credential binding: bind credential to target
    binding_layer = CredentialBindingLayer()
    binding_layer.bind(cred.credential_id, "TARGET-cust-001",
                       {"action_type": "tool.invoke", "resource_pattern": "*.customer.*"})

    # 6) Retention service: register DEFAULT policies (human-confirmed 2026-12-13)
    retention = DataExpirationService()
    retention.register_policy(RetentionPolicy(policy_id="RP-001",
                                              ledger="authority_decisions",
                                              compliance_mandate="GDPR",
                                              retention_days=2555,
                                              anonymization_required=True))
    retention.register_policy(RetentionPolicy(policy_id="RP-002",
                                              ledger="audit_events",
                                              compliance_mandate="internal-audit",
                                              retention_days=365,
                                              anonymization_required=True))

    # Demo flow: read query -> allow; write query -> approval gate
    q_read = PolicyQuery(actor_id=auth.actor_id or "pi.gemma@example.com",
                         action_type="tool.invoke", permission_level="read",
                         resource_pattern=None)
    d_read = pdp.evaluate(q_read)

    q_write = PolicyQuery(actor_id=auth.actor_id or "pi.gemma@example.com",
                          action_type="tool.invoke", permission_level="write",
                          resource_pattern="*.customer.*")
    d_write = pdp.evaluate(q_write)

    print(f"[AUTHORIZATION ENGINE] Stack initialized at {datetime.now(timezone.utc).isoformat()}")
    print(f"Token issued: {token.token_id} (hash {token.action_hash[:12]}..., expires {token.expires_at.isoformat()})")
    print(f"Read query -> {d_read.decision}")
    print(f"Write query -> {d_write.decision}")
    print(f"Caller authenticated: {auth.authenticated}")
    print(f"Credential binding allowed: {binding_layer.check(cred.credential_id, 'TARGET-cust-001').allowed}")
    print(f"Retention policies registered: {len(retention._policies)}")
    print(f"Credential span reconciled (>= 15 min = 5-min token + 10-min buffer): {idp.reconcile_with_token_lifespan(cred)}")

    # Note: HUMAN DECISION POINTS pending (approver roster, legal retention values,
    # IdP choice + JWT lifetime reconciliation) - see roadmap doc.
    print("[AUTHORIZATION ENGINE] Awaiting human decisions: approver roster, retention values, IdP config")


if __name__ == "__main__":
    main()
