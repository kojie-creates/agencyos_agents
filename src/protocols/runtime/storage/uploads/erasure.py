"""
erase_org — public callable. Art. 17 cascade entry point for the upload store.

Per WQ-UNI-3030 architect design Amendment 1: this module does NOT
self-register with runtime/compliance/gdpr/art17/. The Art. 17 engine is
pull-based; upstream consumers (WQ-UNI-3009, WQ-UNI-3010) plumb the upload
store_id into Art17Engine.execute_erasure(store_ids=[...]) and the cascade
calls erase_org(org_id) via the standard store-resolver path.
"""

from __future__ import annotations

from typing import List, Optional

from src.protocols.runtime.storage.uploads.client import R2Client, r2_client


def erase_org(org_id: str, *, client: Optional[R2Client] = None) -> int:
    """
    Delete every upload object belonging to the given org, across all subsystems.

    Idempotent: re-invocation on an already-empty namespace is a no-op (returns 0).
    Emits one `{subsystem}_upload.purged` event per deleted object with
    retention_policy="art17".

    Returns the count of deleted objects.
    """
    from src.protocols.runtime.storage.uploads.audit import emit_upload_event, UploadEventKind

    if not org_id:
        raise ValueError("org_id must be a non-empty string")

    cli = client or r2_client()
    deleted = 0

    # Walk every {*}-uploads/ prefix by listing once and filtering on key shape.
    paginator = (
        cli.s3.get_paginator("list_objects_v2")
        if hasattr(cli.s3, "get_paginator")
        else None
    )
    if paginator is not None:
        pages = paginator.paginate(Bucket=cli.bucket)
    else:
        pages = [cli.s3.list_objects_v2(Bucket=cli.bucket)]

    for page in pages:
        for obj in page.get("Contents", []) or []:
            key = obj["Key"]
            parts = key.split("/")
            # Shape: {subsystem}-uploads/{org_id}/{session}/{sha}.pdf
            if len(parts) < 4 or not parts[0].endswith("-uploads"):
                continue
            if parts[1] != org_id:
                continue
            subsystem = parts[0][: -len("-uploads")]
            cli.s3.delete_object(Bucket=cli.bucket, Key=key)
            deleted += 1
            emit_upload_event(
                subsystem=subsystem,
                kind=UploadEventKind.purged,
                org_id=org_id,
                payload={
                    "object_key": key,
                    "retention_policy": "art17",
                },
            )
    return deleted
