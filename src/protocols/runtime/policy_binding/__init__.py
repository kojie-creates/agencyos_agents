"""
Policy-to-Decision Binding Layer — WQ-265.

Exposes which policy and framework control caused each runtime decision.

Public surface:
    PolicyControlMapping   — schema dataclass (schema.py)
    PolicyBindingRegistry  — maps rule_id to policy + control references (registry.py)
    TraceEnricher          — attaches binding to TraceEvent output_state (trace_enricher.py)

Layer contract:
    - This package is read-only relative to governance.
      It reads from context/governance/rule_framework_mappings.json; it never writes to it.
    - It does not modify TraceEvent (frozen dataclass). Enrichment is carried in
      output_state["policy_binding"] on emitted events, and as a top-level field
      in CausalTraceRecord when the log is written.
    - All dependencies are injected; no module-level singletons that reach the filesystem.
"""

from .schema import PolicyControlMapping
from .registry import PolicyBindingRegistry
from .trace_enricher import TraceEnricher

__all__ = [
    "PolicyControlMapping",
    "PolicyBindingRegistry",
    "TraceEnricher",
]
