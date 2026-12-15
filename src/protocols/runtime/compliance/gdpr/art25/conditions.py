"""
GDPR Art 25 UnblockingConditions — WQ-UNI-368.

Defines:
  - art25_cp2_unblocked: DPIA + Art 5 preconditions for Cp2
  - art25_cp3_unblocked: DPIA + Art 5 + Cp2 preconditions for Cp3

Each is an ATTESTATION_EXISTS condition consumed by downstream gates.

Condition type: ATTESTATION_EXISTS
Parameters:
  - control_id: "art25_cp2_unblocked" | "art25_cp3_unblocked"
  - system_id: <processing_activity_id>

Regulatory basis:
  - GDPR Art 25 — data protection by design and by default
  - GDPR Art 25(3) — DPIA as hard precondition for design integration
  - GDPR Art 35 — DPIA completion gates Art 25 Cp2 and Cp3
"""

from __future__ import annotations

import json
import os
import uuid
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
# Required fields for Art 25 checkpoint attestation
# ---------------------------------------------------------------------------

_REQUIRED_ATTESTATION_FIELDS = frozenset({
    "attestation_id",
    "processing_activity_id",
    "checkpoint",
    "outcome",
    "control_id",
    "system_id",
    "art5_principles_integrated",
    "art35_dpia_precondition_met",
    "default_settings_verified",
    "technical_measures_verified",
    "organisational_measures_verified",
    "assessed_at",
    "window_end",
    "instrument_id",
})


# ---------------------------------------------------------------------------
# Art25Cp2UnblockedCondition
# ---------------------------------------------------------------------------

class Art25Cp2UnblockedCondition:
    """
    Factory for the art25_cp2_unblocked UnblockingCondition.

    This condition verifies that Art 25 Cp2 has been passed for the given
    processing_activity_id. It is satisfied when a valid attestation with
    outcome="passed" exists in the attestation store for Cp2.

    Usage:
      cond = Art25Cp2UnblockedCondition.build(system_id="pa-001")
      # Pass cond to ConditionEvaluator.evaluate(cond, context)
    """

    CONTROL_ID = "art25_cp2_unblocked"

    @classmethod
    def build(cls, system_id: str, condition_id: Optional[str] = None) -> UnblockingCondition:
        """
        Build an art25_cp2_unblocked UnblockingCondition.

        Parameters
        ----------
        system_id:
            The processing_activity_id to check Cp2 unblock status for.
        condition_id:
            Optional stable identifier. Defaults to a UUID-based string.

        Returns
        -------
        UnblockingCondition
            ATTESTATION_EXISTS condition for art25_cp2_unblocked.
        """
        if condition_id is None:
            condition_id = f"art25-cp2-unblocked-{uuid.uuid4().hex[:8]}"

        return UnblockingCondition(
            condition_id=condition_id,
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={
                "control_id": cls.CONTROL_ID,
                "system_id": system_id,
            },
            description=(
                f"Art 25 Cp2 (Feature Development) checkpoint must be passed for "
                f"processing activity '{system_id}'"
            ),
        )

    @classmethod
    def condition_type(cls) -> ConditionType:
        """Return the ConditionType for this condition."""
        return ConditionType.ATTESTATION_EXISTS


# ---------------------------------------------------------------------------
# Art25Cp3UnblockedCondition
# ---------------------------------------------------------------------------

class Art25Cp3UnblockedCondition:
    """
    Factory for the art25_cp3_unblocked UnblockingCondition.

    This condition verifies that Art 25 Cp3 has been passed for the given
    processing_activity_id. It is satisfied when a valid attestation with
    outcome="passed" exists in the attestation store for Cp3.

    Usage:
      cond = Art25Cp3UnblockedCondition.build(system_id="pa-001")
      # Pass cond to ConditionEvaluator.evaluate(cond, context)
    """

    CONTROL_ID = "art25_cp3_unblocked"

    @classmethod
    def build(cls, system_id: str, condition_id: Optional[str] = None) -> UnblockingCondition:
        """
        Build an art25_cp3_unblocked UnblockingCondition.

        Parameters
        ----------
        system_id:
            The processing_activity_id to check Cp3 unblock status for.
        condition_id:
            Optional stable identifier. Defaults to a UUID-based string.

        Returns
        -------
        UnblockingCondition
            ATTESTATION_EXISTS condition for art25_cp3_unblocked.
        """
        if condition_id is None:
            condition_id = f"art25-cp3-unblocked-{uuid.uuid4().hex[:8]}"

        return UnblockingCondition(
            condition_id=condition_id,
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={
                "control_id": cls.CONTROL_ID,
                "system_id": system_id,
            },
            description=(
                f"Art 25 Cp3 (Pre-Deployment Release) checkpoint must be passed for "
                f"processing activity '{system_id}'"
            ),
        )

    @classmethod
    def condition_type(cls) -> ConditionType:
        """Return the ConditionType for this condition."""
        return ConditionType.ATTESTATION_EXISTS


