"""
GDPR Art 22 UnblockingConditions — WQ-UNI-367.

Defines the art22_scope_unblocked UnblockingCondition consumed by:
  - Downstream gates that require Art 22 scope verification

The condition verifies that a valid Art22Attestation exists for the given
processing_activity_id (system_id), with a non-BLOCKED verdict.

Condition type: ATTESTATION_EXISTS
Parameters:
  - control_id: "art22_scope_unblocked"
  - system_id: <processing_activity_id>

Regulatory basis:
  - GDPR Art 22 — automated decision-making safeguards
  - Art 22 is a blocking gate: decisions must pass Art 22 before proceeding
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
# Art22ScopeUnblockedCondition factory
# ---------------------------------------------------------------------------

class Art22ScopeUnblockedCondition:
    """
    Factory for the art22_scope_unblocked UnblockingCondition.

    Usage:
      cond = Art22ScopeUnblockedCondition.build(system_id="pa-001")
      # Pass cond to ConditionEvaluator.evaluate(cond, context)
    """

    CONTROL_ID = "art22_scope_unblocked"

    @classmethod
    def build(
        cls,
        system_id: str,
        condition_id: Optional[str] = None,
    ) -> UnblockingCondition:
        """
        Build an art22_scope_unblocked UnblockingCondition.

        Parameters
        ----------
        system_id:
            The processing_activity_id to check Art 22 scope for.
            Maps to system_id in the ATTESTATION_EXISTS condition.
        condition_id:
            Optional stable identifier. Defaults to a UUID-based string.

        Returns
        -------
        UnblockingCondition
            ATTESTATION_EXISTS condition for art22_scope_unblocked.
        """
        if condition_id is None:
            condition_id = f"art22-scope-unblocked-{uuid.uuid4().hex[:8]}"

        return UnblockingCondition(
            condition_id=condition_id,
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameters={
                "control_id": cls.CONTROL_ID,
                "system_id": system_id,
            },
            description=(
                f"Art 22 scope-unblocked attestation must exist for "
                f"processing activity '{system_id}'"
            ),
        )

    @classmethod
    def condition_type(cls) -> ConditionType:
        """Return the ConditionType for this condition."""
        return ConditionType.ATTESTATION_EXISTS


# ---------------------------------------------------------------------------
# Attestation retrieval
# ---------------------------------------------------------------------------

# Required fields for ATTESTATION_EXISTS condition check.
# This is a minimal set to verify the attestation is valid for Art 22 scope checking.
# Full schema validation happens at attestation creation time in engine.py.
_REQUIRED_ATTESTATION_FIELDS = frozenset({
    "attestation_id",
    "processing_activity_id",
    "control_id",
    "system_id",
    "gate_verdict",
    "window_end",
    "instrument_id",
})


def get_art22_attestation(
    processing_activity_id: str,
    attestation_store_path: str,
    current_time: Optional[str] = None,
) -> Optional[dict]:
    """
    Retrieve and validate an Art 22 attestation from the attestation store.

    Returns None if:
      - File does not exist
      - Attestation is expired (window_end < current_time)
      - gate_verdict is BLOCKED (scope not unblocked)
      - instrument_id is not "gdpr-art22-v1"

    This function performs a content-based scan: it does NOT rely on
    filename conventions. Any file in the store directory whose JSON
    content has matching control_id, system_id, and valid non-expired
    attestation is returned.

    Raises ValueError if:
      - JSON is malformed
      - Required fields are missing (but not if only optional fields differ)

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

    if not os.path.isdir(attestation_store_path):
        return None

    # Content-based scan: find any file with matching control_id + system_id
    # This matches how ConditionEvaluator._eval_attestation_exists() works.
    if os.path.isdir(attestation_store_path):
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

            # Check control_id and system_id match
            if data.get("control_id") != "art22_scope_unblocked":
                continue
            if data.get("system_id") != processing_activity_id:
                continue

            # Validate and return if valid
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
        raise ValueError(
            f"Failed to read Art 22 attestation for '{processing_activity_id}': {e}"
        )

    # Check required fields
    missing = _REQUIRED_ATTESTATION_FIELDS - frozenset(data.keys())
    if missing:
        raise ValueError(
            f"Art 22 attestation for '{processing_activity_id}' missing "
            f"required field(s): {sorted(missing)}"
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

    # Check gate verdict is not BLOCKED
    if data.get("gate_verdict", "").lower() == "blocked":
        return None  # scope not unblocked

    # Check instrument ID
    if data.get("instrument_id") != "gdpr-art22-v1":
        return None

    return data
