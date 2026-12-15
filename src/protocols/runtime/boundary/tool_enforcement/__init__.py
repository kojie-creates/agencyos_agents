"""
runtime/boundary/tool_enforcement/__init__.py — WQ-UNI-061

Tool Boundary Enforcement Engine.

Explicitly defines and enforces all system permissions and external tool access.
Maps authority to tool access and prevents implicit or undefined tool usage.
"""

from src.protocols.runtime.boundary.tool_enforcement.schema import (
    ToolPermission,
    ToolDefinition,
    ToolAccessRecord,
    ToolBoundaryReport,
    ToolAccessDeniedError,
    ToolUndefinedError,
)
from src.protocols.runtime.boundary.tool_enforcement.enforcer import (
    define_tool,
    check_tool_access,
    generate_boundary_report,
)

__all__ = [
    "ToolPermission",
    "ToolDefinition",
    "ToolAccessRecord",
    "ToolBoundaryReport",
    "ToolAccessDeniedError",
    "ToolUndefinedError",
    "define_tool",
    "check_tool_access",
    "generate_boundary_report",
]
