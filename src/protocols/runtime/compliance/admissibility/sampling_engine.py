"""WQ-SEC-008 -- Arbiter cross-check sampling-rate enforcement engine.

Determines, per incoming request, whether a real arbiter cross-check fires
(based on configurable sampling rate) or a cached/trusted path is used.

Smoke-skeleton phase: minimum viable logic. Configurable rate with default 1.0
(always sample in dev). Does not implement rate smoothing, adaptive sampling, or
probation-triggered rate changes (those are WQ-SEC-012).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

SAMPLING_RATE_DEFAULT: float = 1.0


@dataclass(frozen=True)
class RateDecision:
    """The sampling engine's decision for a single request.

    check_now:
        True  -- fire a real arbiter cross-check (sample).
        False -- use a cached or default-trust path (cache).
    sample_rate:
        The engine-level sampling rate that produced this decision
        (stored so the caller can propagate it to observability surfaces).
    """

    check_now: bool
    sample_rate: float
    reason: str | None = None


class SamplingEngine:
    """Deterministic sampling-rate enforcement engine.

    Accepts a configurable ``sample_rate`` (0.0–1.0, default 1.0) and
    produces a per-request ``RateDecision`` whose ``check_now`` flag
    gates whether a real arbiter cross-check fires.

    ``system_id`` is accepted for future per-system rate overrides
    (WQ-SEC-012) but is unused in the smoke skeleton.
    """

    def __init__(self, sample_rate: float = SAMPLING_RATE_DEFAULT) -> None:
        if not 0.0 <= sample_rate <= 1.0:
            raise ValueError(f"sample_rate must be 0.0-1.0, got {sample_rate}")
        self._sample_rate = sample_rate
        self._overrides: dict[str, float] = {}

    def add_override(self, system_id: str, rate: float) -> None:
        """Register a per-system sampling rate override.

        Raises ValueError if rate is outside 0.0-1.0.
        Overwrites any existing override for the same system_id.
        """
        if not 0.0 <= rate <= 1.0:
            raise ValueError(f"sample_rate must be 0.0-1.0, got {rate}")
        self._overrides[system_id] = rate

    def remove_override(self, system_id: str) -> None:
        """Remove a per-system override, reverting to the base rate.

        No-op if system_id is not in the override dict.
        """
        self._overrides.pop(system_id, None)

    def decide(self, system_id: str) -> RateDecision:
        """Return a ``RateDecision`` for the supplied calling system.

        * Consults per-system overrides before the base sampling rate.
        * Override wins unconditionally when present.
        * rate >= 1.0  -> always ``check_now=True``
        * rate <= 0.0  -> always ``check_now=False``
        * otherwise    -> random draw against the effective rate
        """
        override_rate = self._overrides.get(system_id)
        if override_rate is not None:
            rate = override_rate
            reason = f"override:{system_id}"
        else:
            rate = self._sample_rate
            reason = "base_rate"

        if rate >= 1.0:
            return RateDecision(check_now=True, sample_rate=rate, reason=reason)
        if rate <= 0.0:
            return RateDecision(check_now=False, sample_rate=rate, reason=reason)
        check_now = random.random() < rate
        return RateDecision(check_now=check_now, sample_rate=rate, reason=reason)
