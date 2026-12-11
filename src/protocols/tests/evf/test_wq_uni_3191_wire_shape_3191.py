"""
Unit + REST tests for WQ-UNI-3191 EVF wire-shape adapter alignment +
save-and-resume.

Covers six bundled changes:
  1. SubmitRequest.draft = True  -> save IN_PROGRESS, no PRISM, no billing.
  2. NESTED ``system_inventory`` block flatten + EVFInventoryShapeError +
     EVFTooManySystemsError.
  3. Per-system risk_signal indexing (dual-emit shim:
     ``<d>_risk_signal_{n}`` PLUS legacy unindexed ``<d>_risk_signal``).
  4. Per-system priority_action ``diagnostic_euaia_priority_action_<d>_{n}``.
  5. ``diagnostic.practitioner_notes`` dual-emit + explicit
     ``euaia_practitioner_notes`` override.
  6. Org-wide ``ail`` / ``fria`` priority emits
     ``diagnostic_euaia_priority_action_<prefix>``.

Coverage target: 100% line + branch on the touched portions of
runtime/evf/wire_shape.py, runtime/evf/intake_instrument.py
(save_draft path), and runtime/evf/rest_api.py (draft branch +
inventory error catches).
"""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META, DOMAINS
from src.protocols.runtime.evf.intake.session import (
    IntakePersistenceProtocol,
    IntakeSession,
    IntakeStatus,
)
from src.protocols.runtime.evf.intake_instrument import (
    EVFIntakeInstrument,
    IntakeSessionStatus,
)
from src.protocols.runtime.evf.rest_api import create_app
from src.protocols.runtime.evf.wire_shape import (
    EVFInventoryShapeError,
    EVFTooManySystemsError,
    EVFUnknownDomainError,
    EVFUnknownQuestionKeyError,
    classify_field_values_shape,
    flatten_nested_field_values,
)
from src.protocols.runtime.evf.test_wq_uni_251_evf_api import _ALL_REQUIRED_10_DOMAIN_FIELDS


# ---------------------------------------------------------------------------
# Recording persistence adapter
# ---------------------------------------------------------------------------


class _RecordingPersistence:
    """In-memory IntakePersistenceProtocol that records save_session calls."""

    def __init__(self) -> None:
        self.saved: list[IntakeSession] = []
        self._by_id: dict[str, IntakeSession] = {}

    def save_session(self, session: IntakeSession) -> None:
        self.saved.append(session)
        self._by_id[session.session_id] = session

    def load_session(self, session_id: str) -> IntakeSession | None:
        return self._by_id.get(session_id)

    def list_sessions(
        self,
        system_id: str | None = None,
        status: IntakeStatus | None = None,
        customer_id: str | None = None,
    ) -> list[IntakeSession]:
        return list(self._by_id.values())


class _BoomPersistence:
    """Persistence adapter whose save_session always raises."""

    def save_session(self, session: IntakeSession) -> None:
        raise RuntimeError("boom")

    def load_session(self, session_id: str) -> IntakeSession | None:
        return None

    def list_sessions(self, **_: Any) -> list[IntakeSession]:
        return []


# ---------------------------------------------------------------------------
# Helpers for NESTED payload assembly
# ---------------------------------------------------------------------------


def _session_block(
    *,
    session_reference: str = "TAM-EVF-3191-A",
    assessment_type: str = "initial",
    date_of_intake: str = "2026-05-07",
    customer_id: str = "00000000-0000-4000-8000-000000003191",
) -> dict:
    return {
        "session_organisation": "Test Org",
        "session_primary_contact": "Alice",
        "session_role_title": "Practitioner",
        "session_date_of_intake": date_of_intake,
        "session_completed_by": "Alice",
        "practitioner_name": "Alice Practitioner",
        "practitioner_email": "alice@example.com",
        "session_reference": session_reference,
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": assessment_type,
        "customer_id": customer_id,
        "prequal_gate_passed": True,
        "prequal_id": "PREQUAL-EVF-XYZ",
    }


