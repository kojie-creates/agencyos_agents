"""
Temporal Validator — WQ-UNI-008
================================
Enforces ISO 8601 temporal validity bounds on NormalizedControl verdicts.

Design constraints:
- valid_from is REQUIRED. Missing valid_from → failure ("unverifiable").
- valid_until is OPTIONAL. If absent, the verdict is considered unbounded
  and is classified as "unverifiable" (open-ended verdicts cannot be trusted).
- Stale verdicts (valid_until in the past) → "unverifiable".
- All outputs deterministic — no inferred states.
- Clock reference: datetime.now(timezone.utc) at validation time.

Temporal states produced:
  (True, reason):  Verdict is within temporal validity window.
  (False, reason): Verdict is stale, unbounded, or missing start time.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from .framework_bridge import NormalizedControl


class TemporalValidator:
    """
    Enforces ISO 8601 temporal validity bounds on NormalizedControl objects.

    A NormalizedControl is temporally valid if:
      1. valid_from is present and parseable.
      2. valid_until is present and parseable (unbounded → unverifiable).
      3. The evaluation time is within [valid_from, valid_until].

    Usage::

        validator = TemporalValidator()
        is_valid, reason = validator.validate(normalized_control)
    """

    def validate(
        self,
        control: NormalizedControl,
        evaluated_at: Optional[datetime] = None,
    ) -> Tuple[bool, str]:
        """
        Validate temporal bounds for a NormalizedControl.

        Parameters
        ----------
        control:
            The NormalizedControl to validate.
        evaluated_at:
            Reference datetime (defaults to datetime.now(timezone.utc)).

        Returns
        -------
        Tuple[bool, str]
            (True, reason) if the control is within valid temporal bounds.
            (False, reason) if the control is stale, unbounded, or missing valid_from.
        """
        if evaluated_at is None:
            evaluated_at = datetime.now(timezone.utc)

        # Requirement 1: valid_from must be present.
        if not control.valid_from:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"is missing valid_from — cannot establish temporal validity start. "
                    f"Verdict classified as unverifiable."
                ),
            )

        valid_from_dt = self._parse_iso(control.valid_from)
        if valid_from_dt is None:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"has unparseable valid_from='{control.valid_from}'. "
                    f"Verdict classified as unverifiable."
                ),
            )

        # Requirement 2: valid_until must be present (unbounded → unverifiable).
        if not control.valid_until:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"has no valid_until — open-ended verdicts are unverifiable. "
                    f"A bounded validity window is required."
                ),
            )

        valid_until_dt = self._parse_iso(control.valid_until)
        if valid_until_dt is None:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"has unparseable valid_until='{control.valid_until}'. "
                    f"Verdict classified as unverifiable."
                ),
            )

        # Ensure timezone-aware comparisons.
        if valid_from_dt.tzinfo is None:
            valid_from_dt = valid_from_dt.replace(tzinfo=timezone.utc)
        if valid_until_dt.tzinfo is None:
            valid_until_dt = valid_until_dt.replace(tzinfo=timezone.utc)

        # Requirement 3: evaluated_at must be within [valid_from, valid_until].
        if evaluated_at < valid_from_dt:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"is not yet valid: evaluated_at={evaluated_at.isoformat()} "
                    f"is before valid_from={control.valid_from}."
                ),
            )

        if evaluated_at > valid_until_dt:
            return (
                False,
                (
                    f"Control '{control.control_id}' (framework='{control.framework}') "
                    f"validity window has expired: evaluated_at={evaluated_at.isoformat()} "
                    f"is after valid_until={control.valid_until}. "
                    f"Stale verdict classified as unverifiable."
                ),
            )

        return (
            True,
            (
                f"Control '{control.control_id}' (framework='{control.framework}') "
                f"is within valid temporal bounds [{control.valid_from}, {control.valid_until}]."
            ),
        )

    @staticmethod
    def _parse_iso(dt_str: str) -> Optional[datetime]:
        """Parse an ISO 8601 datetime string, returning None on failure."""
        try:
            return datetime.fromisoformat(dt_str)
        except (ValueError, TypeError):
            return None
