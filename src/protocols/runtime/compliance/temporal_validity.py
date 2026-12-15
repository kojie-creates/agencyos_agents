"""
WQ-UNI-042 — Temporal Validity Engine: Core Engine

Core temporal validity evaluation engine.

Evaluates temporal validity of:
  - Regulatory frameworks (expires_at-based)
  - Cryptographic algorithms (sunset/hard_deadline-based)
  - Rule versions (lifecycle state-based)
  - Workflows (state machine-based)

Validity conditions:
  - VALID: Within temporal validity window
  - EXPIRED: Past valid_until date
  - DEPRECATED: Past sunset but before hard deadline
  - NOT_YET_VALID: Before valid_from date

This module does NOT:
  - Modify underlying records (evaluation only)
  - Block execution (observability, not enforcement)
  - Auto-correct expired states (reporting only)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from .validity_window import (
    ValidityCondition,
    TemporalValidityWindow,
    ValidityReport,
)


def parse_iso_date(date_str: Optional[str]) -> Optional[datetime]:
    """Parse ISO8601 date/datetime string to datetime."""
    if date_str is None:
        return None
    try:
        # Handle date-only strings (YYYY-MM-DD)
        if len(date_str) == 10:
            return datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(date_str)
    except (ValueError, TypeError):
        return None


def evaluate_temporal_validity(
    *,
    entity_id: str,
    entity_type: str,
    valid_from: Optional[str],
    valid_until: Optional[str],
    evaluated_at: Optional[datetime] = None,
) -> TemporalValidityWindow:
    """
    Evaluate temporal validity for a single entity.

    Args:
        entity_id: Identifier of the entity
        entity_type: Type of entity (e.g., "framework", "algorithm")
        valid_from: ISO8601 datetime when validity begins
        valid_until: ISO8601 datetime when validity expires
        evaluated_at: Reference datetime (defaults to now UTC)

    Returns:
        TemporalValidityWindow with condition evaluated
    """
    if evaluated_at is None:
        evaluated_at = datetime.now(timezone.utc)

    eval_str = evaluated_at.isoformat()
    valid_from_dt = parse_iso_date(valid_from)
    valid_until_dt = parse_iso_date(valid_until)

    # Check NOT_YET_VALID
    if valid_from_dt is not None and evaluated_at < valid_from_dt:
        return TemporalValidityWindow(
            valid_from=valid_from or "",
            valid_until=valid_until,
            evaluated_at=eval_str,
            condition=ValidityCondition.NOT_YET_VALID,
            entity_id=entity_id,
            entity_type=entity_type,
        )

    # Check EXPIRED
    if valid_until_dt is not None and evaluated_at > valid_until_dt:
        return TemporalValidityWindow(
            valid_from=valid_from or "",
            valid_until=valid_until,
            evaluated_at=eval_str,
            condition=ValidityCondition.EXPIRED,
            entity_id=entity_id,
            entity_type=entity_type,
        )

    # Check DEPRECATED (if valid_until is present but we're within 30 days)
    if valid_until_dt is not None:
        days_until_expiry = (valid_until_dt - evaluated_at).days
        if 0 <= days_until_expiry <= 30:
            return TemporalValidityWindow(
                valid_from=valid_from or "",
                valid_until=valid_until,
                evaluated_at=eval_str,
                condition=ValidityCondition.DEPRECATED,
                entity_id=entity_id,
                entity_type=entity_type,
            )

    # Default: VALID
    return TemporalValidityWindow(
        valid_from=valid_from or "",
        valid_until=valid_until,
        evaluated_at=eval_str,
        condition=ValidityCondition.VALID,
        entity_id=entity_id,
        entity_type=entity_type,
    )


def evaluate_framework_validity(
    framework_id: str,
    effective_date: Optional[str],
    expires_at: Optional[str],
    evaluated_at: Optional[datetime] = None,
) -> TemporalValidityWindow:
    """
    Evaluate validity of a regulatory framework.

    Args:
        framework_id: Framework identifier
        effective_date: ISO8601 effective date (valid_from)
        expires_at: ISO8601 expiry date (valid_until)
        evaluated_at: Reference datetime

    Returns:
        TemporalValidityWindow for the framework
    """
    return evaluate_temporal_validity(
        entity_id=framework_id,
        entity_type="framework",
        valid_from=effective_date,
        valid_until=expires_at,
        evaluated_at=evaluated_at,
    )


def evaluate_algorithm_validity(
    algorithm_id: str,
    activation_date: str,
    sunset_date: str,
    hard_deadline: str,
    evaluated_at: Optional[datetime] = None,
) -> TemporalValidityWindow:
    """
    Evaluate validity of a cryptographic algorithm.

    Uses three-phase lifecycle:
      - Before activation_date → NOT_YET_VALID
      - activation_date <= now < sunset_date → VALID
      - sunset_date <= now < hard_deadline → DEPRECATED
      - now >= hard_deadline → EXPIRED (FORBIDDEN)

    Args:
        algorithm_id: Algorithm identifier
        activation_date: ISO8601 activation date
        sunset_date: ISO8601 sunset date
        hard_deadline: ISO8601 hard deadline
        evaluated_at: Reference datetime

    Returns:
        TemporalValidityWindow for the algorithm
    """
    if evaluated_at is None:
        evaluated_at = datetime.now(timezone.utc)

    eval_str = evaluated_at.isoformat()
    activation_dt = parse_iso_date(activation_date)
    sunset_dt = parse_iso_date(sunset_date)
    hard_dt = parse_iso_date(hard_deadline)

    # Check NOT_YET_VALID
    if activation_dt and evaluated_at < activation_dt:
        return TemporalValidityWindow(
            valid_from=activation_date,
            valid_until=hard_deadline,
            evaluated_at=eval_str,
            condition=ValidityCondition.NOT_YET_VALID,
            entity_id=algorithm_id,
            entity_type="algorithm",
        )

    # Check EXPIRED (past hard deadline)
    if hard_dt and evaluated_at >= hard_dt:
        return TemporalValidityWindow(
            valid_from=activation_date,
            valid_until=hard_deadline,
            evaluated_at=eval_str,
            condition=ValidityCondition.EXPIRED,
            entity_id=algorithm_id,
            entity_type="algorithm",
        )

    # Check DEPRECATED (past sunset but before hard deadline)
    if sunset_dt and evaluated_at >= sunset_dt:
        return TemporalValidityWindow(
            valid_from=activation_date,
            valid_until=hard_deadline,
            evaluated_at=eval_str,
            condition=ValidityCondition.DEPRECATED,
            entity_id=algorithm_id,
            entity_type="algorithm",
        )

    # VALID (between activation and sunset)
    return TemporalValidityWindow(
        valid_from=activation_date,
        valid_until=hard_deadline,
        evaluated_at=eval_str,
        condition=ValidityCondition.VALID,
        entity_id=algorithm_id,
        entity_type="algorithm",
    )


def run_validity_scan(
    entities: list[dict],
    evaluated_at: Optional[datetime] = None,
) -> ValidityReport:
    """
    Run temporal validity scan across multiple entities.

    Args:
        entities: List of entity dicts with keys:
                  - entity_id
                  - entity_type
                  - valid_from (optional)
                  - valid_until (optional)
        evaluated_at: Reference datetime

    Returns:
        ValidityReport with aggregated results
    """
    if evaluated_at is None:
        evaluated_at = datetime.now(timezone.utc)

    windows = []
    counts = {
        ValidityCondition.VALID: 0,
        ValidityCondition.EXPIRED: 0,
        ValidityCondition.DEPRECATED: 0,
        ValidityCondition.NOT_YET_VALID: 0,
    }

    for entity in entities:
        window = evaluate_temporal_validity(
            entity_id=entity.get("entity_id", "unknown"),
            entity_type=entity.get("entity_type", "unknown"),
            valid_from=entity.get("valid_from"),
            valid_until=entity.get("valid_until"),
            evaluated_at=evaluated_at,
        )
        windows.append(window)
        counts[window.condition] += 1

    return ValidityReport(
        report_id=str(uuid.uuid4()),
        evaluated_at=evaluated_at.isoformat(),
        total_entities=len(entities),
        valid_count=counts[ValidityCondition.VALID],
        expired_count=counts[ValidityCondition.EXPIRED],
        deprecated_count=counts[ValidityCondition.DEPRECATED],
        not_yet_valid_count=counts[ValidityCondition.NOT_YET_VALID],
        validity_windows=windows,
    )
