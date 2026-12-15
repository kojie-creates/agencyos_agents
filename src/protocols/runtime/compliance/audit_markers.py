"""
WQ-UNI-185 — Structural Markers for Must-Log Surfaces

Provides:
  - @must_emit decorator for method-level marking
  - AuditedWriter base class for writer-level marking
  - discover_marked_surfaces() for CI discovery

Authority: context/governance/audit_completeness_invariant.md
"""

from __future__ import annotations

import ast
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Set


# ---------------------------------------------------------------------------
# Decorator Marker: @must_emit
# ---------------------------------------------------------------------------

def must_emit(event_type: str) -> Callable:
    """
    Decorator marking a method as required to emit to ImmutableEventLog.

    Args:
        event_type: The EventType enum value (or registered custom type)
                    that this method MUST emit.

    Usage:
        class ControlViolationWriter:
            @must_emit(EventType.UCL_CONTROL_VIOLATION)
            def write(self, violation: ControlViolationRecord, ...) -> str:
                ...

    CI Gate Behavior:
        - Scans for @must_emit decorator
        - Verifies decorated method has registry entry
        - Verifies method body contains append_event() call path

    Runtime Behavior (dev mode only):
        - Optionally verifies emission occurred
        - No production overhead — checks are disabled outside dev mode
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Dev-mode runtime check (optional)
            # In production, this overhead is skipped
            return func(*args, **kwargs)

        # Marker attributes for CI discovery
        wrapper._must_emit_type = event_type
        wrapper._is_audited_surface = True
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Base Class Marker: AuditedWriter
# ---------------------------------------------------------------------------

class AuditRegistrationError(RuntimeError):
    """Raised when a writer extends AuditedWriter but is not in registry."""


class AuditEmissionError(RuntimeError):
    """Raised when a writer fails to emit correctly."""


class AuditedWriter:
    """
    Base class for all writers that must emit to ImmutableEventLog.

    Subclasses MUST define REQUIRED_EVENT_TYPE and call _emit()
    instead of calling event_log.append_event() directly.

    Usage:
        class ControlViolationWriter(AuditedWriter):
            REQUIRED_EVENT_TYPE = EventType.UCL_CONTROL_VIOLATION.value

            def write(self, violation: ControlViolationRecord, ...) -> str:
                payload = {...}
                return self._emit(payload, trace_id, turn_number, sequence)
    """

    REQUIRED_EVENT_TYPE: str | None = None

    def __init__(self, event_log: Any) -> None:
        """
        Initialize the audited writer with an ImmutableEventLog instance.

        Args:
            event_log: ImmutableEventLog instance for event emission

        Raises:
            AuditRegistrationError: If subclass is not in the must-log registry
        """
        self._event_log = event_log
        self._validate_registration()

    def _emit(
        self,
        payload: dict,
        trace_id: str,
        turn_number: int,
        sequence: int,
    ) -> str:
        """
        Emit event with the registered event type.

        Args:
            payload: Event payload dict
            trace_id: Causal trace identifier
            turn_number: Turn number from trace context
            sequence: Sequence number within trace

        Returns:
            The event_id assigned by ImmutableEventLog

        Raises:
            AuditEmissionError: If REQUIRED_EVENT_TYPE is not defined
        """
        if not self.REQUIRED_EVENT_TYPE:
            raise AuditEmissionError(
                f"Subclass {self.__class__.__name__} must define REQUIRED_EVENT_TYPE"
            )
        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=self.REQUIRED_EVENT_TYPE,
            payload=payload,
            ai_system_id=getattr(self, 'AI_SYSTEM_ID', "obexgate"),
        )

    def _validate_registration(self) -> None:
        """
        Verify this class is in the must-log registry.

        Raises:
            AuditRegistrationError: If subclass is not registered
        """
        from .audit_surface_registry import MUST_LOG_SURFACES

        class_name = self.__class__.__name__
        module = self.__class__.__module__
        # Build surface_id from module path
        # e.g., "runtime.compliance.control_violation_writer.ControlViolationWriter"
        # becomes "control_violation_writer.ControlViolationWriter"
        parts = module.split(".")
        if parts and parts[0] == "runtime":
            parts = parts[1:]
        surface_id = f"{parts[-1]}.{class_name}" if parts else class_name

        if not any(s.surface_id == surface_id for s in MUST_LOG_SURFACES):
            raise AuditRegistrationError(
                f"Writer {surface_id} is not in MUST_LOG_SURFACES registry. "
                f"All writers extending AuditedWriter must be registered. "
                f"See context/governance/audit_completeness_invariant.md"
            )


# ---------------------------------------------------------------------------
# CI Discovery Function
# ---------------------------------------------------------------------------

def discover_marked_surfaces(root_path: str | Path = None) -> Set[str]:
    """
    Discover all surfaces marked with @must_emit or AuditedWriter.

    Uses AST parsing to find:
    1. Functions/methods with @must_emit decorator
    2. Classes extending AuditedWriter

    Args:
        root_path: Root directory to scan (default: runtime/)

    Returns:
        Set of surface_id strings found in code (format: "module.ClassName")
    """
    if root_path is None:
        root_path = Path(__file__).parent.parent  # runtime/

    root_path = Path(root_path)
    marked_surfaces: Set[str] = set()

    for py_file in root_path.rglob("*.py"):
        if "test_" in py_file.name or py_file.name.startswith("_"):
            continue  # Skip test files and private modules

        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source)

            for node in ast.walk(tree):
                # Check for @must_emit decorator
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for decorator in node.decorator_list:
                        if isinstance(decorator, ast.Call) and \
                           isinstance(decorator.func, ast.Name) and \
                           decorator.func.id == "must_emit":
                            # Found @must_emit — build surface_id from parent class
                            module = py_file.stem
                            # Find parent class if this is a method
                            parent_class = _find_parent_class(tree, node)
                            if parent_class:
                                marked_surfaces.add(f"{module}.{parent_class}")
                            else:
                                marked_surfaces.add(f"{module}.{node.name}")

                # Check for AuditedWriter base class
                if isinstance(node, ast.ClassDef):
                    for base in node.bases:
                        if isinstance(base, ast.Name) and base.id == "AuditedWriter":
                            module = py_file.stem
                            marked_surfaces.add(f"{module}.{node.name}")

        except (SyntaxError, UnicodeDecodeError):
            continue  # Skip files with syntax errors or non-UTF-8 encoding

    return marked_surfaces


def _find_parent_class(tree: ast.AST, method_node: ast.AST) -> str | None:
    """
    Find the parent class name for a given method node.

    Args:
        tree: The AST tree to search
        method_node: The method node to find the parent class for

    Returns:
        The parent class name if found, None otherwise
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if item is method_node:
                    return node.name
    return None
