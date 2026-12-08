"""
Execution Sandbox Interface Layer — WQ-263.

Provides integration hooks for external sandboxed execution environments.
This module defines the contract (interface + schema) only — no sandbox
implementation is included or assumed.

Public surface:
    SandboxAdapter       — abstract protocol all adapters must satisfy
    SandboxMetadata      — frozen dataclass capturing one execution record
    SandboxStatus        — closed enum of possible execution outcomes
    SandboxTraceLinker   — records sandbox metadata into the governance trace
    StubSandboxAdapter   — example no-op adapter for testing and documentation
"""

from runtime.sandbox.interface import SandboxAdapter, SandboxStatus
from runtime.sandbox.metadata import SandboxMetadata
from runtime.sandbox.trace_linker import SandboxTraceLinker
from runtime.sandbox.stub_adapter import StubSandboxAdapter

__all__ = [
    "SandboxAdapter",
    "SandboxStatus",
    "SandboxMetadata",
    "SandboxTraceLinker",
    "StubSandboxAdapter",
]
