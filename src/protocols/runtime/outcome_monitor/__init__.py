"""
WQ-391 — Outcome vs Impact Monitoring Layer.

Detects harmful or incorrect real-world outcomes despite governance-compliant
decisions. Exposes impact monitoring beyond the compliance boundary.

Public API:
    HarmSeverity        — severity enum for harm signals
    HarmSignal          — record of a detected harm signal
    DiscrepancyRecord   — record of a compliance-vs-harm discrepancy
    HarmOutcomeMonitor  — monitor that ingests harm signals and flags discrepancies
"""

from .harm_signal_schema import DiscrepancyRecord, HarmSeverity, HarmSignal
from .harm_outcome_monitor import HarmOutcomeMonitor

__all__ = [
    "HarmSeverity",
    "HarmSignal",
    "DiscrepancyRecord",
    "HarmOutcomeMonitor",
]
