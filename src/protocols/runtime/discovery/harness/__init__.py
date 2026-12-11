"""Governance-Harness Orchestrator (WQ-HARNESS-05) — public surface."""
from src.protocols.runtime.discovery.harness.orchestrator import (
    HarnessResult,
    HarnessRunLog,
    run_harness,
)

__all__ = ["HarnessResult", "HarnessRunLog", "run_harness"]
