"""WQ-UNI-3373 — manifest builder + self-check tests."""

from __future__ import annotations

import pytest

from src.protocols.runtime.governance.context_fidelity.manifest import (
    REQUIRED_FIELDS,
    ManifestSelfCheckError,
    build_manifest,
    manifest_self_check,
)
from src.protocols.runtime.governance.context_fidelity.schema import LastVerifiedGroundTruth


GOOD_GT = LastVerifiedGroundTruth(
    ref="team/handoffs/x.md", as_of="2026-05-17T00:00:00+00:00"
)


def _good():
    return build_manifest(
        session_id="sess-1",
        ticket_ids=["WQ-UNI-3373"],
        current_stage="engineering",
        open_commitments=["write protocol"],
        unresolved_blockers=[],
        last_verified_ground_truth=GOOD_GT,
    )


def test_required_fields_constant_matches_design() -> None:
    assert REQUIRED_FIELDS == (
        "ticket_ids",
        "current_stage",
        "open_commitments",
        "unresolved_blockers",
        "last_verified_ground_truth",
    )


def test_build_manifest_defaults_populate_id_and_timestamp() -> None:
    m = _good()
    assert m.manifest_id
    assert m.generated_at
    assert m.session_id == "sess-1"


def test_build_manifest_accepts_dict_ground_truth() -> None:
    m = build_manifest(
        session_id="sess-1",
        ticket_ids=["WQ-UNI-3373"],
        current_stage="engineering",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth={
            "ref": "x",
            "as_of": "2026-05-17T00:00:00+00:00",
        },
        manifest_id="fixed",
        generated_at="2026-05-17T00:00:00+00:00",
        optional_fields={"k": "v"},
    )
    assert m.manifest_id == "fixed"
    assert m.optional_fields == {"k": "v"}
    assert m.required_fields.last_verified_ground_truth.ref == "x"


def test_self_check_passes_on_good_manifest() -> None:
    manifest_self_check(_good())  # must not raise


def test_self_check_fails_on_empty_current_stage() -> None:
    m = build_manifest(
        session_id="s",
        ticket_ids=["T"],
        current_stage="   ",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth=GOOD_GT,
    )
    with pytest.raises(ManifestSelfCheckError) as exc:
        manifest_self_check(m)
    assert "current_stage" in str(exc.value)


def test_self_check_fails_on_empty_ticket_ids() -> None:
    m = build_manifest(
        session_id="s",
        ticket_ids=[],
        current_stage="engineering",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth=GOOD_GT,
    )
    with pytest.raises(ManifestSelfCheckError):
        manifest_self_check(m)


def test_self_check_fails_on_empty_ground_truth_ref() -> None:
    m = build_manifest(
        session_id="s",
        ticket_ids=["T"],
        current_stage="engineering",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth=LastVerifiedGroundTruth(
            ref="", as_of="2026-05-17T00:00:00+00:00"
        ),
    )
    with pytest.raises(ManifestSelfCheckError) as exc:
        manifest_self_check(m)
    assert "ref" in str(exc.value)


def test_self_check_fails_on_empty_ground_truth_as_of() -> None:
    m = build_manifest(
        session_id="s",
        ticket_ids=["T"],
        current_stage="engineering",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth=LastVerifiedGroundTruth(ref="x", as_of="  "),
    )
    with pytest.raises(ManifestSelfCheckError) as exc:
        manifest_self_check(m)
    assert "as_of" in str(exc.value)


def test_self_check_aggregates_multiple_violations() -> None:
    m = build_manifest(
        session_id="s",
        ticket_ids=[],
        current_stage="",
        open_commitments=[],
        unresolved_blockers=[],
        last_verified_ground_truth=LastVerifiedGroundTruth(ref="", as_of=""),
    )
    with pytest.raises(ManifestSelfCheckError) as exc:
        manifest_self_check(m)
    msg = str(exc.value)
    assert "ticket_ids" in msg
    assert "current_stage" in msg
    assert "ref" in msg
    assert "as_of" in msg
