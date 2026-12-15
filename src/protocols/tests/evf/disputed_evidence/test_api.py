"""
DisputeAPI authorization — WQ-UNI-3356 REQ-3356-5.

Validates that the API uses runtime.compliance.rbac
(RuntimeActionPermissions) for OPEN/LIST/TRANSITION_DISPUTE actions.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.rbac.permissions import RuntimeActionPermissions
from src.protocols.runtime.compliance.rbac.resolver import SharedCanonicalRoleResolver
from src.protocols.runtime.evf.disputed_evidence.api import (
    DisputeAPI,
    DisputeAPIAuthorizationError,
)
from src.protocols.runtime.evf.disputed_evidence.schema import (
    DisputeReasonCategory,
    DisputeState,
    ResolutionOutcome,
    ResolutionRequired,
)
from src.protocols.runtime.evf.disputed_evidence.store import DisputeStore


@pytest.fixture()
def api() -> DisputeAPI:
    store = DisputeStore()
    permissions = RuntimeActionPermissions(SharedCanonicalRoleResolver())
    return DisputeAPI(store, permissions)


@pytest.fixture()
def api_default() -> DisputeAPI:
    # Exercises the no-permissions-argument default constructor branch.
    return DisputeAPI(DisputeStore())


def _open_kwargs() -> dict:
    return dict(
        evidence_ref="ev-1",
        reason_text="bad source",
        reason_category=DisputeReasonCategory.SOURCE_UNRELIABLE,
        resolution_required=ResolutionRequired.EVIDENCE_REPLACEMENT,
        downstream_refs=("art-1",),
    )


def test_default_constructor_creates_permissions(api_default: DisputeAPI) -> None:
    record = api_default.open_dispute("engineering", **_open_kwargs())
    assert record.evidence_ref == "ev-1"


def test_open_dispute_allowed_for_engineering(api: DisputeAPI) -> None:
    record = api.open_dispute("engineering", **_open_kwargs())
    assert record.disputed_by == "engineering"
    assert record.state is DisputeState.OPEN


def test_open_dispute_rejected_for_invalid_role(api: DisputeAPI) -> None:
    with pytest.raises(DisputeAPIAuthorizationError) as exc:
        api.open_dispute("not-a-role", **_open_kwargs())
    assert exc.value.actor_role == "not-a-role"


def test_open_dispute_rejected_for_role_without_permission(api: DisputeAPI) -> None:
    # runtime-truth-keeper is a canonical role but not in OPEN_DISPUTE matrix.
    with pytest.raises(DisputeAPIAuthorizationError):
        api.open_dispute("runtime-truth-keeper", **_open_kwargs())


def test_list_disputes_allowed_for_qa_tester(api: DisputeAPI) -> None:
    api.open_dispute("engineering", **_open_kwargs())
    listed = api.list_disputes("qa-tester")
    assert len(listed) == 1


def test_list_disputes_rejected_for_unauthorized_role(api: DisputeAPI) -> None:
    with pytest.raises(DisputeAPIAuthorizationError):
        api.list_disputes("runtime-truth-keeper")


def test_transition_requires_privileged_role(api: DisputeAPI) -> None:
    record = api.open_dispute("engineering", **_open_kwargs())
    # engineering cannot transition (per permissions matrix)
    with pytest.raises(DisputeAPIAuthorizationError):
        api.transition(
            "engineering",
            dispute_id=record.dispute_id,
            new_state=DisputeState.UNDER_REVIEW,
        )
    # architect can
    updated = api.transition(
        "architect",
        dispute_id=record.dispute_id,
        new_state=DisputeState.UNDER_REVIEW,
    )
    assert updated.state is DisputeState.UNDER_REVIEW

    resolved = api.transition(
        "qa-tester",
        dispute_id=record.dispute_id,
        new_state=DisputeState.RESOLVED_REJECTED,
        resolution_outcome=ResolutionOutcome.EVIDENCE_REAFFIRMED,
    )
    assert resolved.state is DisputeState.RESOLVED_REJECTED
    assert resolved.resolution_outcome is ResolutionOutcome.EVIDENCE_REAFFIRMED


def test_authorization_error_message_includes_action(api: DisputeAPI) -> None:
    err = DisputeAPIAuthorizationError("engineering",
        # use a known action value
        __import__("runtime.compliance.rbac.models", fromlist=["RuntimeAction"]).RuntimeAction.TRANSITION_DISPUTE,
    )
    assert "transition_dispute" in str(err)
