"""Dashboard API — MOCK-BR-003.

Aggregates compliance coverage, gap analysis, evidence summaries, and drift
detection into a board-governance dashboard surface.
"""

from __future__ import annotations

from .pipeline import DashboardPipeline, configure_pipeline, get_pipeline

__all__ = [
    "DashboardPipeline",
    "configure_pipeline",
    "get_pipeline",
]
