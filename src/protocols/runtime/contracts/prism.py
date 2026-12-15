"""WQ-UNI-3111 Step 0 — PRISM protocol surface (Kojie-owned).

This module MUST NOT import the Niti PRISM package.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class PRISMDomainLike(Protocol):
    name: str
    value: str


@runtime_checkable
class EvidenceGapLike(Protocol):
    gap_id: str
    domain: PRISMDomainLike
    severity: str
    type: str


@runtime_checkable
class PRISMDecisionPackageLike(Protocol):
    package_id: str
    org_id: str
    gaps: list
    summary: dict


@runtime_checkable
class FeedbackRecordLike(Protocol):
    record_id: str
    package_id: str
    payload: dict


class PRISMPipelineService(Protocol):
    def run(self, package: PRISMDecisionPackageLike) -> PRISMDecisionPackageLike: ...


class PRISMReportService(Protocol):
    def generate(self, package: PRISMDecisionPackageLike) -> dict[str, Any]: ...
