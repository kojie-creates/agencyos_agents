"""
WQ-385 — Multi-Jurisdiction Compliance Support.

Adds jurisdiction-aware compliance state tracking to the compliance layer.

Design:
    - JurisdictionComplianceState: frozen dataclass capturing the compliance
      state for a specific (jurisdiction, framework_id, rule_id) triple.
    - JurisdictionComplianceStore: in-memory, thread-safe store.
      Supports upsert and lookup by (jurisdiction, framework_id) or
      (jurisdiction, rule_id). Multiple jurisdictions may hold divergent
      states for the same rule_id or framework_id — this is the intended use.

No persistence layer: in-memory only, matching ComplianceStore pattern.
No coupling to existing ComplianceMonitor or ComplianceScore.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .compliance_schema import ComplianceLevel


@dataclass(frozen=True)
class JurisdictionComplianceState:
    """
    Compliance state for a (jurisdiction, framework_id, rule_id) triple.

    Fields:
        jurisdiction:       Region or regulatory domain identifier
                            (e.g. "EU", "US-CA", "SG").
        framework_id:       Regulatory framework identifier
                            (e.g. "EU-AI-ACT", "NIST-AI-RMF").
        rule_id:            Governance rule identifier (e.g. "GOV-R001").
        compliance_level:   ComplianceLevel (FULL, PARTIAL, NON_COMPLIANT).
        effective_date:     ISO8601 date string for when this state became
                            effective (e.g. "2026-04-13").
        notes:              Optional free-text explanation of the compliance
                            state or divergence rationale.
    """

    jurisdiction: str
    framework_id: str
    rule_id: str
    compliance_level: ComplianceLevel
    effective_date: str
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "jurisdiction": self.jurisdiction,
            "framework_id": self.framework_id,
            "rule_id": self.rule_id,
            "compliance_level": self.compliance_level.value,
            "effective_date": self.effective_date,
            "notes": self.notes,
        }


class JurisdictionComplianceStore:
    """
    In-memory, thread-safe store for JurisdictionComplianceState records.

    Keyed by (jurisdiction, framework_id, rule_id) — each triple has at most
    one active state. Upsert overwrites the existing state for a triple.

    Lookup strategies:
        get(jurisdiction, framework_id, rule_id)    — exact record or None
        list_by_jurisdiction(jurisdiction)          — all states for a region
        list_by_framework(framework_id)             — all states for a framework
        list_by_rule(rule_id)                       — all states for a rule
        list_by_jurisdiction_and_framework(j, fid)  — filtered by both
        list_all()                                  — all records
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Key: (jurisdiction, framework_id, rule_id)
        self._store: Dict[
            Tuple[str, str, str], JurisdictionComplianceState
        ] = {}

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def upsert(self, state: JurisdictionComplianceState) -> None:
        """
        Insert or replace the compliance state for the given triple.

        If a state already exists for (jurisdiction, framework_id, rule_id),
        it is overwritten with the new state. This is the only write path.
        """
        key = (state.jurisdiction, state.framework_id, state.rule_id)
        with self._lock:
            self._store[key] = state

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get(
        self,
        jurisdiction: str,
        framework_id: str,
        rule_id: str,
    ) -> Optional[JurisdictionComplianceState]:
        """Return the state for the exact triple, or None if not present."""
        key = (jurisdiction, framework_id, rule_id)
        with self._lock:
            return self._store.get(key)

    def list_by_jurisdiction(
        self, jurisdiction: str
    ) -> List[JurisdictionComplianceState]:
        """Return all states for the given jurisdiction."""
        with self._lock:
            return [
                s for s in self._store.values()
                if s.jurisdiction == jurisdiction
            ]

    def list_by_framework(
        self, framework_id: str
    ) -> List[JurisdictionComplianceState]:
        """Return all states for the given framework across all jurisdictions."""
        with self._lock:
            return [
                s for s in self._store.values()
                if s.framework_id == framework_id
            ]

    def list_by_rule(self, rule_id: str) -> List[JurisdictionComplianceState]:
        """Return all states for the given rule across all jurisdictions."""
        with self._lock:
            return [
                s for s in self._store.values()
                if s.rule_id == rule_id
            ]

    def list_by_jurisdiction_and_framework(
        self, jurisdiction: str, framework_id: str
    ) -> List[JurisdictionComplianceState]:
        """Return all states for the given (jurisdiction, framework_id) pair."""
        with self._lock:
            return [
                s for s in self._store.values()
                if s.jurisdiction == jurisdiction
                and s.framework_id == framework_id
            ]

    def list_all(self) -> List[JurisdictionComplianceState]:
        """Return all stored compliance states."""
        with self._lock:
            return list(self._store.values())
