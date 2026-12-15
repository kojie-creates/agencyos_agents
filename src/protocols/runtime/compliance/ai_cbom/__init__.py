"""
AI Control Bill of Materials module — MOCK-BR-001.

Provides coverage mapping and CBOM-equivalent generation for AI compliance
controls atop the existing ControlInventoryStore.

Components:
  - CoverageMapper — maps controls to regulatory frameworks, computes
    coverage scores, and identifies gaps.
"""

from __future__ import annotations

from .coverage_mapper import CoverageMapper

__all__ = [
    "CoverageMapper",
]
