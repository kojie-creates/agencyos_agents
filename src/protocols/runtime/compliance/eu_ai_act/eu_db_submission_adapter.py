# coding: utf-8
# WQ-UNI-3451
"""
EU database submission adapter for Article 49 registration payloads.

Replaces the hard-coded `submission_status = "prepared_not_submitted"`
in Art49RegistrationPayload with a configurable submission adapter system
supporting HTTP, filesystem queue, and disabled modes.
"""

from __future__ import annotations

import json
import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.compliance.eu_ai_act.art6_4_self_assessment import (
        Art49RegistrationPayload,
    )

logger = logging.getLogger(__name__)


class SubmissionStatus(str, Enum):
    """Article 49 registration submission status values."""

    PREPARED_NOT_SUBMITTED = "prepared_not_submitted"
    QUEUED_FOR_SUBMISSION = "queued_for_submission"
    SUBMITTED_PENDING_ACKNOWLEDGEMENT = "submitted_pending_acknowledgement"
    ACKNOWLEDGED = "acknowledged"
    REJECTED = "rejected"


@dataclass(frozen=True)
class SubmissionResult:
    """Result of a submission adapter operation.

    Carries the updated payload with new submission_status and
    a human-readable message about the operation outcome.
    """

    status: SubmissionStatus
    message: str
    payload: Art49RegistrationPayload


class SubmissionAdapter(ABC):
    """Abstract base for EU database submission adapters.

    All adapters return new payload instances (the payload is frozen).
    Callers get the updated payload from SubmissionResult.payload.
    """

    @abstractmethod
    def submit(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        """Attempt submission. Returns new payload with updated status."""

    @abstractmethod
    def acknowledge(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        """Record acknowledgement from the EU database."""

    @abstractmethod
    def record_rejection(
        self, payload: Art49RegistrationPayload, reason: str
    ) -> SubmissionResult:
        """Record rejection from the EU database."""


class HttpEuDbAdapter(SubmissionAdapter):
    """Submits payloads to a real EU database endpoint via HTTP POST.

    Reads EU_DB_SUBMISSION_URL from environment. On 2xx response,
    status is set to submitted_pending_acknowledgement.
    """

    def __init__(self, url: str | None = None) -> None:
        self._url = url or os.environ.get("EU_DB_SUBMISSION_URL", "")
        if not self._url.strip():
            raise ValueError(
                "EU_DB_SUBMISSION_URL is required when EU_DB_SUBMISSION_MODE=http"
            )

    def submit(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        import urllib.request

        data = json.dumps(payload.to_dict()).encode("utf-8")
        req = urllib.request.Request(
            self._url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                if 200 <= resp.status < 300:
                    new_payload = payload.__class__(
                        **{
                            **payload.__dict__,
                            "submission_status": (
                                SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT.value
                            ),
                        }
                    )
                    return SubmissionResult(
                        status=SubmissionStatus.SUBMITTED_PENDING_ACKNOWLEDGEMENT,
                        message=(
                            f"Submitted to {self._url} (HTTP {resp.status}); "
                            "awaiting acknowledgement"
                        ),
                        payload=new_payload,
                    )
                new_payload = payload.__class__(
                    **{
                        **payload.__dict__,
                        "submission_status": SubmissionStatus.REJECTED.value,
                    }
                )
                return SubmissionResult(
                    status=SubmissionStatus.REJECTED,
                    message=f"EU database returned HTTP {resp.status}",
                    payload=new_payload,
                )
        except Exception as exc:
            logger.error("EU DB submission failed: %s", exc)
            return SubmissionResult(
                status=SubmissionStatus(
                    payload.submission_status
                ),
                message=f"Submission error: {exc}",
                payload=payload,
            )

    def acknowledge(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        new_payload = payload.__class__(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.ACKNOWLEDGED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.ACKNOWLEDGED,
            message="Registration acknowledged by EU database",
            payload=new_payload,
        )

    def record_rejection(
        self, payload: Art49RegistrationPayload, reason: str
    ) -> SubmissionResult:
        new_payload = payload.__class__(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.REJECTED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.REJECTED,
            message=f"Registration rejected by EU database: {reason}",
            payload=new_payload,
        )


class FilesystemQueueAdapter(SubmissionAdapter):
    """Queues payloads to a JSONL file for manual submission.

    Writes to runtime_state/eu_db_queue/submission_queue.jsonl.
    Status is set to queued_for_submission.
    """

    def __init__(self, queue_dir: str = "runtime_state/eu_db_queue") -> None:
        self._queue_dir = Path(queue_dir)

    def _queue_path(self) -> Path:
        return self._queue_dir / "submission_queue.jsonl"

    def _append_line(self, entry: dict) -> None:
        self._queue_dir.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, default=str)
        with open(self._queue_path(), "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def submit(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        new_payload = payload.__class__(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.QUEUED_FOR_SUBMISSION.value,
            }
        )
        entry = {
            **new_payload.to_dict(),
            "queued_at": datetime.now(timezone.utc).isoformat(),
        }
        self._append_line(entry)
        return SubmissionResult(
            status=SubmissionStatus.QUEUED_FOR_SUBMISSION,
            message=(
                f"Payload queued at {self._queue_path()}; "
                "manual submission required"
            ),
            payload=new_payload,
        )

    def acknowledge(self, payload: Art49RegistrationPayload) -> SubmissionResult:
        new_payload = payload.__class__(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.ACKNOWLEDGED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.ACKNOWLEDGED,
            message="Registration acknowledged (manual)",
            payload=new_payload,
        )

    def record_rejection(
        self, payload: Art49RegistrationPayload, reason: str
    ) -> SubmissionResult:
        new_payload = payload.__class__(
            **{
                **payload.__dict__,
                "submission_status": SubmissionStatus.REJECTED.value,
            }
        )
        return SubmissionResult(
            status=SubmissionStatus.REJECTED,
            message=f"Registration rejected: {reason}",
            payload=new_payload,
        )


def get_submission_adapter() -> SubmissionAdapter | None:
    """Factory that returns the configured submission adapter.

    Reads EU_DB_SUBMISSION_MODE from environment:
    - "http": HttpEuDbAdapter (requires EU_DB_SUBMISSION_URL)
    - "filesystem": FilesystemQueueAdapter
    - "disabled": returns None (preserves legacy behavior)

    Default is "disabled" for backward compatibility.
    """
    mode = os.environ.get("EU_DB_SUBMISSION_MODE", "disabled").strip().lower()
    if mode == "http":
        return HttpEuDbAdapter()
    elif mode == "filesystem":
        return FilesystemQueueAdapter()
    else:
        return None
