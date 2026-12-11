"""WQ-UNI-3373 REQ-3373-3 — Context drift detector.

Compares pre/post-compression manifests for a session and emits a
ContextDriftEvent when any required field is dropped or mutated.

Pure function: no I/O, no mutation of inputs.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from src.protocols.runtime.governance.context_fidelity.manifest import REQUIRED_FIELDS
from src.protocols.runtime.governance.context_fidelity.schema import (
    ContextDriftEvent,
    ContextManifest,
    MutatedField,
    Severity,
)


def _value_for(manifest: ContextManifest, field_name: str):
    rf = manifest.required_fields
    if field_name == "ticket_ids":
        return list(rf.ticket_ids)
    if field_name == "current_stage":
        return rf.current_stage
    if field_name == "open_commitments":
        return list(rf.open_commitments)
    if field_name == "unresolved_blockers":
        return list(rf.unresolved_blockers)
    if field_name == "last_verified_ground_truth":
        return rf.last_verified_ground_truth.to_dict()
    # Defensive: only REQUIRED_FIELDS members are ever passed in.
    raise KeyError(field_name)  # pragma: no cover - guarded by caller


def _is_dropped(value) -> bool:
    """A required field is 'dropped' if it is empty / blank / missing.

    `_value_for` only returns str / list / dict, so those three branches
    are exhaustive for the production caller.
    """
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list):
        return len(value) == 0
    # dict path: last_verified_ground_truth.
    ref = value.get("ref")
    as_of = value.get("as_of")
    ref_empty = not isinstance(ref, str) or not ref.strip()
    as_of_empty = not isinstance(as_of, str) or not as_of.strip()
    return ref_empty or as_of_empty


def _severity_for(dropped: list[str], mutated: list[MutatedField]) -> Severity:
    # Caller guarantees at least one of `dropped` / `mutated` is non-empty
    # (returns None otherwise), so this never reaches Severity.INFO.
    if dropped:
        return Severity.CRITICAL
    return Severity.WARN


def detect_context_drift(
    pre: ContextManifest,
    post: ContextManifest,
    *,
    now: str | None = None,
) -> ContextDriftEvent | None:
    """Return a ContextDriftEvent if pre→post drops or mutates a required field.

    Returns None when no drift is detected.
    """
    if pre.session_id != post.session_id:
        raise ValueError(
            "Manifests belong to different sessions: "
            f"{pre.session_id!r} vs {post.session_id!r}"
        )

    dropped: list[str] = []
    mutated: list[MutatedField] = []
    for name in REQUIRED_FIELDS:
        before = _value_for(pre, name)
        after = _value_for(post, name)
        post_dropped = _is_dropped(after)
        pre_present = not _is_dropped(before)
        if pre_present and post_dropped:
            dropped.append(name)
            continue
        if before != after:
            mutated.append(MutatedField(field=name, before=before, after=after))

    if not dropped and not mutated:
        return None

    return ContextDriftEvent(
        event_id=str(uuid.uuid4()),
        session_id=pre.session_id,
        pre_manifest_id=pre.manifest_id,
        post_manifest_id=post.manifest_id,
        dropped_required_fields=tuple(dropped),
        mutated_required_fields=tuple(mutated),
        severity=_severity_for(dropped, mutated),
        detected_at=now or datetime.now(timezone.utc).isoformat(),
    )
