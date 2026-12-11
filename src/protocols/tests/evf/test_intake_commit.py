"""Tests for runtime/evf/intake_commit — WQ-UNI-3028."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.evf.intake_commit import (
    CommitResult,
    ConfirmationRequiredError,
    IntakeFormShapeError,
    commit_uploaded_evf,
)
from src.protocols.runtime.evf.persistence import EVFSubmissionStore
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.storage.uploads import audit as audit_mod


def _intake_form() -> dict:
    return {
        "session": {
            "session_organisation": "Acme",
            "session_primary_contact": "Jane",
            "session_role_title": "PM",
            "session_date_of_intake": "2026-04-25",
            "session_completed_by": "Jane",
            "session_reference": "",
            "instrument_id": "evf",
            "instrument_version": "1.0.0",
            "assessment_type": "initial",
            "prequal_gate_passed": True,
            "prequal_id": "PQ-1",
        },
        "domains": [],
        "diagnostic": {
            "practitioner_notes": "",
            "recommended_next_steps": "",
            "domain_responses": [],
        },
    }


@pytest.fixture
def event_log(tmp_path: Path):
    log = ImmutableEventLog(str(tmp_path / "ev.jsonl"), enable_crypto=False)
    audit_mod._reset_for_tests(log)
    yield log
    audit_mod._reset_for_tests(None)


@pytest.fixture
def store(tmp_path: Path) -> EVFSubmissionStore:
    return EVFSubmissionStore(tmp_path / "store")


def _read_events(log: ImmutableEventLog) -> list:
    raw = Path(log._log_path)
    if not raw.exists():
        return []
    return [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_confirmed_false_raises_and_does_not_persist(store, event_log):
    with pytest.raises(ConfirmationRequiredError):
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form=_intake_form(),
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=False,
            store=store,
        )
    assert store.list_submissions() == []
    assert _read_events(event_log) == []


def test_happy_path_persists_and_emits_confirmed_event(store, event_log):
    result = commit_uploaded_evf(
        org_id="org_a",
        actor_user_id="user_1",
        upload_id="upl-1",
        wq_session_id="wqs-1",
        intake_form=_intake_form(),
        fields_edited_count=3,
        fields_accepted_as_extracted_count=7,
        confirmed_by_practitioner=True,
        store=store,
        now=lambda: datetime(2026, 4, 25, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert isinstance(result, CommitResult)
    assert result.intake_session_id == "wqs-1"
    assert result.submission_id

    # Persisted.
    assert result.submission_id in store.list_submissions()

    # Single confirmed event emitted, with our payload + org_id first-class.
    events = _read_events(event_log)
    confirmed = [e for e in events if e.get("event_type") == "evf_upload.confirmed"]
    assert len(confirmed) == 1
    payload = confirmed[0]["payload"]
    assert payload["org_id"] == "org_a"
    assert payload["upload_id"] == "upl-1"
    assert payload["actor_user_id"] == "user_1"
    assert payload["fields_edited_count"] == 3
    assert payload["fields_accepted_as_extracted_count"] == 7
    assert payload["submission_id"] == result.submission_id


@pytest.mark.parametrize(
    "mutator,expected_substring",
    [
        (lambda f: f.pop("session"), "missing required key: 'session'"),
        (lambda f: f.pop("domains"), "missing required key: 'domains'"),
        (lambda f: f.pop("diagnostic"), "missing required key: 'diagnostic'"),
        (lambda f: f["session"].pop("session_organisation"), "session_organisation"),
        (lambda f: f["session"].update(session_organisation=""), "session_organisation"),
    ],
)
def test_intake_form_shape_validation(store, event_log, mutator, expected_substring):
    form = _intake_form()
    mutator(form)
    with pytest.raises(IntakeFormShapeError) as exc:
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form=form,
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=True,
            store=store,
        )
    assert expected_substring in str(exc.value)
    # No persistence + no confirmed emitted.
    assert store.list_submissions() == []
    assert not any(e.get("event_type") == "evf_upload.confirmed" for e in _read_events(event_log))


def test_intake_form_must_be_dict(store, event_log):
    with pytest.raises(IntakeFormShapeError):
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form="not-a-dict",  # type: ignore[arg-type]
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=True,
            store=store,
        )


def test_session_must_be_dict(store, event_log):
    form = _intake_form()
    form["session"] = "x"
    with pytest.raises(IntakeFormShapeError):
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form=form,
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=True,
            store=store,
        )


def test_domains_must_be_list_and_diagnostic_must_be_dict(store, event_log):
    form = _intake_form()
    form["domains"] = "x"
    with pytest.raises(IntakeFormShapeError):
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form=form,
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=True,
            store=store,
        )

    form2 = _intake_form()
    form2["diagnostic"] = "x"
    with pytest.raises(IntakeFormShapeError):
        commit_uploaded_evf(
            org_id="org_a",
            actor_user_id="user_1",
            upload_id="upl-1",
            wq_session_id="wqs-1",
            intake_form=form2,
            fields_edited_count=0,
            fields_accepted_as_extracted_count=0,
            confirmed_by_practitioner=True,
            store=store,
        )


@pytest.mark.parametrize("blank_arg", ["org_id", "actor_user_id", "upload_id", "wq_session_id"])
def test_blank_required_args_raise_value_error(store, event_log, blank_arg):
    kwargs = dict(
        org_id="org_a",
        actor_user_id="user_1",
        upload_id="upl-1",
        wq_session_id="wqs-1",
        intake_form=_intake_form(),
        fields_edited_count=0,
        fields_accepted_as_extracted_count=0,
        confirmed_by_practitioner=True,
        store=store,
    )
    kwargs[blank_arg] = ""
    with pytest.raises(ValueError):
        commit_uploaded_evf(**kwargs)