# ---------------------------------------------------------------------------
# Module-level factory functions (matching Art 35 / Art 22 pattern)
# ---------------------------------------------------------------------------

def art25_cp2_unblocked(processing_activity_id: str) -> UnblockingCondition:
    """Factory for art25_cp2_unblocked condition."""
    return Art25Cp2UnblockedCondition.build(system_id=processing_activity_id)


def art25_cp3_unblocked(processing_activity_id: str) -> UnblockingCondition:
    """Factory for art25_cp3_unblocked condition."""
    return Art25Cp3UnblockedCondition.build(system_id=processing_activity_id)


# ---------------------------------------------------------------------------
# Attestation retrieval
# ---------------------------------------------------------------------------

def get_art25_checkpoint_attestation(
    processing_activity_id: str,
    checkpoint: str,  # "Cp1" | "Cp2" | "Cp3"
    attestation_store_path: str,
    current_time: Optional[str] = None,
) -> Optional[dict]:
    """
    Retrieve and validate an Art 25 checkpoint attestation from the store.

    Returns None if:
      - File does not exist
      - Attestation is expired (window_end < current_time)
      - outcome is not "passed"
      - instrument_id is not "gdpr-art25-v1"

    Raises MalformedAttestationError if:
      - JSON is malformed
      - Required fields are missing

    Parameters
    ----------
    processing_activity_id: Processing activity identifier.
    checkpoint:             "Cp1" | "Cp2" | "Cp3"
    attestation_store_path: Path to attestation store directory.
    current_time:           ISO8601 string for expiry check. Defaults to now.

    Returns
    -------
    dict | None
        Attestation data dict, or None if not found/expired/invalid.
    """
    import datetime

    if current_time is None:
        current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()

    if not os.path.isdir(attestation_store_path):
        return None

    # Content-based scan: find any file with matching control_id + system_id
    # Pattern: attestation_art25_cp2_unblocked_{processing_activity_id}.json
    control_id_map = {
        "Cp1": "art25_cp1_unblocked",
        "Cp2": "art25_cp2_unblocked",
        "Cp3": "art25_cp3_unblocked",
    }
    control_id = control_id_map.get(checkpoint)
    if control_id is None:
        return None

    for fname in sorted(os.listdir(attestation_store_path)):
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(attestation_store_path, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue

        if data.get("control_id") != control_id:
            continue
        if data.get("system_id") != processing_activity_id:
            continue

        # Validate and return if valid and passed
        result = _load_and_validate(fpath, processing_activity_id, current_time)
        if result is not None:
            return result

    return None


def _load_and_validate(
    fpath: str,
    processing_activity_id: str,
    current_time: str,
) -> Optional[dict]:
    """Load and validate attestation file."""
    try:
        with open(fpath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as e:
        raise MalformedAttestationError(
            f"Failed to read Art 25 attestation for '{processing_activity_id}': {e}"
        )

    # Check required fields
    missing = _REQUIRED_ATTESTATION_FIELDS - frozenset(data.keys())
    if missing:
        raise MalformedAttestationError(
            f"Attestation for '{processing_activity_id}' missing required field(s): {sorted(missing)}"
        )

    # Verify processing_activity_id matches
    if data["processing_activity_id"] != processing_activity_id:
        return None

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
            pass  # skip expiry check if unparseable

    # Check outcome is passed
    outcome = data.get("outcome", "").lower()
    if outcome != "passed":
        return None  # not passed

    # Check instrument ID
    if data.get("instrument_id") != "gdpr-art25-v1":
        return None

    return data
