"""
Regulation Amendment Detection & Storage — WQ-UNI-200.

Tracks detected amendments to source regulations and determines which
decisions require re-evaluation when a regulation version changes.

Amendment detection inputs:
  1. RegulatoryIntelligenceAgent.process_change() with change_type=amendment (WQ-UNI-023)
  2. RegulatoryFrameworkStore.ingest() version change detection
  3. Explicit declaration by Architect via RegulationAmendmentStore.ingest_amendment()

Amendment scope determines re-evaluation requirement:
  MAJOR   -> full re-evaluation of in-scope decisions
  MINOR   -> targeted re-evaluation restricted to applicability_scope
  REPEAL  -> in-scope decisions sealed (cannot be re-evaluated under new text)
  CLARIFICATION -> no re-evaluation required; note added to audit trail

Persistence: runtime/data/regulation_amendments.json
Thread-safety: not guaranteed — single-process use only.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Data path
# ---------------------------------------------------------------------------

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "regulation_amendments.json"


# ---------------------------------------------------------------------------
# AmendmentScope — closed taxonomy
# ---------------------------------------------------------------------------

class AmendmentScope(str, Enum):
    """
    Closed taxonomy of regulatory amendment severities.

    MAJOR          — Substantive change. Full re-evaluation of in-scope decisions required.
    MINOR          — Narrow change. Targeted re-evaluation restricted to applicability_scope.
    CLARIFICATION  — No re-evaluation required. Note added to audit trail.
    REPEAL         — Provisions removed. In-scope decisions sealed at original version.
    """
    MAJOR = "major"
    MINOR = "minor"
    CLARIFICATION = "clarification"
    REPEAL = "repeal"

    def requires_reevaluation(self) -> bool:
        """True if this amendment scope requires re-evaluation of prior decisions."""
        return self in (AmendmentScope.MAJOR, AmendmentScope.MINOR)


# ---------------------------------------------------------------------------
# RegulationAmendment — amendment record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegulationAmendment:
    """
    A detected amendment to a source regulation.

    Produced by:
      - RegulatoryIntelligenceAgent.process_change() when change_type == amendment
      - RegulatoryFrameworkStore.ingest() on version change
      - Explicit declaration by Architect

    This is the trigger for the re-evaluation contract. When an amendment with
    reevaluation_required=True is ingested, RegulationDriftRouter determines
    which prior decisions must be re-evaluated.

    Parameters
    ----------
    amendment_id:
        Unique identifier (UUID4).
    framework_id:
        Regulatory framework, e.g. "EU_AI_ACT", "HIPAA".
    previous_version:
        The version this amendment supersedes. None for the initial version
        ingestion of a framework.
    new_version:
        The new version introduced by this amendment.
    new_effective_date:
        ISO8601 date string (YYYY-MM-DD) of the new regulation text.
    change_scope:
        AmendmentScope value classifying the severity of the change.
    detected_at:
        ISO8601 datetime string when the amendment was detected/recorded.
    detected_by:
        Source of the amendment record:
          "RegulatoryIntelligenceAgent" — from WQ-UNI-023 processing
          "RegulatoryFrameworkStore"     — from version change on ingest
          "Architect"                    — explicit declaration
    source_ref:
        Official publication URL or citation for the amendment.
    applicability_scope:
        Free-text description of which articles/sections changed.
        Used to scope targeted re-evaluation for MINOR amendments.
        Empty string if scope is framework-wide.
    reevaluation_required:
        True for MAJOR and MINOR scopes. False for CLARIFICATION and REPEAL.
        Note: REPEAL decisions are SEALED, not re-evaluated.
    """

    amendment_id: str
    framework_id: str
    previous_version: str | None
    new_version: str
    new_effective_date: str                    # ISO8601 date
    change_scope: AmendmentScope
    detected_at: str                          # ISO8601 datetime
    detected_by: str
    source_ref: str
    applicability_scope: str = ""
    reevaluation_required: bool = True

    def __post_init__(self) -> None:
        # Enforce derived field consistency
        object.__setattr__(
            self,
            "reevaluation_required",
            self.change_scope.requires_reevaluation(),
        )

    def to_audit_dict(self) -> dict[str, Any]:
        """Return an audit-safe dict representation."""
        return {
            "amendment_id": self.amendment_id,
            "framework_id": self.framework_id,
            "previous_version": self.previous_version,
            "new_version": self.new_version,
            "new_effective_date": self.new_effective_date,
            "change_scope": self.change_scope.value,
            "detected_at": self.detected_at,
            "detected_by": self.detected_by,
            "source_ref": self.source_ref,
            "applicability_scope": self.applicability_scope,
            "reevaluation_required": self.reevaluation_required,
        }


# ---------------------------------------------------------------------------
# RegulationAmendmentStore
# ---------------------------------------------------------------------------

class RegulationAmendmentStore:
    """
    Stores and retrieves regulatory amendment records.

    Persistence: runtime/data/regulation_amendments.json
    Thread-safety: not guaranteed — single-process use only.
    """

    def __init__(self, data_path: Path = _DATA_PATH) -> None:
        self._path = data_path
        self._all: dict[str, dict[str, Any]] = {}   # amendment_id -> raw dict
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest_amendment(self, amendment: RegulationAmendment) -> None:
        """
        Record a regulatory amendment.

        Args:
            amendment: The RegulationAmendment to store.
        """
        self._all[amendment.amendment_id] = asdict(amendment)
        self._save()

    def get(self, amendment_id: str) -> RegulationAmendment | None:
        """
        Retrieve an amendment by ID.

        Args:
            amendment_id: The amendment identifier.

        Returns:
            RegulationAmendment or None if not found.
        """
        raw = self._all.get(amendment_id)
        if raw is None:
            return None
        return RegulationAmendment(**raw)

    def get_amendments_for_framework(
        self, framework_id: str
    ) -> list[RegulationAmendment]:
        """
        Return all amendments for a framework, in chronological order.

        Args:
            framework_id: The regulatory framework identifier.

        Returns:
            List of RegulationAmendment, oldest first.
        """
        amendments = [
            RegulationAmendment(**raw)
            for raw in self._all.values()
            if raw.get("framework_id") == framework_id
        ]
        amendments.sort(key=lambda a: a.detected_at)
        return amendments

    def get_pending_reevaluations(
        self,
    ) -> list[RegulationAmendment]:
        """
        Return all amendments that require re-evaluation.

        Returns amendments with reevaluation_required=True, sorted oldest first.

        Returns:
            List of RegulationAmendment requiring re-evaluation.
        """
        pending = [
            RegulationAmendment(**raw)
            for raw in self._all.values()
            if raw.get("reevaluation_required", False)
        ]
        pending.sort(key=lambda a: a.detected_at)
        return pending

    def create_amendment(
        self,
        framework_id: str,
        previous_version: str | None,
        new_version: str,
        new_effective_date: str,
        change_scope: AmendmentScope,
        detected_by: str,
        source_ref: str,
        applicability_scope: str = "",
    ) -> RegulationAmendment:
        """
        Convenience constructor: create and ingest a new amendment.

        Canonical way to record an amendment.

        Args:
            framework_id: Regulatory framework identifier.
            previous_version: Version being superseded. None for initial ingestion.
            new_version: New version string.
            new_effective_date: ISO8601 date of the new regulation text.
            change_scope: AmendmentScope classifying the change.
            detected_by: Source of detection.
            source_ref: Official source URL or citation.
            applicability_scope: Free-text scope description for MINOR amendments.

        Returns:
            The newly created RegulationAmendment.
        """
        amendment = RegulationAmendment(
            amendment_id=str(uuid.uuid4()),
            framework_id=framework_id,
            previous_version=previous_version,
            new_version=new_version,
            new_effective_date=new_effective_date,
            change_scope=change_scope,
            detected_at=datetime.now(timezone.utc).isoformat(),
            detected_by=detected_by,
            source_ref=source_ref,
            applicability_scope=applicability_scope,
        )
        self.ingest_amendment(amendment)
        return amendment

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._all = raw.get("all", {})
        except (json.JSONDecodeError, KeyError):
            self._all = {}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"all": self._all}
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
