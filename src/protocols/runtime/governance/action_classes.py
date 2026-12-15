"""
WQ-UNI-3378 — AI User Scope and Activity Inventory: Enums.

Defines the closed taxonomy for AI activity surface kinds and action classes.
These enums are the authoritative vocabulary for the activity-inventory
subsystem (3378) and are referenced by authority registry (3379) and
knowledge assessment (3380).
"""

from __future__ import annotations

from enum import Enum


class SurfaceKind(str, Enum):
    """Closed taxonomy of AI invocation surfaces.

    Cannot be extended without a new WQ item.
    """
    SYSTEM = "system"
    TOOL = "tool"
    MODEL_PROVIDER = "model_provider"
    WORKFLOW = "workflow"


class ActionClass(str, Enum):
    """Closed taxonomy of risky action classes.

    Cannot be extended without a new WQ item.
    """
    SHELL_EXEC = "shell_exec"
    DATA_EXPORT = "data_export"
    CREDENTIAL_READ = "credential_read"
    MODEL_INVOKE_EXTERNAL = "model_invoke_external"
    ARTIFACT_PUBLISH = "artifact_publish"
