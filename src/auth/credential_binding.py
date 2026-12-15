#!/usr/bin/env python3
"""
Credential-Target Binding Layer - Step 4 (from ADR-020 remaining steps)

Prevents credential reuse attacks by binding credentials to specific targets.
Uses the credential_bindings table created by migration 004.

A credential may only be used against the target it is bound to; any other
target is rejected (fail-closed).
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Any


@dataclass(frozen=True)
class CredentialBinding:
    """Binding of a credential to a specific target."""
    binding_id: str
    credential_id: str
    target_id: str
    scope: Dict[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class BindingCheckResult:
    """Result of a credential-vs-target binding check."""
    allowed: bool
    reason: Optional[str] = None


import json as _json

class CredentialBindingLayer:
    """
    Bind credentials to targets. Only bound (credential, target) pairs pass;
    unbound pairs are rejected fail-closed.
    """

    def __init__(self, db_gateway: Any = None):
        self.db_gateway = db_gateway
        self._bindings: Dict[str, CredentialBinding] = {}

    def bind(self, credential_id: str, target_id: str,
             scope: Dict[str, Any]) -> CredentialBinding:
        """Create a binding (stored in credential_bindings table)."""
        binding = CredentialBinding(
            binding_id=f"BIND-{credential_id[:8]}-{target_id[:8]}",
            credential_id=credential_id,
            target_id=target_id,
            scope=scope,
            created_at=datetime.now(timezone.utc)
        )
        self._store_binding(binding)
        return binding

    def check(self, credential_id: str, target_id: str) -> BindingCheckResult:
        """Verify credential is bound to this exact target."""
        for b in self._bindings.values():
            if b.credential_id == credential_id and b.target_id == target_id:
                return BindingCheckResult(allowed=True, reason=None)
        return BindingCheckResult(allowed=False,
                                  reason="Credential not bound to target - fail-closed rejection")

    def _store_binding(self, binding: CredentialBinding):
        self._bindings[binding.binding_id] = binding
        if self.db_gateway:
            try:
                self.db_gateway.execute(
                    "INSERT INTO credential_bindings "
                    "(credential_id, target_id, scope, created_at) VALUES ($1,$2,$3,$4)",
                    binding.credential_id, binding.target_id,
                    _json.dumps(binding.scope),
                    binding.created_at.isoformat())
            except Exception as e:
                print(f"Failed to store binding in DB: {e}")


if __name__ == "__main__":
    import json
    layer = CredentialBindingLayer()
    b = layer.bind("CRED-abc123", "TARGET-cust-001",
                   {"action_type": "tool.invoke", "resource_pattern": "*.customer.*"})
    print(f"Bound credential {b.credential_id} to target {b.target_id}")

    ok = layer.check("CRED-abc123", "TARGET-cust-001")
    print(f"Bound pair check: allowed={ok.allowed}")

    bad = layer.check("CRED-abc123", "TARGET-cust-002")
    print(f"Unbound pair check: allowed={bad.allowed} - {bad.reason}")
