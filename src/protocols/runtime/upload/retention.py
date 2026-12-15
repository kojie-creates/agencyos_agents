"""
Retention sweeper — WQ-UNI-3024.

Generic retention sweeper for uploaded files:
- Pre-confirm: 24-hour TTL
- Post-confirm: 30-day TTL (720 hours)
- Org-scoped sweep (never touches other orgs' objects)
- Immediate deletion on discard

Consumed by both EVF upload (WQ-UNI-3009) and workflow PDF upload (WQ-UNI-3010).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import List, Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PRECONFIRM_TTL = 24  # hours
POSTCONFIRM_TTL = 720  # hours = 30 days (per architect §6)


# ---------------------------------------------------------------------------
# Policy enum
# ---------------------------------------------------------------------------


class RetentionPolicy(Enum):
    """
    Upload retention policy.

    Pre-confirm (24h): file retained until practitioner confirms or discards,
    or 24 hours elapse — whichever comes first.
    Post-confirm (30d): after practitioner confirms, 30-day audit backstop.
    """

    PRECONFIRM = "preconfirm"
    POSTCONFIRM = "postconfirm"

    @property
    def ttl_hours(self) -> int:
        if self == RetentionPolicy.PRECONFIRM:
            return PRECONFIRM_TTL
        return POSTCONFIRM_TTL

    @property
    def label(self) -> str:
        if self == RetentionPolicy.PRECONFIRM:
            return "24h"
        return "30d"


# ---------------------------------------------------------------------------
# Record
# ---------------------------------------------------------------------------


@dataclass
class UploadRetentionRecord:
    """
    Retention metadata for an uploaded file.

    Attach to each upload at record-creation time. The sweeper
    evaluates this record to determine expiration.
    """

    upload_id: str
    org_id: str
    r2_key: str
    confirmed: bool = False
    discarded: bool = False
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    confirmed_at: Optional[datetime] = None
    custom_ttl_hours: Optional[int] = None

    @property
    def policy(self) -> RetentionPolicy:
        """Current retention policy based on confirmation state."""
        if self.discarded:
            # Discarded uploads are deleted immediately — no policy evaluation
            return RetentionPolicy.PRECONFIRM
        return (
            RetentionPolicy.POSTCONFIRM
            if self.confirmed
            else RetentionPolicy.PRECONFIRM
        )

    @property
    def expires_at(self) -> datetime:
        """
        Computed expiration timestamp.

        Uses confirmed_at if available (post-confirm clock starts at
        confirmation, not upload creation), otherwise created_at.
        """
        base = self.confirmed_at or self.created_at
        ttl = self.custom_ttl_hours or self.policy.ttl_hours
        return base + timedelta(hours=ttl)


# ---------------------------------------------------------------------------
# Sweeper
# ---------------------------------------------------------------------------


@dataclass
class SweepResult:
    """Result of a single retention sweep pass on one record."""

    upload_id: str
    org_id: str
    r2_key: str
    reason: str  # "expired" | "discarded"
    deleted: bool


class RetentionSweeper:
    """
    Nightly retention sweep for uploaded files.

    Per architect design §6: the retention sweeper is org-scoped.
    A sweep job for org A never sees or touches org B's objects.

    The sweeper is configured with an R2 client (or mock in tests)
    that must implement:
        delete_object(Key: str) -> None
    """

    def __init__(self, r2_client: object) -> None:
        self._r2 = r2_client

    def is_expired(self, record: UploadRetentionRecord) -> bool:
        """
        Return True if the given record has passed its TTL.

        Discarded records are considered immediately expired
        (caller handles immediate deletion).
        """
        if record.discarded:
            return True
        return datetime.now(timezone.utc) > record.expires_at

    def sweep_for_org(
        self,
        org_id: str,
        records: List[UploadRetentionRecord],
    ) -> List[SweepResult]:
        """
        Sweep all records for a specific org, purging expired uploads.

        This is the main entry point for the nightly sweep job.
        Only records matching the given org_id are evaluated.

        Args:
            org_id  — org to sweep (isolation: never touches other orgs)
            records — all known upload records (pre-filtered to target org
                      by the caller if desired, or filtered here)

        Returns:
            List[SweepResult] — one entry per record processed,
                                including records that were not expired
        """
        results: List[SweepResult] = []
        for record in records:
            if record.org_id != org_id:
                continue  # org scope isolation

            expired = self.is_expired(record)
            deleted = False

            if expired:
                reason = "discarded" if record.discarded else "expired"
                try:
                    self._r2.delete_object(record.r2_key)
                    deleted = True
                except Exception:
                    # Swallow R2 errors — sweeper logs but does not fail the job.
                    # Ops alert fires on R2 delete failure.
                    pass

                results.append(
                    SweepResult(
                        upload_id=record.upload_id,
                        org_id=record.org_id,
                        r2_key=record.r2_key,
                        reason=reason,
                        deleted=deleted,
                    )
                )
            else:
                results.append(
                    SweepResult(
                        upload_id=record.upload_id,
                        org_id=record.org_id,
                        r2_key=record.r2_key,
                        reason="not_expired",
                        deleted=False,
                    )
                )

        return results


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class RetentionError(Exception):
    """Retention subsystem error."""
