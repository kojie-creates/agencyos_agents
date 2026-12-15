"""
WQ-128 — Queue Ingestion and Rehydration Gate

Enforces admissibility at every work queue entry boundary:
  - parse time (loading items from work_queue.md)
  - load time (rehydrating items from serialized/external form)
  - transition time (status transitions from draft/blocked to open)
  - normalization time (transforming raw records into executable queue items)

Construction gates (construction_gates.py) enforce admissibility when items are
first built in code. This module enforces admissibility when items arrive through
indirect paths: parsed from markdown, loaded from external representations, or
transitioned from non-executable states.

Authority:
  context/governance/work_queue_item_schema.md (WQ-119) — §1, §4, §5
  context/governance/global_state_classification_schema.md (WQ-123) — §3.3
  context/governance/pre_existence_admissibility_invariant.md (WQ-122) — §4
  context/governance/non_authoritative_elimination.md (WQ-124) — §3.3

Ingestion closure report:
  All known queue entry paths and their enforcement status are enumerated in
  INGESTION_PATHS below. This serves as the required ingestion-closure report
  for WQ-128.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

# Runtime root: two levels up from this file (innerlight_v_next/)
_RUNTIME_ROOT = Path(__file__).resolve().parents[2]

from .construction_gates import (
    QueueItemConstructionGate,
    ConstructionResult,
    UNCONSTRUCTABLE_OPEN_ITEM,
    MISSING_SOURCE_GROUNDING,
    MISSING_ADMISSIBILITY_FIELD,
    UNKNOWN_ADMISSIBILITY_CLASS,
    NON_AUTHORITATIVE_PROMOTION,
)


# ---------------------------------------------------------------------------
# Ingestion closure report — WQ-128 success criterion
# ---------------------------------------------------------------------------

INGESTION_PATHS = [
    {
        "path": "direct_construction",
        "description": "Item constructed in code via dict and passed to QueueItemConstructionGate",
        "enforced_by": "construction_gates.QueueItemConstructionGate",
        "enforcement_status": "enforced",
    },
    {
        "path": "markdown_parse",
        "description": "Item parsed from work_queue.md markdown at load time",
        "enforced_by": "queue_ingestion_gate.QueueIngestionGate.validate_parsed_item",
        "enforcement_status": "enforced",
    },
    {
        "path": "rehydration",
        "description": "Item loaded from a serialized/external representation (JSON, YAML, dict)",
        "enforced_by": "queue_ingestion_gate.QueueIngestionGate.validate_rehydrated_item",
        "enforcement_status": "enforced",
    },
    {
        "path": "status_transition_to_open",
        "description": "Item transitioning from draft/blocked to status: open",
        "enforced_by": "queue_ingestion_gate.QueueIngestionGate.validate_transition_to_open",
        "enforcement_status": "enforced",
    },
    {
        "path": "normalization",
        "description": "Raw or partial record normalized into an executable queue item",
        "enforced_by": "queue_ingestion_gate.QueueIngestionGate.validate_normalized_item",
        "enforcement_status": "enforced — normalization cannot produce valid open items from invalid input",
    },
    {
        "path": "manual_append",
        "description": "Item manually appended to work_queue.md by a human or tool",
        "enforced_by": "queue_ingestion_gate.QueueIngestionGate.validate_parsed_item (applied at next load)",
        "enforcement_status": "enforced at load time — items violating schema are quarantined before selection",
    },
]


# ---------------------------------------------------------------------------
# Output types
# ---------------------------------------------------------------------------

# Speculative language patterns that disqualify a source field value
_SPECULATIVE_SOURCE_PATTERNS = [
    "derived from wiki",
    "inferred from patterns",
    "speculative",
    "hypothetical",
    "exploratory",
    "derived-only",
    "inferred",
]

# Required fields for a status: open item (mirrors WQ-119 §1 + construction_gates)
_OPEN_ITEM_REQUIRED_FIELDS = [
    "source",
    "date",
    "priority",
    "signal",
    "primary_owner",
    "goal",
    "success_criteria",
    "constraints",
    "admissibility_basis",
]

# context priority values
_VALID_PRIORITIES = {"P0", "P1", "P2", "P3"}

# context signal values
_context_SIGNALS = {"structural_design", "implementation", "validation", "resolution"}

# Non-executable statuses (items in these states skip open-state validation)
_NON_EXECUTABLE_STATUSES = {"draft", "closed", "speculative"}


@dataclass(frozen=True)
class IngestionResult:
    """
    Result of a queue ingestion gate evaluation.

    Fields:
        ok:           True if the item passes ingestion checks and may proceed.
        status:       "admitted" | "quarantined" | "skipped"
                      skipped: item has a non-executable status (draft/closed/speculative);
                               not admitted for selection but not a violation.
        failure_type: Typed failure mode if ok=False. None if ok=True or skipped.
        missing_fields: List of required fields that were absent.
        detail:       Additional context.
        item_id:      The id field of the evaluated item, or "" if absent.
    """

    ok: bool
    status: str  # "admitted" | "quarantined" | "skipped"
    failure_type: Optional[str] = None
    missing_fields: List[str] = field(default_factory=list)
    detail: Optional[str] = None
    item_id: str = ""
    warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------


class QueueIngestionGate:
    """
    WQ-128 — Admissibility enforcement at all queue entry boundaries.

    Validates items at parse time, load time, transition time, and
    normalization time. Items that fail validation are quarantined —
    they must not reach queue selection or execution routing.

    All methods are fail-closed: any unexpected exception produces a
    quarantined result, never a false admission.
    """

    def __init__(self) -> None:
        self._construction_gate = QueueItemConstructionGate()

    # ------------------------------------------------------------------
    # Primary ingestion path: parsed from markdown / loaded from file
    # ------------------------------------------------------------------

    def validate_parsed_item(self, item: Dict[str, Any]) -> IngestionResult:
        """
        Validate an item parsed from work_queue.md at load time.

        Called for every item read from the queue file before it may
        participate in selection or routing. Items with non-executable
        statuses (draft/closed/speculative) are skipped — they are
        not violations but are not selectable.

        Args:
            item: A dict parsed from a queue record.

        Returns:
            IngestionResult: admitted, quarantined, or skipped.
        """
        try:
            return self._validate_item(item, path="markdown_parse")
        except Exception as exc:
            return IngestionResult(
                ok=False,
                status="quarantined",
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                detail=f"ingestion_gate_failure: {exc}",
                item_id=str(item.get("id", "")) if isinstance(item, dict) else "",
            )

    # ------------------------------------------------------------------
    # Rehydration path: items loaded from external/serialized form
    # ------------------------------------------------------------------

    def validate_rehydrated_item(self, item: Dict[str, Any]) -> IngestionResult:
        """
        Validate an item rehydrated from a serialized form (JSON, YAML, dict).

        Same enforcement as parse path — items entering through any external
        channel must satisfy the same admissibility requirements before being
        treated as open work.

        Args:
            item: A dict representing a work_queue item.

        Returns:
            IngestionResult: admitted, quarantined, or skipped.
        """
        try:
            return self._validate_item(item, path="rehydration")
        except Exception as exc:
            return IngestionResult(
                ok=False,
                status="quarantined",
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                detail=f"rehydration_gate_failure: {exc}",
                item_id=str(item.get("id", "")) if isinstance(item, dict) else "",
            )

    # ------------------------------------------------------------------
    # Transition path: status promoted to open
    # ------------------------------------------------------------------

    def validate_transition_to_open(self, item: Dict[str, Any]) -> IngestionResult:
        """
        Validate an item at the point of transition to status: open.

        Called when an item's status is being changed from draft/blocked to
        open. The item must satisfy full open-state admissibility requirements
        at this point — not at a later validation step.

        This path prevents draft drift: a draft that has existed without
        gaining required fields must not be promoted to open.

        Args:
            item: A dict representing a work_queue item about to become open.

        Returns:
            IngestionResult: admitted (may transition) or quarantined (must not transition).
        """
        try:
            item_id = str(item.get("id", "")) if isinstance(item, dict) else ""

            if not isinstance(item, dict):
                return IngestionResult(
                    ok=False,
                    status="quarantined",
                    failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                    detail="item is not a dict — transition to open rejected",
                    item_id=item_id,
                )

            # Force status: open for validation — this is a transition check
            candidate = dict(item)
            candidate["status"] = "open"

            result = self._run_construction_gate(candidate)
            if not result.ok:
                return IngestionResult(
                    ok=False,
                    status="quarantined",
                    failure_type=result.failure_type,
                    missing_fields=result.missing_fields,
                    detail=f"transition_to_open blocked: {result.detail}",
                    item_id=item_id,
                )

            # Check for speculative source language
            speculative_check = self._check_speculative_source(candidate)
            if speculative_check is not None:
                return IngestionResult(
                    ok=False,
                    status="quarantined",
                    failure_type=MISSING_SOURCE_GROUNDING,
                    missing_fields=["source"],
                    detail=speculative_check,
                    item_id=item_id,
                )

            # WQ-181: context reference resolution (warning only, non-blocking).
            context_warnings = self._check_context_references(candidate)

            return IngestionResult(
                ok=True,
                status="admitted",
                item_id=item_id,
                warnings=context_warnings,
            )

        except Exception as exc:
            return IngestionResult(
                ok=False,
                status="quarantined",
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                detail=f"transition_gate_failure: {exc}",
                item_id=str(item.get("id", "")) if isinstance(item, dict) else "",
            )

    # ------------------------------------------------------------------
    # Normalization path: raw records transformed into queue items
    # ------------------------------------------------------------------

    def validate_normalized_item(self, item: Dict[str, Any]) -> IngestionResult:
        """
        Validate a normalized item — a raw or partial record that has been
        transformed into a queue item shape.

        Normalization cannot produce valid open items from invalid input.
        This gate ensures that the normalization process has not coerced
        an incomplete or invalid record into an apparently valid open item.

        Args:
            item: A dict representing a normalized work_queue item.

        Returns:
            IngestionResult: admitted, quarantined, or skipped.
        """
        try:
            return self._validate_item(item, path="normalization")
        except Exception as exc:
            return IngestionResult(
                ok=False,
                status="quarantined",
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                detail=f"normalization_gate_failure: {exc}",
                item_id=str(item.get("id", "")) if isinstance(item, dict) else "",
            )

    # ------------------------------------------------------------------
    # Batch validation: load-time scan of all queue items
    # ------------------------------------------------------------------

    def validate_queue_batch(
        self, items: List[Dict[str, Any]]
    ) -> List[IngestionResult]:
        """
        Validate a batch of items loaded from the queue file.

        Used at load time to scan all items before any selection occurs.
        Returns one IngestionResult per item. Callers must quarantine or
        remove items where result.ok is False and result.status is "quarantined".

        Args:
            items: List of dicts parsed from work_queue.md.

        Returns:
            List of IngestionResult, one per item, in input order.
        """
        return [self.validate_parsed_item(item) for item in items]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _validate_item(self, item: Dict[str, Any], path: str) -> IngestionResult:
        """
        Core validation logic shared across all ingestion paths.

        Returns admitted for non-executable statuses (draft/closed/speculative).
        Returns quarantined for items that fail admissibility checks.
        Returns admitted for items that pass all checks.
        """
        item_id = str(item.get("id", "")) if isinstance(item, dict) else ""

        if not isinstance(item, dict):
            return IngestionResult(
                ok=False,
                status="quarantined",
                failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
                detail=f"[{path}] item is not a dict",
                item_id=item_id,
            )

        status = item.get("status", "")

        # Non-executable statuses: not a violation, not selectable
        if status in _NON_EXECUTABLE_STATUSES:
            return IngestionResult(
                ok=True,
                status="skipped",
                detail=f"[{path}] item has status='{status}' — non-executable, skipped",
                item_id=item_id,
            )

        # Only validate open/in_progress/blocked items for admissibility
        # blocked items do not need full open-state fields but must not be selectable
        if status == "blocked":
            # blocked items pass ingestion but are not selectable — skipped for selection
            return IngestionResult(
                ok=True,
                status="skipped",
                detail=f"[{path}] item has status='blocked' — not selectable, skipped",
                item_id=item_id,
            )

        # For status: open and status: in_progress, enforce full admissibility
        if status in ("open", "in_progress"):
            construction_result = self._run_construction_gate(item)
            if not construction_result.ok:
                return IngestionResult(
                    ok=False,
                    status="quarantined",
                    failure_type=construction_result.failure_type,
                    missing_fields=construction_result.missing_fields,
                    detail=f"[{path}] {construction_result.detail}",
                    item_id=item_id,
                )

            # Check for speculative source language
            speculative_check = self._check_speculative_source(item)
            if speculative_check is not None:
                return IngestionResult(
                    ok=False,
                    status="quarantined",
                    failure_type=MISSING_SOURCE_GROUNDING,
                    missing_fields=["source"],
                    detail=f"[{path}] {speculative_check}",
                    item_id=item_id,
                )

            # WQ-172: Check context reference resolution (warning only)
            context_warnings = self._check_context_references(item)

            return IngestionResult(
                ok=True,
                status="admitted",
                item_id=item_id,
                warnings=context_warnings,
            )

        # Unknown status: quarantine — do not allow ambiguously encoded items
        return IngestionResult(
            ok=False,
            status="quarantined",
            failure_type=UNCONSTRUCTABLE_OPEN_ITEM,
            detail=(
                f"[{path}] item has unknown status='{status}' — "
                "ambiguously encoded records cannot be treated as executable work"
            ),
            item_id=item_id,
        )

    def _run_construction_gate(self, item: Dict[str, Any]) -> ConstructionResult:
        """
        Run the QueueItemConstructionGate against an item.
        Returns ConstructionResult.
        """
        return self._construction_gate.validate(item)

    def _check_speculative_source(self, item: Dict[str, Any]) -> Optional[str]:
        """
        Check whether the source field contains speculative language.

        Returns None if the source is acceptable.
        Returns a detail string if speculative language is detected.
        """
        source = item.get("source", "")
        if not isinstance(source, str):
            return None
        source_lower = source.lower()
        for pattern in _SPECULATIVE_SOURCE_PATTERNS:
            if pattern in source_lower:
                return (
                    f"source field contains speculative language ('{pattern}') — "
                    f"source must be a non-speculative, grounded event"
                )
        return None

    # Regex to match context artifact paths (e.g. context/governance/foo.md)
    _context_REF_PATTERN = re.compile(r"context/[\w/._-]+")

    def _check_context_references(self, item: Dict[str, Any]) -> List[str]:
        """
        WQ-172 — Check that context artifact paths referenced in the
        source and admissibility_basis fields are resolvable on disk.

        Returns a list of WARNING strings for unresolvable references.
        Returns an empty list if all references resolve or no references exist.
        This check is non-blocking: items are still admitted even with warnings.
        """
        warnings: List[str] = []
        fields_to_check = ("source", "admissibility_basis")

        for field_name in fields_to_check:
            value = item.get(field_name, "")
            if not isinstance(value, str):
                continue
            refs = self._context_REF_PATTERN.findall(value)
            for ref in refs:
                resolved = _RUNTIME_ROOT / ref
                if not resolved.exists():
                    warnings.append(
                        f"unresolvable context reference in '{field_name}': "
                        f"'{ref}' does not exist at {resolved}"
                    )

        return warnings
