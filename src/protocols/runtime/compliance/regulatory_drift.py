"""
Regulatory Drift Detection & Revalidation — WQ-312.

Detects stale compliance assertions (framework/policy mappings whose
expiration date has passed or was never set) and provides a revalidation
workflow to stamp a new expiry on a framework record.

A framework is considered stale when:
  - expires_at is None (no expiry was ever set), OR
  - expires_at < now (expiry has passed)

Revalidation stamps last_validated_at and advances expires_at by a
caller-supplied TTL (default: 365 days).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from .regulatory_framework import RegulatoryFramework, RegulatoryFrameworkStore


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StaleFramework:
    """A framework that has expired or never had an expiry set."""
    framework_id: str
    name: str
    version: str
    expires_at: Optional[str]       # None if never set
    last_validated_at: Optional[str]
    reason: str                     # "never_set" | "expired"
    # WQ-328: dispute linkage
    dispute_id: Optional[str] = None
    revalidation_triggered_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------


def get_stale_frameworks(
    store: RegulatoryFrameworkStore,
    now: Optional[datetime] = None,
) -> list[StaleFramework]:
    """
    Return all frameworks that are stale as of *now*.

    A framework is stale if:
      - expires_at is None (no expiry set), or
      - expires_at < now (ISO8601 date comparison as string is reliable for
        YYYY-MM-DD format; we parse to be safe).

    Args:
        store: RegulatoryFrameworkStore to inspect.
        now:   Reference datetime (UTC). Defaults to datetime.now(UTC).

    Returns:
        List of StaleFramework entries, sorted by framework_id.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    now_date = now.date()
    stale: list[StaleFramework] = []

    for fid, raw in store._current.items():
        expires_at_str: Optional[str] = raw.get("expires_at")
        last_validated_at: Optional[str] = raw.get("last_validated_at")

        if expires_at_str is None:
            reason = "never_set"
        else:
            try:
                exp_date = datetime.fromisoformat(expires_at_str[:10]).date()
            except ValueError:
                reason = "never_set"
            else:
                if exp_date < now_date:
                    reason = "expired"
                else:
                    continue  # not stale

        stale.append(
            StaleFramework(
                framework_id=fid,
                name=raw.get("name", ""),
                version=raw.get("version", ""),
                expires_at=expires_at_str,
                last_validated_at=last_validated_at,
                reason=reason,
                # WQ-328: dispute linkage
                dispute_id=raw.get("dispute_id"),
                revalidation_triggered_at=raw.get("revalidation_triggered_at"),
            )
        )

    return sorted(stale, key=lambda s: s.framework_id)


def trigger_revalidation(
    store: RegulatoryFrameworkStore,
    framework_id: str,
    validated_at: Optional[str] = None,
    ttl_days: int = 365,
    dispute_id: Optional[str] = None,
) -> RegulatoryFramework:
    """
    Mark a framework as revalidated and advance its expiry.

    Stamps last_validated_at = validated_at (defaults to now) and sets
    expires_at = validated_at + ttl_days.  Persists via store.ingest().

    Args:
        store:        RegulatoryFrameworkStore owning the record.
        framework_id: ID of the framework to revalidate.
        validated_at: ISO8601 datetime string for validation timestamp.
                      Defaults to datetime.now(UTC).
        ttl_days:     Number of days before the new expiry. Default 365.
        dispute_id:   WQ-328 — Optional dispute ID linking this revalidation to an
                      InterpretationDispute that triggered it.

    Returns:
        Updated RegulatoryFramework record.

    Raises:
        KeyError: if framework_id is not found in the store.
    """
    current = store.get_current(framework_id)
    if current is None:
        raise KeyError(f"framework_id not found: {framework_id!r}")

    if validated_at is None:
        validated_at = datetime.now(timezone.utc).isoformat()

    # Compute expiry from validated_at date component
    base_date = datetime.fromisoformat(validated_at[:10]).date()
    new_expires_at = (base_date + timedelta(days=ttl_days)).isoformat()

    updated = RegulatoryFramework(
        framework_id=current.framework_id,
        name=current.name,
        version=current.version,
        effective_date=current.effective_date,
        ingested_at=current.ingested_at,
        source_url=current.source_url,
        expires_at=new_expires_at,
        last_validated_at=validated_at,
        # WQ-328: dispute linkage
        dispute_id=dispute_id if dispute_id is not None else current.dispute_id,
        revalidation_triggered_at=validated_at,
    )
    store.ingest(updated)
    return updated
