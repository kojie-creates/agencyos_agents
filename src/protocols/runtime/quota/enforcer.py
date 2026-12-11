"""
runtime/quota/enforcer.py — WQ-346.

QuotaEnforcer: atomic check-and-increment over QuotaStore.

Responsibilities:
  - Accept a QuotaConfig and a QuotaStore at construction.
  - Expose check(org_id) as the single admission gate for workflow submissions.
  - Return a QuotaDecision on success.
  - Raise QuotaExceededError on rejection (over-limit or unlimited bypass).
  - Log every decision via the standard decision artifact pattern.

Design:
  - The enforcer is stateless beyond its config and store references.  It can
    be instantiated once per resource_type and shared across threads.
  - All atomicity guarantees are delegated to QuotaStore.increment_if_under(),
    which holds the per-(org, resource) LockRegistry lock for the entire
    check-and-increment operation.  There is no window between checking and
    incrementing outside the lock.
  - Standard library only.
"""
from __future__ import annotations

from src.protocols.runtime.quota.schema import QuotaConfig, QuotaDecision, QuotaExceededError
from src.protocols.runtime.quota.store import QuotaStore, _QuotaAtLimitSignal


class QuotaEnforcer:
    """
    Atomic quota enforcer for a single resource_type dimension.

    Usage::

        from src.protocols.runtime.quota import QuotaEnforcer, QuotaConfig, QuotaExceededError

        enforcer = QuotaEnforcer(
            config=QuotaConfig(
                resource_type="workflow_submission",
                limit=100,
                period_label="daily",
            )
        )

        try:
            decision = enforcer.check(org_id="org-abc")
            # admission granted — proceed with submission
        except QuotaExceededError as exc:
            # reject submission — quota exhausted
            return http_429(exc.decision)

    Constructor args:
        config -- QuotaConfig describing the resource and limit.
        store  -- QuotaStore instance (defaults to the module-level singleton).
    """

    def __init__(
        self,
        config: QuotaConfig,
        store: QuotaStore | None = None,
    ) -> None:
        self._config = config
        self._store = store if store is not None else QuotaStore()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check(self, org_id: str) -> QuotaDecision:
        """
        Atomically check and, if allowed, increment the quota counter for org_id.

        This is the single admission gate for the workflow submission path.
        The check-and-increment happens inside a LockRegistry lock, preventing
        any concurrent submission from bypassing the quota via a race condition.

        Args:
            org_id: Organisation submitting the workflow.

        Returns:
            QuotaDecision with allowed=True and the new counter value.

        Raises:
            QuotaExceededError: When the current counter is at or over the
                                configured limit.  The decision artifact is
                                attached to the exception.
        """
        resource_type = self._config.resource_type
        limit = self._config.limit

        try:
            new_count = self._store.increment_if_under(
                org_id=org_id,
                resource_type=resource_type,
                limit=limit,
            )
        except _QuotaAtLimitSignal as sig:
            current = sig.current
            decision = QuotaDecision(
                org_id=org_id,
                resource_type=resource_type,
                allowed=False,
                current=current,
                limit=limit,
                reason=(
                    f"quota exhausted for org '{org_id}' on "
                    f"'{resource_type}': {current}/{limit} "
                    f"({self._config.period_label})"
                ),
            )
            raise QuotaExceededError(decision) from sig

        decision = QuotaDecision(
            org_id=org_id,
            resource_type=resource_type,
            allowed=True,
            current=new_count,
            limit=limit,
            reason=(
                f"quota allowed for org '{org_id}' on "
                f"'{resource_type}': {new_count}/{limit} "
                f"({self._config.period_label})"
            ),
        )
        return decision

    def current_count(self, org_id: str) -> int:
        """
        Return the current counter value for org_id (inspection only).

        Do NOT use this to gate submissions — use check() instead.
        """
        return self._store.get(org_id=org_id, resource_type=self._config.resource_type)
