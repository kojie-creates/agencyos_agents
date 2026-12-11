"""
CapEnforcer -- WQ-UNI-3178 (Item 4)
====================================
Runtime FTE/GBP system cap enforcement for OBEXGATE admission gate.

Wired into AdmissionPipeline as a sub-check of Gate 4 (tier check).
After the existing tier level check passes, CapEnforcer queries the
persisted metering_counts for the current tenant and period, compares
against TierMapper.system_cap(), and rejects with a typed
governance_scope_exceeded violation if the cap is hit.

Design:
  - CapEnforcer is injected as a dependency to AdmissionPipeline.
  - It uses MeteringStore (PG-backed) for count queries and
    TierMapper for system_cap lookups.
  - Returns None when within limits, or AdmissionPipelineResult when
    the cap is exceeded.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.protocols.runtime.metering.store import MeteringStore
    from src.protocols.runtime.billing.tier_mapper import TierMapper
    from src.protocols.runtime.admissibility.admission_pipeline import AdmissionPipelineResult


class CapEnforcer:
    """
    Runtime system cap enforcement for admission gate.

    Checks persisted metering counts against tier-defined system caps.
    Regulated tier (uncapped) always passes.
    """

    def __init__(
        self,
        metering_store: MeteringStore,
        tier_mapper: TierMapper,
    ) -> None:
        """
        Parameters
        ----------
        metering_store:
            MeteringStore instance for querying persisted counts.
        tier_mapper:
            TierMapper instance for system cap lookups.
        """
        self._store = metering_store
        self._tier_mapper = tier_mapper

    def check(
        self,
        tenant_id: str,
        tier_name: str,
        period_start: str,
    ) -> Optional["AdmissionPipelineResult"]:
        """
        Check whether the tenant has exceeded its tier's system cap.

        Parameters
        ----------
        tenant_id:
            Tenant identity.
        tier_name:
            Pricing tier name (e.g. "Starter", "Growth", "Regulated").
        period_start:
            ISO8601 UTC billing period start.

        Returns
        -------
        AdmissionPipelineResult or None
            None if within limits (pass).
            AdmissionPipelineResult(admitted=False, ...) if cap exceeded.
        """
        # Look up system cap for this tier
        try:
            cap = self._tier_mapper.system_cap(tier_name)
        except ValueError:
            # Unknown tier -- fail closed
            from src.protocols.runtime.admissibility.admission_pipeline import AdmissionPipelineResult
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason=f"governance_scope_exceeded: unknown tier {tier_name!r}",
                gate_failed=4,
            )

        # None means uncapped (Regulated tier)
        if cap is None:
            return None

        # Query current total count for this tenant/period
        try:
            current_total = self._store.get_period_total(
                tenant_id=tenant_id,
                period_start=period_start,
            )
        except Exception:
            # Store failure -- fail closed
            from src.protocols.runtime.admissibility.admission_pipeline import AdmissionPipelineResult
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason="governance_scope_exceeded: metering store unavailable",
                gate_failed=4,
            )

        # Compare against cap
        if current_total >= cap:
            from src.protocols.runtime.admissibility.admission_pipeline import AdmissionPipelineResult
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason=(
                    f"governance_scope_exceeded: "
                    f"current total {current_total} meets/exceeds "
                    f"tier cap of {cap}"
                ),
                gate_failed=4,
            )

        return None
