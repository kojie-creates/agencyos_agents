"""
GDPR Art.17 erasure executor for the workflow upload store -- WQ-UNI-3010.

Architectural placement (slice 2.5):
  - The Art17 engine at runtime/compliance/gdpr/art17/engine.py drives erasure
    via execute_erasure(store_ids=[...]) followed by update_store_status(...).
  - There is no callback-registry API; the integration is procedural: the
    upload subsystem provides this module's `execute_workflow_uploads_erasure`
    function, which the engine caller invokes when "workflow_uploads" appears in
    the cascade list. This module:
        1. Lists all R2 keys under prefix workflow-uploads/{org_id}/
        2. Deletes each via the injected R2 client
        3. Emits one workflow_upload.purged Witness event per deleted object
        4. Calls engine.update_store_status("workflow_uploads", ERASED|FAILED)
  - On any per-object failure: store status FAILED + retry context.

The injected R2 client must implement:
    list_objects_v2(Bucket=..., Prefix=...) -> {"Contents": [{"Key": str}, ...]}
    delete_object(Bucket=..., Key=...) -> Any

`store_id` constant WORKFLOW_UPLOAD_STORE_ID = "workflow_uploads" is the stable
identifier registered with the Art17 engine for cascading-erasure routing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

from src.protocols.runtime.compliance.gdpr.art17.schema import StoreErasureStatus
from src.protocols.runtime.storage.uploads.audit import UploadEventKind, emit_upload_event


# Stable store-id used by the Art17 engine to identify the workflow upload store
# in cascading-erasure dispatches.
WORKFLOW_UPLOAD_STORE_ID: str = "workflow_uploads"

# R2 key prefix for the workflow upload subsystem; matches the convention
# enforced by runtime.storage.uploads.primitives.
WORKFLOW_UPLOAD_PREFIX: str = "workflow-uploads"


@dataclass(frozen=True)
class WorkflowErasureResult:
    """Outcome of a workflow upload-store erasure run for one org."""

    org_id: str
    request_id: str
    keys_enumerated: int
    keys_deleted: int
    failures: List[str]
    status: StoreErasureStatus
    purged_events: List[dict] = field(default_factory=list)


def _list_keys(r2_client: Any, bucket: str, prefix: str) -> List[str]:
    """Enumerate all R2 keys under a prefix via the injected client."""
    response = r2_client.list_objects_v2(Bucket=bucket, Prefix=prefix)
    contents = (response or {}).get("Contents", []) or []
    return [str(item["Key"]) for item in contents if "Key" in item]


def execute_workflow_uploads_erasure(
    *,
    engine: Any,
    request_id: str,
    org_id: str,
    r2_client: Any,
    bucket: str,
    upload_id_resolver: Optional[Callable[[str], str]] = None,
) -> WorkflowErasureResult:
    """
    Run Art.17 erasure for the workflow upload store, scoped to a single org_id.

    Parameters
    ----------
    engine:
        The Art17Engine instance whose state must reflect this store's outcome.
    request_id:
        The Art17 erasure request id (returned by submit_erasure_request).
    org_id:
        Tenant boundary -- only keys under workflow-uploads/{org_id}/ are touched.
    r2_client:
        Injectable R2/S3-compatible client (must support list_objects_v2 and
        delete_object). Same shape as runtime/upload/retention.RetentionSweeper.
    bucket:
        R2 bucket name.
    upload_id_resolver:
        Optional. Maps an R2 key to its upload_id for the purged event. If
        omitted, the SHA segment of the key is used as a deterministic fallback.

    Returns
    -------
    WorkflowErasureResult capturing the run summary.
    """
    if not org_id:
        raise ValueError("org_id is required for erasure")
    if not request_id:
        raise ValueError("request_id is required for erasure")

    prefix = f"{WORKFLOW_UPLOAD_PREFIX}/{org_id}/"
    failures: List[str] = []
    purged_events: List[dict] = []
    keys_deleted = 0

    try:
        keys = _list_keys(r2_client, bucket, prefix)
    except Exception as exc:  # pragma: no cover - defensive: list failure
        engine.update_store_status(
            request_id, WORKFLOW_UPLOAD_STORE_ID, StoreErasureStatus.FAILED
        )
        return WorkflowErasureResult(
            org_id=org_id,
            request_id=request_id,
            keys_enumerated=0,
            keys_deleted=0,
            failures=[f"list_objects_v2:{exc}"],
            status=StoreErasureStatus.FAILED,
            purged_events=[],
        )

    keys_enumerated = len(keys)

    if keys_enumerated == 0:
        engine.update_store_status(
            request_id, WORKFLOW_UPLOAD_STORE_ID, StoreErasureStatus.NOT_FOUND
        )
        return WorkflowErasureResult(
            org_id=org_id,
            request_id=request_id,
            keys_enumerated=0,
            keys_deleted=0,
            failures=[],
            status=StoreErasureStatus.NOT_FOUND,
            purged_events=[],
        )

    for key in keys:
        try:
            r2_client.delete_object(Bucket=bucket, Key=key)
            keys_deleted += 1
            upload_id = (
                upload_id_resolver(key) if upload_id_resolver is not None
                else _sha_from_key(key)
            )
            event = _build_purged_event(
                upload_id=upload_id,
                org_id=org_id,
                retention_policy="art17_erasure",
                r2_key=key,
                erasure_request_id=request_id,
            )
            purged_events.append(event)
        except Exception as exc:
            failures.append(f"{key}:{exc}")

    if failures:
        status = StoreErasureStatus.FAILED
    else:
        status = StoreErasureStatus.ERASED
    engine.update_store_status(request_id, WORKFLOW_UPLOAD_STORE_ID, status)

    return WorkflowErasureResult(
        org_id=org_id,
        request_id=request_id,
        keys_enumerated=keys_enumerated,
        keys_deleted=keys_deleted,
        failures=failures,
        status=status,
        purged_events=purged_events,
    )


def _sha_from_key(key: str) -> str:
    """Extract the SHA segment from a workflow-uploads/{org}/{sess}/{sha}.pdf key."""
    tail = key.rsplit("/", 1)[-1]
    if tail.endswith(".pdf"):
        return tail[:-4]
    return tail


def _build_purged_event(
    upload_id: str,
    org_id: str,
    retention_policy: str,
    r2_key: str,
    erasure_request_id: str,
) -> dict:
    """Build and emit a workflow_upload.purged event using 3030 audit primitives."""
    event_id = emit_upload_event(
        subsystem="workflow",
        kind=UploadEventKind.purged,
        org_id=org_id,
        payload={
            "upload_id": upload_id,
            "object_key": r2_key,
            "retention_policy": retention_policy,
            "erasure_request_id": erasure_request_id,
        },
    )
    return {
        "event_id": event_id,
        "upload_id": upload_id,
        "org_id": org_id,
        "object_key": r2_key,
        "retention_policy": retention_policy,
        "erasure_request_id": erasure_request_id,
    }


__all__ = [
    "WORKFLOW_UPLOAD_STORE_ID",
    "WorkflowErasureResult",
    "execute_workflow_uploads_erasure",
]