def _all_domains_nested(**session_overrides: Any) -> dict:
    """
    Build a NESTED payload covering all 17 domains using the 251 fixture.

    Per-system EU AI Act domains (tdg/tdo/lca/pdt/trc) are emitted with
    ``system_index=1`` so that the wire-shape adapter produces indexed
    flat keys; this matches the inventory's single-system count (1) and
    the domain_completion engine's per-system indexing rules.
    """
    flat = _ALL_REQUIRED_10_DOMAIN_FIELDS
    domain_responses: list[dict] = []
    for domain in DOMAINS:
        meta = DOMAIN_META[domain]
        prefix = meta["notesField"].split("_")[0]
        qa = {q: flat.get(q, f"answer for {q}") for q in meta["questions"]}
        entry: dict[str, Any] = {
            "domain": domain,
            "question_answers": qa,
            "risk_signal": flat.get(f"{prefix}_risk_signal", "indicator_present"),
            "session_notes": flat.get(f"{prefix}_session_notes", "n"),
            "priority_action": f"{prefix} priority",
        }
        if meta.get("is_per_system"):
            entry["system_index"] = 1
        domain_responses.append(entry)
    return {
        "session": _session_block(**session_overrides),
        "domain_responses": domain_responses,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def instrument() -> EVFIntakeInstrument:
    return EVFIntakeInstrument()


@pytest.fixture()
def client(instrument: EVFIntakeInstrument) -> TestClient:
    return TestClient(create_app(instrument))


# =====================================================================
# CHANGE 2 -- system_inventory NESTED block flatten
# =====================================================================


class TestInventoryFlatten:
    def test_full_inventory_flattens_to_indexed_sys_keys(self) -> None:
        nested = {
            "system_inventory": {
                "count": 2,
                "classification_documented": "yes",
                "systems": [
                    {
                        "name": "Sys A",
                        "vendor": "Vendor A",
                        "high_risk_classified": "yes",
                        "intended_purpose": "Purpose A",
                    },
                    {
                        "name": "Sys B",
                        "vendor": "Vendor B",
                        "high_risk_classified": "no",
                        "intended_purpose": "Purpose B",
                    },
                ],
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["sys_count"] == 2
        assert flat["sys_classification_assessment_documented"] == "yes"
        assert flat["sys_name_1"] == "Sys A"
        assert flat["sys_vendor_1"] == "Vendor A"
        assert flat["sys_high_risk_classified_1"] == "yes"
        assert flat["sys_intended_purpose_1"] == "Purpose A"
        assert flat["sys_name_2"] == "Sys B"

    def test_inventory_classifies_as_nested(self) -> None:
        # Inventory-only payload classifies as NESTED.
        assert (
            classify_field_values_shape({"system_inventory": {"count": 1}})
            == "NESTED"
        )

    def test_inventory_alongside_flat_keys_is_ambiguous(self) -> None:
        assert (
            classify_field_values_shape(
                {"system_inventory": {}, "ebo_some_field": "x"}
            )
            == "AMBIGUOUS"
        )

    def test_inventory_partial_only_count_emitted(self) -> None:
        nested = {"system_inventory": {"count": 0}}
        flat = flatten_nested_field_values(nested)
        assert flat == {"sys_count": 0}

    def test_inventory_systems_key_missing_is_skipped(self) -> None:
        nested = {
            "system_inventory": {
                "count": 0,
                "classification_documented": "no",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["sys_count"] == 0
        assert flat["sys_classification_assessment_documented"] == "no"
        assert "sys_name_1" not in flat

    def test_inventory_non_dict_entry_tolerated(self) -> None:
        nested = {
            "system_inventory": {
                "systems": [
                    None,
                    "not a dict",
                    {"name": "OK"},
                ],
            },
        }
        flat = flatten_nested_field_values(nested)
        # Only the dict entry contributed.
        assert flat["sys_name_3"] == "OK"
        assert "sys_name_1" not in flat
        assert "sys_name_2" not in flat

    def test_inventory_systems_not_list_raises(self) -> None:
        nested = {"system_inventory": {"systems": "not a list"}}
        with pytest.raises(EVFInventoryShapeError) as exc_info:
            flatten_nested_field_values(nested)
        assert exc_info.value.actual_type == "str"
        assert "list" in str(exc_info.value)

    def test_inventory_too_many_systems_raises(self) -> None:
        nested = {
            "system_inventory": {
                "systems": [{"name": f"S{i}"} for i in range(7)],
            },
        }
        with pytest.raises(EVFTooManySystemsError) as exc_info:
            flatten_nested_field_values(nested)
        assert exc_info.value.count == 7
        assert exc_info.value.max_allowed == 6

    def test_inventory_block_not_a_dict_is_skipped(self) -> None:
        # Sentinel only triggers flatten when value is a dict.
        nested = {"system_inventory": "not a dict"}
        flat = flatten_nested_field_values(nested)
        assert flat == {}


# =====================================================================
# CHANGE 3 -- per-system risk_signal indexing + dual-emit shim
# =====================================================================


class TestPerSystemRiskSignalIndexing:
    def test_per_system_emits_indexed_and_unindexed(self) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": "tdg",
                    "system_index": 1,
                    "risk_signal": "indicator_present",
                    "question_answers": {},
                },
                {
                    "domain": "tdg",
                    "system_index": 2,
                    "risk_signal": "partial_unclear",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        # Indexed (canonical schema-aligned).
        assert flat["tdg_risk_signal_1"] == "indicator_present"
        assert flat["tdg_risk_signal_2"] == "partial_unclear"
        # Unindexed dual-emit (last system wins -- backward-compat shim).
        assert flat["tdg_risk_signal"] == "partial_unclear"

    def test_per_system_without_index_emits_unindexed_only(self) -> None:
        # Caller did not supply system_index for a per-system domain;
        # behave as base 1-10 fallback (unindexed only).
        nested = {
            "domain_responses": [
                {
                    "domain": "tdg",
                    "risk_signal": "not_present",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat["tdg_risk_signal"] == "not_present"
        assert "tdg_risk_signal_1" not in flat

    def test_org_wide_emits_unindexed_only(self) -> None:
        # ail / fria are EU AI Act org-wide: no index, no dual-emit.
        nested = {
            "domain_responses": [
                {
                    "domain": "ail",
                    "risk_signal": "indicator_present",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat["ail_risk_signal"] == "indicator_present"
        assert "ail_risk_signal_1" not in flat


# =====================================================================
# CHANGE 4 -- per-system priority_action _euaia_ namespace
# =====================================================================


class TestPerSystemPriorityNamespace:
    @pytest.mark.parametrize("domain", ["tdg", "tdo", "lca", "pdt", "trc"])
    def test_per_system_priority_uses_euaia_namespace(self, domain: str) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": domain,
                    "system_index": 3,
                    "priority_action": "Take action.",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        prefix = DOMAIN_META[domain]["notesField"].split("_")[0]
        assert flat[f"diagnostic_euaia_priority_action_{prefix}_3"] == "Take action."
        # Legacy non-_euaia_ key is not emitted.
        assert f"diagnostic_priority_action_{prefix}_3" not in flat


# =====================================================================
# CHANGE 5 -- diagnostic.practitioner_notes routing
# =====================================================================


class TestPractitionerNotesRouting:
    def test_practitioner_notes_dual_emit(self) -> None:
        nested = {
            "diagnostic": {
                "practitioner_notes": "Notes go here.",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_practitioner_notes"] == "Notes go here."
        assert flat["diagnostic_euaia_practitioner_notes"] == "Notes go here."

    def test_explicit_euaia_practitioner_notes_overrides(self) -> None:
        nested = {
            "diagnostic": {
                "practitioner_notes": "Legacy notes.",
                "euaia_practitioner_notes": "EU AI Act notes.",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_practitioner_notes"] == "Legacy notes."
        assert flat["diagnostic_euaia_practitioner_notes"] == "EU AI Act notes."

    def test_only_euaia_practitioner_notes_present(self) -> None:
        # Only the explicit euaia key supplied; legacy not dual-emitted.
        nested = {
            "diagnostic": {
                "euaia_practitioner_notes": "Only EUAIA.",
            },
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_euaia_practitioner_notes"] == "Only EUAIA."
        assert "diagnostic_practitioner_notes" not in flat


# =====================================================================
# CHANGE 6 -- org-wide _euaia_ priority namespace for ail + fria
# =====================================================================


class TestOrgWideEuaiaPriorityNamespace:
    @pytest.mark.parametrize("domain,prefix", [("ail", "ail"), ("fria", "fria")])
    def test_org_wide_priority_uses_euaia_namespace(
        self, domain: str, prefix: str,
    ) -> None:
        nested = {
            "domain_responses": [
                {
                    "domain": domain,
                    "priority_action": "Top action.",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat[f"diagnostic_euaia_priority_action_{prefix}"] == "Top action."
        # Old non-_euaia_ key not emitted for ail/fria.
        assert f"diagnostic_priority_action_{prefix}" not in flat

    def test_base_1_to_10_priority_keeps_legacy_namespace(self) -> None:
        # Domains 1-10 keep ``diagnostic_priority_action_<prefix>``
        # (no _euaia_ infix) per WQ-UNI-3040 contract.
        nested = {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "priority_action": "Base action.",
                    "question_answers": {},
                },
            ],
        }
        flat = flatten_nested_field_values(nested)
        assert flat["diagnostic_priority_action_ebo"] == "Base action."
        assert "diagnostic_euaia_priority_action_ebo" not in flat


# =====================================================================
# CHANGE 4 + 6 mismatch logger covers EUAIA-namespace key derivation
# =====================================================================


def test_diagnostic_mismatch_log_uses_euaia_key_for_ail(caplog) -> None:
    """The duplicate diagnostic.domain_responses comparator derives the
    same priority key as the top-level emission. For ``ail`` this
    means the ``_euaia_`` namespace key is what's stored, and the
    comparator must read that key to detect a mismatch."""
    caplog.set_level(logging.DEBUG, logger="runtime.evf.wire_shape")
    nested = {
        "domain_responses": [
            {
                "domain": "ail",
                "priority_action": "TOP",
                "question_answers": {},
            },
        ],
        "diagnostic": {
            "domain_responses": [
                {"domain": "ail", "priority_action": "DIAG"},
            ],
        },
    }
    flat = flatten_nested_field_values(nested)
    assert flat["diagnostic_euaia_priority_action_ail"] == "TOP"
    assert any(
        "priority_action_mismatch" in (rec.message or "")
        for rec in caplog.records
    )


# =====================================================================
# CHANGE 1 -- save-and-resume draft via REST
# =====================================================================


def _open_session(client: TestClient) -> str:
    open_resp = client.post("/api/evf/sessions", json={})
    return open_resp.json()["session"]["session_id"]


class TestDraftBranch:
    def test_draft_true_returns_200_and_keeps_status_in_progress(
        self,
        instrument: EVFIntakeInstrument,
        client: TestClient,
        auth_headers: dict,
    ) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "session": _session_block(session_reference="TAM-3191-DRAFT-A"),
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload["draft"] is True
        assert payload["session_id"] == session_id
        assert "validation_result" in payload
        # PRISM did NOT run -- no prism_report key in response body.
        assert "prism_report" not in payload
        # Status remains IN_PROGRESS.
        sess = instrument.get_session(session_id)
        assert sess.status == IntakeSessionStatus.IN_PROGRESS
        assert sess.completed_at is None
        assert sess.submission_id is None

    def test_draft_persists_flat_field_values_after_classify_then_flatten(
        self,
        instrument: EVFIntakeInstrument,
        client: TestClient,
        auth_headers: dict,
    ) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "system_inventory": {
                    "count": 1,
                    "classification_documented": "yes",
                    "systems": [{"name": "Sys X"}],
                },
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        sess = instrument.get_session(session_id)
        assert sess.field_values["sys_count"] == 1
        assert sess.field_values["sys_name_1"] == "Sys X"

    def test_draft_with_unknown_domain_returns_422(self, client: TestClient, auth_headers: dict) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "domain_responses": [
                    {"domain": "made_up", "question_answers": {}},
                ],
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 422
        assert resp.json()["code"] == "ERR_EVF_UNKNOWN_DOMAIN_KEY"

    def test_draft_with_unknown_question_key_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "domain_responses": [
                    {
                        "domain": "execution_boundary_ownership",
                        "question_answers": {"foo_bad": "v"},
                    },
                ],
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 422
        assert resp.json()["code"] == "ERR_EVF_UNKNOWN_QUESTION_KEY"

    def test_draft_with_inventory_shape_error_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "system_inventory": {"systems": "not a list"},
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 422
        body_json = resp.json()
        assert body_json["code"] == "ERR_EVF_INVENTORY_SHAPE"
        assert body_json["actual_type"] == "str"

    def test_draft_with_too_many_systems_returns_422(
        self, client: TestClient, auth_headers: dict,
    ) -> None:
        session_id = _open_session(client)
        body = {
            "field_values": {
                "system_inventory": {
                    "systems": [{"name": f"S{i}"} for i in range(7)],
                },
            },
            "draft": True,
        }
        resp = client.post(f"/api/evf/sessions/{session_id}/submit", json=body, headers=auth_headers)
        assert resp.status_code == 422
        body_json = resp.json()
        assert body_json["code"] == "ERR_EVF_TOO_MANY_SYSTEMS"
        assert body_json["count"] == 7
        assert body_json["max_allowed"] == 6


# =====================================================================
# CHANGE 1 -- save_draft persistence and resume
# =====================================================================


class TestSaveDraftPersistence:
    def test_save_draft_invokes_persistence_adapter(self) -> None:
        rec = _RecordingPersistence()
        instr = EVFIntakeInstrument(persistence_adapter=rec)
        session = instr.open_session()
        instr.save_draft(
            session,
            {"session": _session_block(session_reference="TAM-3191-DRAFT-P")},
        )
        assert len(rec.saved) == 1
        persisted = rec.saved[0]
        assert persisted.status == IntakeStatus.IN_PROGRESS
        assert persisted.session_id == session.session_id
        assert (
            persisted.field_values["session_reference"] == "TAM-3191-DRAFT-P"
        )

    def test_save_draft_persistence_failure_does_not_mask_in_memory_save(
        self,
        caplog,
    ) -> None:
        instr = EVFIntakeInstrument(persistence_adapter=_BoomPersistence())
        session = instr.open_session()
        with caplog.at_level(
            logging.ERROR, logger="runtime.evf.intake_instrument"
        ):
            vr = instr.save_draft(session, {"session": _session_block()})
        # In-memory still updated.
        sess = instr.get_session(session.session_id)
        assert sess.status == IntakeSessionStatus.IN_PROGRESS
        assert sess.field_values["session_organisation"] == "Test Org"
        # validation_result returned.
        assert vr is not None
        # Failure logged.
        assert any(
            "evf_persist_failed" in (rec.message or "") for rec in caplog.records
        )

    def test_save_draft_no_adapter_path(self) -> None:
        instr = EVFIntakeInstrument()
        session = instr.open_session()
        vr = instr.save_draft(session, {"session": _session_block()})
        assert vr is not None
        assert (
            instr.get_session(session.session_id).status
            == IntakeSessionStatus.IN_PROGRESS
        )


# =====================================================================
# Integration -- full NESTED 17-domain submit including inventory
# =====================================================================


def test_full_nested_with_inventory_returns_200(client: TestClient, auth_headers: dict) -> None:
    payload = _all_domains_nested(session_reference="TAM-3191-FULL-A")
    payload["system_inventory"] = {
        "count": 1,
        "classification_documented": "yes",
        "systems": [
            {
                "name": "Sys A",
                "vendor": "Vendor A",
                "high_risk_classified": "yes",
                "intended_purpose": "Purpose A",
            },
        ],
    }
    payload["diagnostic"] = {
        "practitioner_notes": "Diagnostic notes.",
        "recommended_next_steps": "Next.",
    }
    resp = client.post(
        "/api/evf/sessions/TAM-3191-FULL-A/submit",
        json={"field_values": payload},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    if body["submission_result"]["ready_for_review"] is not True:
        import json as _json
        pytest.fail(
            "ready_for_review False. submission_result: "
            + _json.dumps(body["submission_result"], default=str)[:3000]
        )


# =====================================================================
# REST -- inventory error envelopes on submit
# =====================================================================


def test_submit_inventory_shape_error_returns_422(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(
        "/api/evf/sessions/TAM-3191-INV-SHAPE/submit",
        json={
            "field_values": {
                "session": _session_block(
                    session_reference="TAM-3191-INV-SHAPE",
                ),
                "system_inventory": {"systems": "not a list"},
            },
        },
        headers=auth_headers,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "ERR_EVF_INVENTORY_SHAPE"
    assert body["actual_type"] == "str"


def test_submit_inventory_too_many_systems_returns_422(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(
        "/api/evf/sessions/TAM-3191-INV-MANY/submit",
        json={
            "field_values": {
                "session": _session_block(
                    session_reference="TAM-3191-INV-MANY",
                ),
                "system_inventory": {
                    "systems": [{"name": f"S{i}"} for i in range(7)],
                },
            },
        },
        headers=auth_headers,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "ERR_EVF_TOO_MANY_SYSTEMS"
    assert body["count"] == 7
    assert body["max_allowed"] == 6


# =====================================================================
# REST -- validate_partial inventory error envelopes
# =====================================================================


def test_validate_partial_inventory_shape_error_returns_422(
    client: TestClient,
    auth_headers: dict,
) -> None:
    session_id = _open_session(client)
    resp = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={"field_values": {"system_inventory": {"systems": "not a list"}}},
        headers=auth_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "ERR_EVF_INVENTORY_SHAPE"


def test_validate_partial_too_many_systems_returns_422(
    client: TestClient,
    auth_headers: dict,
) -> None:
    session_id = _open_session(client)
    resp = client.post(
        f"/api/evf/sessions/{session_id}/validate-partial",
        json={
            "field_values": {
                "system_inventory": {
                    "systems": [{"name": f"S{i}"} for i in range(7)],
                },
            },
        },
        headers=auth_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "ERR_EVF_TOO_MANY_SYSTEMS"


# =====================================================================
# Exception attribute coverage
# =====================================================================


def test_inventory_shape_error_attribute_carries_actual_type() -> None:
    e = EVFInventoryShapeError(actual_type="dict")
    assert e.actual_type == "dict"
    assert "dict" in str(e)


def test_too_many_systems_error_carries_attributes() -> None:
    e = EVFTooManySystemsError(count=10, max_allowed=6)
    assert e.count == 10
    assert e.max_allowed == 6
    assert "10" in str(e)
    assert "6" in str(e)


# =====================================================================
# Classifier: sys_* keys count as FLAT (covers _looks_flat sys_ branch)
# =====================================================================


@pytest.mark.parametrize(
    "key",
    [
        "sys_count",
        "sys_classification_assessment_documented",
        "sys_name_1",
        "sys_vendor_2",
    ],
)
def test_flat_classification_recognises_sys_prefix_keys(key: str) -> None:
    assert classify_field_values_shape({key: "x"}) == "FLAT"


def test_sys_prefix_with_inventory_block_is_ambiguous() -> None:
    # sys_* (flat) + system_inventory (nested) collide -> AMBIGUOUS.
    assert (
        classify_field_values_shape(
            {"sys_count": 1, "system_inventory": {}}
        )
        == "AMBIGUOUS"
    )


# =====================================================================
# Diagnostic mismatch loop branch coverage:
# entry without priority_action OR key missing from out -> no log.
# =====================================================================


def test_diagnostic_entry_without_priority_action_skips_log(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="runtime.evf.wire_shape")
    nested = {
        "domain_responses": [
            {
                "domain": "execution_boundary_ownership",
                "question_answers": {},
                "priority_action": "TOP",
            },
        ],
        "diagnostic": {
            "domain_responses": [
                # Entry has no `priority_action` key -- comparator must skip.
                {"domain": "execution_boundary_ownership"},
            ],
        },
    }
    flatten_nested_field_values(nested)
    assert not any(
        "priority_action_mismatch" in (rec.message or "")
        for rec in caplog.records
    )


def test_draft_then_get_returns_persisted_state_in_progress(
    client: TestClient,
    auth_headers: dict,
) -> None:
    """End-to-end smoke per packet stop_condition:
    POST submit with ``draft=True`` then GET session and verify
    persisted state with status IN_PROGRESS."""
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]

    payload = _all_domains_nested(session_reference="TAM-3191-DRAFT-E2E")
    payload["system_inventory"] = {
        "count": 1,
        "classification_documented": "yes",
        "systems": [{"name": "Sys One", "vendor": "V"}],
    }
    payload["diagnostic"] = {
        "practitioner_notes": "WIP",
        "recommended_next_steps": "TBD",
    }
    submit_resp = client.post(
        f"/api/evf/sessions/{session_id}/submit",
        json={"field_values": payload, "draft": True},
        headers=auth_headers,
    )
    assert submit_resp.status_code == 200, submit_resp.text
    assert submit_resp.json()["draft"] is True

    get_resp = client.get(f"/api/evf/sessions/{session_id}")
    assert get_resp.status_code == 200
    sess = get_resp.json()["session"]
    assert sess["status"] == "in_progress"
    assert sess["completed_at"] is None
    assert sess["submission_id"] is None
    # Persisted FLAT state covers session, inventory, and diagnostic notes.
    assert sess["field_values"]["session_reference"] == "TAM-3191-DRAFT-E2E"
    assert sess["field_values"]["sys_count"] == 1
    assert sess["field_values"]["sys_name_1"] == "Sys One"
    assert sess["field_values"]["diagnostic_practitioner_notes"] == "WIP"
    assert (
        sess["field_values"]["diagnostic_euaia_practitioner_notes"] == "WIP"
    )


def test_diagnostic_entry_when_top_level_omits_priority_skips_log(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="runtime.evf.wire_shape")
    nested = {
        "domain_responses": [
            {
                "domain": "execution_boundary_ownership",
                "question_answers": {},
                # No priority_action -> key missing in `out`.
            },
        ],
        "diagnostic": {
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "priority_action": "DIAG",
                },
            ],
        },
    }
    flatten_nested_field_values(nested)
    assert not any(
        "priority_action_mismatch" in (rec.message or "")
        for rec in caplog.records
    )
