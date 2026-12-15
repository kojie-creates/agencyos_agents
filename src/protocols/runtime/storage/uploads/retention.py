"""
Retention policy registry + sweeper — WQ-UNI-3030.

Per-subsystem TTLs, pluggable. Engineering does not hardcode 3009's
24h pre-confirm / 30d post-confirm here — 3009 registers its own policy.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.storage.uploads.client import R2Client, r2_client


@dataclass(frozen=True)
class RetentionPolicy:
    subsystem: str
    pre_confirm_seconds: int
    post_confirm_seconds: int


_lock = threading.Lock()
_policies: Dict[str, RetentionPolicy] = {}


def register_retention_policy(policy: RetentionPolicy) -> None:
    """Register or replace the retention policy for a subsystem."""
    if not policy.subsystem:
        raise ValueError("policy.subsystem must be a non-empty string")
    with _lock:
        _policies[policy.subsystem] = policy


def _registered_policies() -> List[RetentionPolicy]:
    with _lock:
        return list(_policies.values())


def _clear_for_tests() -> None:
    """Test-only helper — wipes the in-memory registry."""
    with _lock:
        _policies.clear()


def sweep_expired(
    *,
    now: Optional[datetime] = None,
    client: Optional[R2Client] = None,
) -> List[str]:
    """
    Walk registered policies, purge objects past pre_confirm TTL.

    Per-object policy choice: this primitive treats every object found under
    `{subsystem}-uploads/` as pre-confirm — consuming subsystems are expected
    to relocate or re-tag confirmed objects so that post-confirm sweep happens
    via a different code path (3009/3010 implement that). Within 3030, we
    simply purge anything older than `pre_confirm_seconds`. Emits a
    `{subsystem}_upload.purged` audit event per purged key.

    Returns the list of purged object_keys.
    """
    from src.protocols.runtime.storage.uploads.audit import emit_upload_event, UploadEventKind

    cli = client or r2_client()
    cutoff = now or datetime.now(timezone.utc)
    purged: List[str] = []

    for policy in _registered_policies():
        prefix = f"{policy.subsystem}-uploads/"
        ttl = policy.pre_confirm_seconds
        # boto3 list_objects_v2 paginator may not be supplied by fakes.
        paginator = (
            cli.s3.get_paginator("list_objects_v2")
            if hasattr(cli.s3, "get_paginator")
            else None
        )

        if paginator is not None:
            pages = paginator.paginate(Bucket=cli.bucket, Prefix=prefix)
        else:
            pages = [cli.s3.list_objects_v2(Bucket=cli.bucket, Prefix=prefix)]

        for page in pages:
            for obj in page.get("Contents", []) or []:
                last_modified = obj.get("LastModified")
                if last_modified is None:
                    continue
                age = (cutoff - last_modified).total_seconds()
                if age < ttl:
                    continue
                key = obj["Key"]
                cli.s3.delete_object(Bucket=cli.bucket, Key=key)
                purged.append(key)
                # Extract org_id from key: subsystem-uploads/{org_id}/...
                parts = key.split("/")
                org = parts[1] if len(parts) >= 2 else ""
                if not org:
                    # Malformed key — purged but not auditable per-org. Skip emit.
                    continue
                emit_upload_event(
                    subsystem=policy.subsystem,
                    kind=UploadEventKind.purged,
                    org_id=org,
                    payload={
                        "object_key": key,
                        "retention_policy": "pre_confirm",
                    },
                )
    return purged
