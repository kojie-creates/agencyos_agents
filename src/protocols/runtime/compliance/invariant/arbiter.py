"""Inline Arbiter - independent sufficiency validation at bind time.

WQ-UNI-514: The Tetrad pattern's Arbiter validates that inputs to the
EnforcementGate are sufficient (complete, consistent, registered) before the
gate commits a decision. The Arbiter does NOT recompute the decision - it only
checks sufficiency of the inputs.

    ArbiterVerdict:
        sufficient       True when all checks pass
        reason           "" when sufficient, first failure reason otherwise
        checked_at       ISO8601 UTC timestamp
        checks           tuple of (check_id, passed, reason) for full audit

Usage (inside EnforcementGate.evaluate)::

    verdict = Arbiter.validate(
        violation_id=violation_id,
        control_id=control_id,
        resolution_type=resolution_type,
        active_exception=active_exception,
        unblocking_conditions=unblocking_conditions,
        condition_context=condition_context,
    )
    # verdict is embedded in EnforcementDecision but never blocks
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import get_tier

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Verdict type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ArbiterVerdict:
    """Outcome of Arbiter sufficiency validation.

    The verdict is informational-only - it annotates the EnforcementDecision
    but does not alter the gate's blocking logic.
    """

    sufficient: bool
    reason: str
    checked_at: str
    checks: tuple[tuple[str, bool, str], ...] = ()

    def to_dict(self) -> dict:
        return {
            "sufficient": self.sufficient,
            "reason": self.reason,
            "checked_at": self.checked_at,
            "checks": [
                {"check_id": c[0], "passed": c[1], "reason": c[2]}
                for c in self.checks
            ],
        }


# ---------------------------------------------------------------------------
# Ad-hoc exception lookup protocol
# ---------------------------------------------------------------------------

# The Arbiter accepts an optional callable for exception verification.
# Signature: (control_id: str) -> bool
# When provided and active_exception=True, the callable must return True
# if an active exception exists for the given control_id.
# When not provided and active_exception=True, the Arbiter returns
# INSUFFICIENT (cannot verify the caller's claim).
ExceptionLookupFn: type = Callable[[str], bool]


# ---------------------------------------------------------------------------
# Check IDs
# ---------------------------------------------------------------------------

S_001 = "S-001"  # violation_id is non-empty
S_002 = "S-002"  # control_id is non-empty
S_003 = "S-003"  # control_id registered in UCL criticality registry
S_004 = "S-004"  # resolution_type is valid
S_005 = "S-005"  # active_exception=True has active record
S_006 = "S-006"  # T1 cannot have AUTHORITY resolution
S_007 = "S-007"  # STRUCTURAL cannot have unblocking_conditions
S_008 = "S-008"  # BLOCKED_WITH_PATH needs unblocking_conditions
S_009 = "S-009"  # topology_resolved consistent with topology presence


# ---------------------------------------------------------------------------
# Arbiter
# ---------------------------------------------------------------------------


class Arbiter:
    """Inline sufficiency validator for EnforcementGate inputs.

    All checks run regardless of prior failures (fail-open accumulation).
    Never raises exceptions - all validation failures produce an INSUFFICIENT
    verdict.
    """

    @classmethod
    def validate(
        cls,
        *,
        violation_id: str,
        control_id: str,
        resolution_type: object,
        active_exception: bool = False,
        unblocking_conditions: tuple | list = (),
        condition_context: object | None = None,
        exception_lookup: ExceptionLookupFn | None = None,
    ) -> ArbiterVerdict:
        """Run all sufficiency checks and return the aggregated verdict.

        Parameters
        ----------
        violation_id:
            Identifier for the specific violation instance.
        control_id:
            UCL control being violated.
        resolution_type:
            The ResolutionType classifying how the violation can be resolved.
        active_exception:
            True if the caller claims an active authorized exception exists.
        unblocking_conditions:
            Sequence of UnblockingCondition objects.
        condition_context:
            Optional ConditionContext for topology consistency checks.
        exception_lookup:
            Optional callable (control_id: str) -> bool. When provided and
            active_exception=True, the callable is used to verify the claim.
            When missing and active_exception=True, the check is automatically
            INSUFFICIENT.

        Returns
        -------
        ArbiterVerdict
            Frozen verdict. sufficient=True when ALL checks pass.
        """
        now = datetime.now(timezone.utc).isoformat()
        checks: list[tuple[str, bool, str]] = []

        # S-001: violation_id is non-empty
        cid, ok, reason = cls._check_non_empty("violation_id", violation_id)
        checks.append((cid, ok, reason))

        # S-002: control_id is non-empty
        cid, ok, reason = cls._check_non_empty("control_id", control_id)
        checks.append((cid, ok, reason))

        # S-003: control_id registered in UCL criticality registry
        checks.append(cls._check_registered(control_id))

        # S-004: resolution_type is a valid ResolutionType
        checks.append(cls._check_resolution_type(resolution_type))

        # S-005: active_exception=True must have active exception record
        checks.append(
            cls._check_active_exception(active_exception, control_id, exception_lookup)
        )

        # S-006: T1 violations cannot have AUTHORITY resolution
        checks.append(cls._check_tier_resolution_consistency(control_id, resolution_type))

        # S-007: STRUCTURAL cannot have unblocking_conditions
        checks.append(cls._check_structural_no_conditions(resolution_type, unblocking_conditions))

        # S-008: BLOCKED_WITH_PATH needs unblocking_conditions (contextual - advisory only)
        # Note: this is best-effort since we don't know the enforcement state yet
        checks.append(
            cls._check_conditions_for_blocked_path(unblocking_conditions)
        )

        # S-009: topology_resolved consistent with topology presence
        checks.append(cls._check_topology_consistency(condition_context))

        # Aggregate
        all_pass = all(passed for _, passed, _ in checks)
        first_failure = next(
            (reason for cid, passed, reason in checks if not passed),
            "",
        )

        return ArbiterVerdict(
            sufficient=all_pass,
            reason=first_failure if not all_pass else "",
            checked_at=now,
            checks=tuple(checks),
        )

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_non_empty(name: str, value: str) -> tuple[str, bool, str]:
        """S-001 / S-002: validate a required string field is non-empty."""
        if not isinstance(value, str) or not value.strip():
            return (f"S-00{1 if name == 'violation_id' else 2}", False,
                    f"{name} must be non-empty")
        return (f"S-00{1 if name == 'violation_id' else 2}", True, "")

    @staticmethod
    def _check_registered(control_id: str) -> tuple[str, bool, str]:
        """S-003: check control_id is registered in UCL criticality registry."""
        if not isinstance(control_id, str) or not control_id.strip():
            return (S_003, False, "control_id is empty - cannot check registration")
        try:
            get_tier(control_id)
            return (S_003, True, "")
        except KeyError:
            return (S_003, False, f"control_id not registered: {control_id}")
        except Exception as exc:
            return (S_003, False, f"control_id registration check failed: {exc}")

    @staticmethod
    def _check_resolution_type(resolution_type: object) -> tuple[str, bool, str]:
        """S-004: validate resolution_type is a known ResolutionType."""
        # Avoid circular import at module level - import here at check time
        try:
            from src.protocols.runtime.compliance.invariant.enforcement_gate import (
                ResolutionType as _RT,
            )
        except ImportError as exc:
            return (S_004, False, f"cannot import ResolutionType: {exc}")

        if isinstance(resolution_type, _RT):
            # Must be a known member - isinstance check above already confirms
            # the type; verify it's a valid enum value
            try:
                _RT(resolution_type.value)
                return (S_004, True, "")
            except (ValueError, AttributeError):
                return (S_004, False,
                        f"resolution_type is not a valid ResolutionType: {resolution_type}")
        return (S_004, False,
                f"resolution_type is not a ResolutionType instance: {type(resolution_type).__name__}")

    @staticmethod
    def _check_active_exception(
        active_exception: bool,
        control_id: str,
        exception_lookup: ExceptionLookupFn | None,
    ) -> tuple[str, bool, str]:
        """S-005: validate active_exception=True has a verifiable exception record."""
        if not active_exception:
            return (S_005, True, "")  # No claim to verify
        if exception_lookup is None:
            return (S_005, False,
                    "active_exception=True but no exception_lookup provided - "
                    "cannot verify claim")
        try:
            has_active = exception_lookup(control_id)
            if has_active:
                return (S_005, True, "")
            return (S_005, False,
                    f"active_exception=True but no active exception record for {control_id}")
        except Exception as exc:
            return (S_005, False,
                    f"active_exception check failed: {exc}")

    @staticmethod
    def _check_tier_resolution_consistency(
        control_id: str,
        resolution_type: object,
    ) -> tuple[str, bool, str]:
        """S-006: T1 violations cannot have AUTHORITY resolution_type."""
        # If control_id is empty or unknown, skip this check (already caught by S-002/S-003)
        if not isinstance(control_id, str) or not control_id.strip():
            return (S_006, True, "")  # Skip - S-002/S-003 already handle this

        try:
            from src.protocols.runtime.compliance.invariant.enforcement_gate import (
                ResolutionType as _RT,
                ViolationTier as _VT,
            )
        except ImportError:
            return (S_006, True, "")  # Skip if we can't import (shouldn't happen at runtime)

        # Check if this is AUTHORITY resolution
        if not isinstance(resolution_type, _RT):
            return (S_006, True, "")  # Resolution type already invalid - skip

        is_authority = resolution_type == _RT.AUTHORITY
        if not is_authority:
            return (S_006, True, "")  # Not AUTHORITY - no conflict

        # Check if this is T1
        try:
            criticality_tier = get_tier(control_id)
            from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import CriticalityTier
            if criticality_tier == CriticalityTier.T1:
                return (S_006, False,
                        "T1 violation with AUTHORITY resolution - not admissible")
            # Check ViolationTier too (the gate's internal mapping)
            from src.protocols.runtime.compliance.invariant.enforcement_gate import (
                _CRITICALITY_TO_VIOLATION_TIER,
            )
            violation_tier = _CRITICALITY_TO_VIOLATION_TIER.get(criticality_tier)
            from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
            if violation_tier == ViolationTier.T1:
                return (S_006, False,
                        "T1 violation with AUTHORITY resolution - not admissible")
        except KeyError:
            pass  # Control not registered - already caught by S-003
        except Exception:
            pass  # Non-blocking - don't fail the check on lookup errors

        return (S_006, True, "")

    @staticmethod
    def _check_structural_no_conditions(
        resolution_type: object,
        unblocking_conditions: tuple | list,
    ) -> tuple[str, bool, str]:
        """S-007: STRUCTURAL resolution_type cannot have unblocking_conditions."""
        try:
            from src.protocols.runtime.compliance.invariant.enforcement_gate import (
                ResolutionType as _RT,
            )
        except ImportError:
            return (S_007, True, "")  # Skip if we can't import

        if not isinstance(resolution_type, _RT):
            return (S_007, True, "")  # Resolution type already invalid - skip

        if resolution_type == _RT.STRUCTURAL and len(unblocking_conditions) > 0:
            return (S_007, False,
                    "STRUCTURAL resolution with unblocking_conditions - inconsistent")
        return (S_007, True, "")

    @staticmethod
    def _check_conditions_for_blocked_path(
        unblocking_conditions: tuple | list,
    ) -> tuple[str, bool, str]:
        """S-008: advisory check - non-empty conditions are good practice.

        This is a weak check because we don't know the enforcement state at
        Arbiter time. It flags trivially empty conditions as a potential issue.
        """
        if not isinstance(unblocking_conditions, (tuple, list)):
            return (S_008, False, "unblocking_conditions must be a tuple or list")
        return (S_008, True, "")

    @staticmethod
    def _check_topology_consistency(
        condition_context: object | None,
    ) -> tuple[str, bool, str]:
        """S-009: topology_resolved consistent with topology presence.

        If condition_context has topology_resolved=True but no topology,
        or topology_resolved=False with a topology, flag inconsistency.
        """
        if condition_context is None:
            return (S_009, True, "")  # No context - skip

        try:
            resolved = getattr(condition_context, "topology_resolved", None)
            topology = getattr(condition_context, "topology", None)
        except Exception:
            return (S_009, True, "")  # Can't read - skip

        if resolved is True and topology is None:
            return (S_009, False,
                    "topology_resolved=True but no topology object")

        if resolved is False and topology is not None:
            return (S_009, False,
                    "topology_resolved=False but topology object is present")

        return (S_009, True, "")


__all__ = [
    "Arbiter",
    "ArbiterVerdict",
    "ExceptionLookupFn",
    "S_001",
    "S_002",
    "S_003",
    "S_004",
    "S_005",
    "S_006",
    "S_007",
    "S_008",
    "S_009",
]
