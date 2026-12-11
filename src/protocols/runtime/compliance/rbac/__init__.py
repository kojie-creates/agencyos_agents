"""
runtime.compliance.rbac — Role-Based Access Control for EVF Intake Engine.

WQ-UNI-146 — Role-Based Access & Action Control

Exposes:
    ActorContext        — carries actor identity through a runtime action
    RuntimeAction       — enum of enforceable runtime actions
    SharedCanonicalRoleResolver — loads role_descriptions.md as single authority
    RuntimeActionPermissions    — defines which roles can perform which actions
    RBACEnforcer        — enforcement decorator/wrapper
    RBACPermissionDenied — exception raised on permission denial
    InvalidRoleError    — exception raised on invalid role resolution

WQ-UNI-147, Harness B, and Harness C consume the ActorContext interface.
"""

from __future__ import annotations

from src.protocols.runtime.compliance.rbac.models import (
    ActorContext,
    RuntimeAction,
)
from src.protocols.runtime.compliance.rbac.resolver import (
    InvalidRoleError,
    SharedCanonicalRoleResolver,
)
from src.protocols.runtime.compliance.rbac.permissions import (
    RuntimeActionPermissions,
)
from src.protocols.runtime.compliance.rbac.enforcer import (
    RBACEnforcer,
    RBACPermissionDenied,
)

__all__ = [
    "ActorContext",
    "RuntimeAction",
    "InvalidRoleError",
    "SharedCanonicalRoleResolver",
    "RuntimeActionPermissions",
    "RBACEnforcer",
    "RBACPermissionDenied",
]
