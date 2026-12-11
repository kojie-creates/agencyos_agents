"""
runtime/quota/ — WQ-346: Atomic Quota Enforcement.

Provides atomic, concurrency-safe quota enforcement for workflow submissions.
Quotas cannot be exceeded via race conditions: all check-and-increment
operations are performed inside a LockRegistry lock for the org/resource scope.

Public API:
    QuotaConfig      -- immutable quota configuration (resource_type, limit, period_label)
    QuotaDecision    -- immutable decision artifact produced by QuotaEnforcer.check()
    QuotaExceededError -- raised when a submission would exceed the configured limit
    QuotaEnforcer    -- atomic check-and-increment enforcer (one per resource_type)
    QuotaStore       -- per-org counter store (singleton; used by QuotaEnforcer)

Typical usage (workflow submission path)::

    from src.protocols.runtime.quota import QuotaEnforcer, QuotaConfig, QuotaExceededError

    _enforcer = QuotaEnforcer(
        config=QuotaConfig(
            resource_type="workflow_submission",
            limit=500,
            period_label="monthly",
        )
    )

    def submit_workflow(org_id: str, payload: dict) -> None:
        _enforcer.check(org_id)   # raises QuotaExceededError if over limit
        _do_submit(payload)
"""
from src.protocols.runtime.quota.schema import QuotaConfig, QuotaDecision, QuotaExceededError
from src.protocols.runtime.quota.store import QuotaStore
from src.protocols.runtime.quota.enforcer import QuotaEnforcer

__all__ = [
    "QuotaConfig",
    "QuotaDecision",
    "QuotaExceededError",
    "QuotaStore",
    "QuotaEnforcer",
]
