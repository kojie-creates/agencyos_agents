# coding: utf-8
# WQ-UNI-3449
"""
runtime/compliance/eu_ai_act/art25_regulatory_events.py -- WQ-UNI-3449

Regulatory event domain: enums, dataclass, and event-type strings for the
external regulatory change pathway.

Separate from art25_event_types.py (technical drift pathway) to prevent
domain confusion and respect the additive-only constraint.

Authority: WQ-UNI-3449 architect design (2026-05-20)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import AnnexIIICategory
from src.protocols.runtime.compliance.eu_ai_act.art25_event_types import ART25_VALID_DIMENSIONS


# ---------------------------------------------------------------------------
# RegulatoryEventKind enum -- closed taxonomy
# ---------------------------------------------------------------------------

class RegulatoryEventKind(str, Enum):
    """External regulatory event categories that can trigger reclassification."""

    COMMISSION_GUIDELINES_ADOPTED = "commission_guidelines_adopted"
    ECJ_RULING = "ecj_ruling"
    SUPERVISOR_RECLASSIFICATION_REQUEST = "supervisor_reclassification_request"
    NATIONAL_LAW_AMENDMENT = "national_law_amendment"


# ---------------------------------------------------------------------------
# Set of valid Annex III category VALUE strings (for validation)
# ---------------------------------------------------------------------------

_ANNEX_III_CATEGORY_VALUES: frozenset[str] = frozenset(
    c.value for c in AnnexIIICategory
)


# ISO8601 regex: YYYY-MM-DD or YYYY-MM-DDThh:mm:ss with optional TZ
_ISO8601_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?)?$"
)


# ---------------------------------------------------------------------------
# RegulatoryEvent frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegulatoryEvent:
    """External regulatory event that may trigger Art25 reclassification.

    Fields:
        event_id:                     UUID4 hex, non-empty.
        kind:                         RegulatoryEventKind enum value.
        source:                       Human-readable source (e.g. "EU Commission").
        summary:                      Human-readable description.
        affected_dimensions:          Tuple of Art25 dimension strings (subset of
                                      ART25_VALID_DIMENSIONS).
        affected_annex_iii_categories: Tuple of Annex III category strings
                                      (subset of AnnexIIICategory values).
        effective_date:               ISO8601 date string, non-empty.
        url:                          Link to source document.
        detected_at:                  ISO8601 UTC timestamp.
    """

    event_id: str
    kind: RegulatoryEventKind
    source: str
    summary: str
    affected_dimensions: tuple[str, ...] = field(default_factory=tuple)
    affected_annex_iii_categories: tuple[str, ...] = field(default_factory=tuple)
    effective_date: str = ""
    url: str = ""
    detected_at: str = ""

    def __post_init__(self) -> None:
        if not self.event_id:
            raise ValueError("RegulatoryEvent.event_id must be non-empty")

        invalid_dims = set(self.affected_dimensions) - ART25_VALID_DIMENSIONS
        if invalid_dims:
            raise ValueError(
                f"RegulatoryEvent.affected_dimensions contains invalid values: "
                f"{sorted(invalid_dims)}. Valid: {sorted(ART25_VALID_DIMENSIONS)}"
            )

        invalid_cats = set(self.affected_annex_iii_categories) - _ANNEX_III_CATEGORY_VALUES
        if invalid_cats:
            raise ValueError(
                f"RegulatoryEvent.affected_annex_iii_categories contains invalid "
                f"values: {sorted(invalid_cats)}"
            )

        if not _ISO8601_RE.match(self.detected_at):
            raise ValueError(
                f"RegulatoryEvent.detected_at must be ISO8601; "
                f"got {self.detected_at!r}"
            )

        if not self.effective_date:
            raise ValueError("RegulatoryEvent.effective_date must be non-empty")


# ---------------------------------------------------------------------------
# New event-type strings -- regulatory pathway
# ---------------------------------------------------------------------------

regulatory_event_ingested = "regulatory_event_ingested"
    # An external regulatory event has been ingested.
    # Required payload fields: event_id, kind, source, summary,
    #   affected_dimensions, affected_annex_iii_categories,
    #   effective_date, url, detected_at

regulatory_reclassification_triggered = "regulatory_reclassification_triggered"
    # A regulatory event triggered a SUBSTANTIAL reclassification for a system.
    # Required payload fields: event_id, system_id, decision_id,
    #   classification, art25_anchor, triggered_at

annex_iii_reevaluation_queued = "annex_iii_reevaluation_queued"
    # An Annex III re-evaluation has been queued as a consequence of a
    # SUBSTANTIAL classification from a regulatory event.
    # Required payload fields: event_id, system_id, annex_iii_categories,
    #   art25_decision_id, queued_at


# ---------------------------------------------------------------------------
# Category assignment helper
# ---------------------------------------------------------------------------

def regulatory_event_category(event_type: str) -> str:
    """Return the category for a regulatory event type string.

    Always returns "regulatory" for known regulatory event strings.
    Returns "unknown" for unrecognised values.
    """
    _known = {
        regulatory_event_ingested,
        regulatory_reclassification_triggered,
        annex_iii_reevaluation_queued,
    }
    return "regulatory" if event_type in _known else "unknown"
