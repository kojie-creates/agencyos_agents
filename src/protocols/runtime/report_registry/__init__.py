"""
report_registry — WQ-272 Deterministic Compliance Report Reproducibility.

Exports:
  - ReportRecord   — frozen dataclass binding report_id to generation inputs
  - ReportRegistry — persistent store (runtime_state/report_registry.json)
  - ReportReproducer — re-runs a report from stored inputs and verifies hash
"""

from src.protocols.runtime.report_registry.schema import ReportRecord
from src.protocols.runtime.report_registry.registry import ReportRegistry
from src.protocols.runtime.report_registry.reproducer import ReportReproducer, ReproductionResult, compute_report_hash

__all__ = [
    "ReportRecord",
    "ReportRegistry",
    "ReportReproducer",
    "ReproductionResult",
    "compute_report_hash",
]
