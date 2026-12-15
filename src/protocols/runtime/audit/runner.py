"""Re-export from top-level audit.runner for runtime package import hygiene.

WQ-UNI-3057: replaces fragile top-level `from audit.runner` imports that
could break when runtime/ is loaded without project root on sys.path.
"""
from audit.runner import run_audit  # noqa: F401

__all__ = ["run_audit"]
