"""
GDPR Art 35 DPIA Conditions — WQ-UNI-369.

UnblockingCondition for Art 25 enforcement:
  art35_dpia_complete — ATTESTATION_EXISTS condition verifying DPIA completion.

This module implements the ATTESTATION_EXISTS condition for Art 25 (Privacy by Design),
where DPIA completion is a hard precondition (not advisory).

Reference: GDPR Art 25, Art 35; WP29 DPIA Guidelines.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionType,
    UnblockingCondition,
)


# ---------------------------------------------------------------------------
# Attestation errors
# ---------------------------------------------------------------------------

class AttestationNotFoundError(ValueError):
    """Raised when attestation file is not found."""
    pass


class MalformedAttestationError(ValueError):
    """Raised when attestation JSON is malformed or missing required fields."""
    pass


# ---------------------------------------------------------------------------
# Required fields in a valid DPIA attestation
# ---------------------------------------------------------------------------

_REQUIRED_ATTESTATION_FIELDS = frozenset({
    "attestation_id",
    "processing_activity_id",
    "stages",
    "risk_assessments",
    "mitigation_measures",
    "residual_risks",
    "dpo_opinion",
    "overall_assessment",
    "art25_precondition_met",
    "assessed_at",
    "window_end",
    "instrument_id",
    "instrument_version",
})


# ---------------------------------------------------------------------------
# Condition factory
# ---------------------------------------------------------------------------

def art35_dpia_complete_condition(
    processing_activity_id: str,
) -> UnblockingCondition:
    """
    Create an art35_dpia_complete UnblockingCondition for Art 25 enforcement.

    Parameters
    ----------
    processing_activity_id: Processing activity whose DPIA is being verified.

    Returns
    -------
    UnblockingCondition
        condition_type = ATTESTATION_EXISTS
        parameters = {"control_id": "art35_dpia_complete", "system_id": processing_activity_id}

    Usage with ConditionEvaluator::

        condition = art35_dpia_complete_condition("act_001")
        context = ConditionContext(attestation_store_path="/path/to/store", ...)
        result = evaluator.evaluate(condition, context)
    """
    return UnblockingCondition(
        condition_id=f"art35_dpia_complete_{processing_activity_id}",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        parameters={
            "control_id": "art35_dpia_complete",
            "system_id": processing_activity_id,
        },
        description=f"DPIA attestation exists and valid for processing activity '{processing_activity_id}'",
    )


# ---------------------------------------------------------------------------
# Attestation retrieval
# ---------------------------------------------------------------------------

def get_art35_attestation(
    processing_activity_id: str,
    attestation_store_path: str,
    current_time: Optional[str] = None,
) -> Optional[dict]:
    """
    Retrieve and validate a DPIA attestation from the attestation store.

    Returns None if:
      - File does not exist
      - Attestation is expired (window_end < current_time)
      - art25_precondition_met is False

    Raises MalformedAttestationError if:
      - JSON is malformed
      - Required fields are missing

    Parameters
    ----------
    processing_activity_id: Processing activity identifier.
    attestation_store_path: Path to attestation store directory.
    current_time: ISO8601 string for expiry check. Defaults to now.

    Returns
    -------
    dict | None
        Attestation data dict, or None if not found/expired/invalid.
    """
    import datetime

    if current_time is None:
        current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Scan for matching attestation file
    # Pattern: attestation_art35_dpia_complete_{processing_activity_id}_{date}.json
    if not os.path.isdir(attestation_store_path):
        return None

    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
    base_pattern = f"attestation_art35_dpia_complete_{processing_activity_id}_"

    # Look for today's file first, then scan for any matching
    candidate = os.path.join(attestation_store_path, f"{base_pattern}{today}.json")
    if os.path.isfile(candidate):
        return _load_and_validate(candidate, processing_activity_id, current_time)

    # Fallback: scan directory for any matching file
    for fname in os.listdir(attestation_store_path):
        if not fname.startswith(f"attestation_art35_dpia_complete_{processing_activity_id}_"):
            continue
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(attestation_store_path, fname)
        if os.path.isfile(fpath):
            result = _load_and_validate(fpath, processing_activity_id, current_time)
            if result is not None:
                return result

    return None


def _load_and_validate(fpath: str, processing_activity_id: str, current_time: str) -> Optional[dict]:
    """Load and validate attestation file."""
    try:
        with open(fpath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as e:
        raise MalformedAttestationError(f"Failed to read attestation for '{processing_activity_id}': {e}")

    # Check required fields
    missing = _REQUIRED_ATTESTATION_FIELDS - frozenset(data.keys())
    if missing:
        raise MalformedAttestationError(
            f"Attestation for '{processing_activity_id}' missing required field(s): {sorted(missing)}"
        )

    # Verify processing_activity_id matches
    if data["processing_activity_id"] != processing_activity_id:
        return None  # wrong activity — not a match

    # Check expiry
    window_end = data.get("window_end")
    if window_end:
        try:
            import datetime
            end_dt = datetime.datetime.fromisoformat(window_end.replace("Z", "+00:00"))
            now_dt = datetime.datetime.fromisoformat(current_time.replace("Z", "+00:00"))
            if end_dt <= now_dt:
                return None  # expired
        except ValueError:
            pass  # if we can't parse, skip expiry check

    # Check art25_precondition_met
    if not data.get("art25_precondition_met", False):
        return None  # not valid for Art 25

    # Check instrument ID
    if data.get("instrument_id") != "gdpr-art35-v1":
        return None  # not a DPIA attestation

    return data