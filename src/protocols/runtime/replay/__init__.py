"""
runtime.replay — Decision Replay & Reproducibility (WQ-262).

Public API:
    ReplayEngine   — orchestrates replay of a governance decision
    ReplayResult   — dataclass returned by ReplayEngine.replay()
    ReplayNotFound — raised when trace_id is not in the event log
    ReplayBlocker  — raised when rule_version_id is absent (non-deterministic)
"""

from .engine import ReplayEngine, ReplayResult, ReplayNotFound, ReplayBlocker

__all__ = ["ReplayEngine", "ReplayResult", "ReplayNotFound", "ReplayBlocker"]
