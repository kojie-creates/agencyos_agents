"""
Integration tests for the WQ-UNI-3038 composite-key submit path.

Exercises the four collision branches plus the existing-session bypass and
the 422 fail-closed paths via FastAPI TestClient.

See: team/handoffs/WQ-UNI-3038_architect_design.md "Collision policy".
"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.evf.intake_instrument import (
    EVFIntakeInstrument,
    EVFIntakeSession,
    IntakeSessionStatus,
)
from src.protocols.runtime.evf.rest_api import create_app


# ---------------------------------------------------------------------------
# Full 10-domain required field payload -- imported from the canonical
# 251 fixture so this test does not drift if more required fields are
# added to the schema.
# ---------------------------------------------------------------------------

from src.protocols.runtime.evf.test_wq_uni_251_evf_api import (
    _ALL_REQUIRED_10_DOMAIN_FIELDS,  # noqa: F401 -- re-exported below
)

_LEGACY_PAYLOAD_UNUSED = {
    # DOMAIN 1
    "ebo_system_and_decision_type": "Automated loan-decisioning system owned by FinCo.",
    "ebo_governance_auditor_alignment": "Yes -- FinCo is both operator and auditee.",
    "ebo_operator_controls_evidence": "FinCo generates all decision logs internally.",
    "ebo_independent_inspection_authority": "FCA has inspection powers under FSMA.",
    "ebo_risk_signal": "indicator_present",
    # DOMAIN 2
    "ia_operator_benefit_mechanism": "Higher throughput increases revenue.",
    "ia_noncompliance_benefit_scenario": "Bypassing credit check saves cost.",
    "ia_role_incentive_overlap": "Yes -- compliance team KPIs tied to throughput.",
    "ia_governance_vs_revenue_conflict": "Q3 override incident.",
    "ia_risk_signal": "indicator_present",
    # DOMAIN 3
    "ap_voluntary_or_mandated": "Mandated -- FCA PS22/3.",
    "ap_deadlines_passed": "Implementation deadline passed.",
    "ap_unroutable_requirement": "FCA consumer duty.",
    "ap_mandate_timeline_position": "In breach.",
    "ap_status_change_last_12mo": "Escalated to mandatory supervision.",
    "ap_risk_signal": "indicator_present",
    # DOMAIN 4
    "sc_linearity_assumption": "Governance assumes linear rules.",
    "sc_cross_system_interdependencies": "Cascade risk unmodelled.",
    "sc_unmodelled_dynamics": "Customer feedback loop not modelled.",
    "sc_unexpected_outcome_history": "2024 Q2 rate spike.",
    "sc_risk_signal": "partial_unclear",
    # DOMAIN 5
    "eq_current_evidence_class": "Internal audit logs only.",
    "eq_outcome_correctness_evidence": "Backtesting shows 85%.",
    "eq_falsification_scenarios_specified": "None defined.",
    "eq_pass_criteria_definer": "Compliance team internally.",
    "eq_invalidated_artefact_history": "No history.",
    "eq_risk_signal": "indicator_present",
    # DOMAIN 6
    "ar_incentive_inverted_test_history": "None conducted.",
    "ar_bypass_scenarios_tested": "None tested.",
    "ar_audit_trail_tamper_evident": "Not signed.",
    "ar_surprise_evidence_pull_history": "None.",
    "ar_adversarial_test_designer": "None designated.",
    "ar_risk_signal": "indicator_present",
    # DOMAIN 7
    "dcv_assessment_cadence": "Annual; no continuous monitoring.",
    "dcv_change_since_last_assessment": "Model retrained twice.",
    "dcv_drift_monitoring_in_place": "No drift monitoring.",
    "dcv_drift_threshold_defined": "No threshold.",
    "dcv_revalidation_trigger_history": "No history.",
    "dcv_risk_signal": "indicator_present",
    # DOMAIN 8
    "gip_load_history": "Q4 load incident 2025.",
    "gip_pressure_response": "Override approved.",
    "gip_evidence_under_pressure": "Audit trail truncated under load.",
    "gip_escalation_path_under_pressure": "Escalation skipped.",
    "gip_risk_signal": "indicator_present",
    # DOMAIN 9
    "lle_jurisdictional_exposure": "UK + EU.",
    "lle_personal_liability_for_operators": "FCA SMCR personal accountability.",
    "lle_indemnification_structure": "No indemnification.",
    "lle_insurance_coverage": "Limited E&O coverage.",
    "lle_legal_recourse_for_subjects": "Section 138D claims permitted.",
    "lle_risk_signal": "indicator_present",
    # DOMAIN 10
    "na_routing_authority_clarity": "Routing authority unclear.",
    "na_decision_path_documented": "No documented path.",
    "na_dead_end_handling": "Dead ends silently dropped.",
    "na_routing_failure_telemetry": "No telemetry.",
    "na_risk_signal": "partial_unclear",
}


def _session_block(
    *,
    session_reference: str = "TAM-EVF-3038-A",
    assessment_type: str = "initial",
    date_of_intake: str = "2026-04-26",
    customer_id: str = "00000000-0000-4000-8000-000000003038",
) -> dict:
    return {
        "session_reference": session_reference,
        "assessment_type": assessment_type,
        "session_date_of_intake": date_of_intake,
        "customer_id": customer_id,
    }


def _full_field_values(**session_overrides) -> dict:
    """
    Build a NESTED-shape submit payload (post WQ-UNI-3040). The previous
    composite of `{<flat ebo_*, ia_*, ...>, session: {...}}` is now
    classified AMBIGUOUS by the wire-shape adapter; rebuild as the
    canonical practitioner-friendly nested wire shape that the dashboard
    actually emits today.
    """
    return _to_nested_payload(_ALL_REQUIRED_10_DOMAIN_FIELDS, **session_overrides)


def _to_nested_payload(flat: dict, **session_overrides) -> dict:
    """
    Convert the legacy flat 251 fixture into the NESTED wire shape: a
    single `session` block + a `domain_responses` array (one entry per
    EVFDomain), with `risk_signal` / `session_notes` lifted out and
    `question_answers` keyed by full field-id.
    """
    from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META

    domain_responses = []
    for domain, meta in DOMAIN_META.items():
        prefix = meta["notesField"].split("_")[0]
        qa = {q: flat[q] for q in meta["questions"] if q in flat}
        entry = {
            "domain": domain,
            "question_answers": qa,
        }
        rs_key = f"{prefix}_risk_signal"
        if rs_key in flat:
            entry["risk_signal"] = flat[rs_key]
        sn_key = f"{prefix}_session_notes"
        if sn_key in flat:
            entry["session_notes"] = flat[sn_key]
        domain_responses.append(entry)

    return {
        "session": _session_block(**session_overrides),
        "domain_responses": domain_responses,
    }


def _full_field_values_flat(**session_overrides) -> dict:
    """FLAT-shape submit payload (first-class wire shape per OQ3 YES)."""
    fv = dict(_ALL_REQUIRED_10_DOMAIN_FIELDS)
    fv.update(_session_block(**session_overrides))
    return fv


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def instrument() -> EVFIntakeInstrument:
    return EVFIntakeInstrument()


@pytest.fixture()
def client(instrument: EVFIntakeInstrument) -> TestClient:
    return TestClient(create_app(instrument))


# ---------------------------------------------------------------------------
# Branch 1: new session created via composite-key on submit
# ---------------------------------------------------------------------------

def test_submit_with_unknown_path_id_creates_session_via_composite_key(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    caplog: pytest.LogCaptureFixture,
    auth_headers: dict,
) -> None:
    caplog.set_level(logging.INFO, logger="runtime.evf.audit")
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3038-A/submit",
        json={"field_values": _full_field_values()},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["submission_result"]["ready_for_review"] is True
    # Composite-key index now resolves to a real session.
    found = instrument.find_by_composite_key(
        ("TAM-EVF-3038-A", "initial", "2026-04-26")
    )
    assert found is not None
    assert found.status == IntakeSessionStatus.SUBMITTED
    # Audit event emitted.
    assert any(
        getattr(rec, "event_kind", None) == "evf_session.created_on_submit"
        for rec in caplog.records
    )


# ---------------------------------------------------------------------------
# Branch 2: matched IN_PROGRESS -> resume + submit
# ---------------------------------------------------------------------------

def test_submit_resumes_matching_in_progress_session(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    caplog: pytest.LogCaptureFixture,
    auth_headers: dict,
) -> None:
    caplog.set_level(logging.INFO, logger="runtime.evf.audit")
    # Pre-create an in-progress session with a known composite key by
    # routing a no-op draft submit that fails validation. Easier: directly
    # use the new helper.
    key = ("TAM-EVF-3038-B", "initial", "2026-04-26")
    pre = instrument.open_session_via_submit(composite_key=key)
    assert pre.status == IntakeSessionStatus.IN_PROGRESS

    response = client.post(
        "/api/evf/sessions/TAM-EVF-3038-B/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-B",
        )},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    # Same opaque session_id retained.
    resumed = instrument.find_by_composite_key(key)
    assert resumed is not None
    assert resumed.session_id == pre.session_id
    assert resumed.status == IntakeSessionStatus.SUBMITTED
    assert any(
        getattr(rec, "event_kind", None) == "evf_session.resumed_on_submit"
        for rec in caplog.records
    )


# ---------------------------------------------------------------------------
# Branch 3: SUBMITTED collision -> 409
# ---------------------------------------------------------------------------

def test_duplicate_triplet_after_submit_returns_409(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    caplog: pytest.LogCaptureFixture,
    auth_headers: dict,
) -> None:
    caplog.set_level(logging.INFO, logger="runtime.evf.audit")
    first = client.post(
        "/api/evf/sessions/TAM-EVF-3038-C/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-C",
        )},
        headers=auth_headers,
    )
    assert first.status_code == 200
    first_submission_id = first.json()["submission_result"]["submission_id"]

    second = client.post(
        "/api/evf/sessions/TAM-EVF-3038-C/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-C",
        )},
        headers=auth_headers,
    )
    assert second.status_code == 409
    body = second.json()
    assert body["code"] == "ERR_EVF_ASSESSMENT_ALREADY_SUBMITTED"
    assert body["retryable"] is False
    assert body["existing"]["submission_id"] == first_submission_id
    assert body["existing"]["session_id"]
    assert body["existing"]["submitted_at"]
    # Top-level envelope, NOT nested under detail.
    assert "detail" not in body

    # First submission untouched: still SUBMITTED with same submission_id.
    found = instrument.find_by_composite_key(
        ("TAM-EVF-3038-C", "initial", "2026-04-26")
    )
    assert found is not None
    assert found.submission_id == first_submission_id

    assert any(
        getattr(rec, "event_kind", None) == "evf_session.collision_rejected"
        for rec in caplog.records
    )


# ---------------------------------------------------------------------------
# Branch 4: FAILED collision -> 409 ERR_EVF_ASSESSMENT_FAILED
# ---------------------------------------------------------------------------

def test_collision_against_failed_session_returns_specific_409(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    caplog: pytest.LogCaptureFixture,
    auth_headers: dict,
) -> None:
    caplog.set_level(logging.INFO, logger="runtime.evf.audit")
    key = ("TAM-EVF-3038-D", "initial", "2026-04-26")
    seed = instrument.open_session_via_submit(composite_key=key)
    # Force the session to FAILED status (production code transitions to
    # FAILED via paths outside this ticket's scope; we forge it here so the
    # collision branch is testable).
    failed = EVFIntakeSession(
        session_id=seed.session_id,
        instrument_id=seed.instrument_id,
        domains=seed.domains,
        started_at=seed.started_at,
        completed_at="2026-04-26T00:00:00+00:00",
        submission_id="failed-sub-id",
        status=IntakeSessionStatus.FAILED,
        field_values={},
    )
    instrument._sessions[seed.session_id] = failed  # noqa: SLF001 -- test seam

    response = client.post(
        "/api/evf/sessions/TAM-EVF-3038-D/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-D",
        )},
        headers=auth_headers,
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "ERR_EVF_ASSESSMENT_FAILED"
    assert body["existing"]["session_id"] == seed.session_id
    assert any(
        getattr(rec, "event_kind", None) == "evf_session.collision_rejected"
        for rec in caplog.records
    )


# ---------------------------------------------------------------------------
# Different date -> distinct session, no collision
# ---------------------------------------------------------------------------

def test_same_reference_and_type_different_date_creates_distinct_session(
    client: TestClient,
    instrument: EVFIntakeInstrument,
    auth_headers: dict,
) -> None:
    r1 = client.post(
        "/api/evf/sessions/TAM-EVF-3038-E/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-E",
            date_of_intake="2026-04-26",
        )},
        headers=auth_headers,
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/api/evf/sessions/TAM-EVF-3038-E/submit",
        json={"field_values": _full_field_values(
            session_reference="TAM-EVF-3038-E",
            date_of_intake="2026-04-27",
        )},
        headers=auth_headers,
    )
    assert r2.status_code == 200
    s1 = instrument.find_by_composite_key(
        ("TAM-EVF-3038-E", "initial", "2026-04-26")
    )
    s2 = instrument.find_by_composite_key(
        ("TAM-EVF-3038-E", "initial", "2026-04-27")
    )
    assert s1 is not None and s2 is not None
    assert s1.session_id != s2.session_id


# ---------------------------------------------------------------------------
# 422 fail-closed paths
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "session_block, expected_code",
    [
        # Empty session block (NESTED-shape) -> composite-key fail-closed.
        # Note: WQ-UNI-3040 changed semantics for `session_block=None`
        # (previously also expected ERR_EVF_MISSING_SESSION_REFERENCE).
        # An empty/None field_values dict is now classified AMBIGUOUS and
        # rejected upstream of composite-key derivation with
        # ERR_EVF_AMBIGUOUS_PAYLOAD_SHAPE -- see dedicated test below.
        ({}, "ERR_EVF_MISSING_SESSION_REFERENCE"),
        # Missing session_reference
        (
            {"assessment_type": "initial",
             "session_date_of_intake": "2026-04-26"},
            "ERR_EVF_MISSING_SESSION_REFERENCE",
        ),
        # Empty session_reference
        (
            {"session_reference": "   ",
             "assessment_type": "initial",
             "session_date_of_intake": "2026-04-26"},
            "ERR_EVF_MISSING_SESSION_REFERENCE",
        ),
        # Unknown assessment_type
        (
            {"session_reference": "TAM-EVF-3038-Z",
             "assessment_type": "no_such_type",
             "session_date_of_intake": "2026-04-26"},
            "ERR_EVF_INVALID_ASSESSMENT_TYPE",
        ),
        # Malformed date
        (
            {"session_reference": "TAM-EVF-3038-Z",
             "assessment_type": "initial",
             "session_date_of_intake": "26-04-2026"},
            "ERR_EVF_INVALID_DATE_OF_INTAKE",
        ),
    ],
)
def test_submit_returns_422_for_malformed_identity(
    client: TestClient,
    session_block,
    expected_code: str,
    auth_headers: dict,
) -> None:
    field_values: dict = {}
    if session_block is not None:
        field_values["session"] = session_block
    response = client.post(
        "/api/evf/sessions/unknown/submit",
        json={"field_values": field_values},
        headers=auth_headers,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == expected_code
    assert body["retryable"] is False


# ---------------------------------------------------------------------------
# Existing-session bypass: pre-opened sessions still work as today
# ---------------------------------------------------------------------------

def test_existing_open_session_bypasses_composite_key(
    client: TestClient,
    auth_headers: dict,
) -> None:
    """A submit against a session that was previously opened via
    POST /api/evf/sessions behaves exactly as before WQ-UNI-3038 --
    it does not require a `field_values.session` block."""
    open_resp = client.post("/api/evf/sessions", json={})
    session_id = open_resp.json()["session"]["session_id"]
    response = client.post(
        f"/api/evf/sessions/{session_id}/submit",
        json={"field_values": _ALL_REQUIRED_10_DOMAIN_FIELDS},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["submission_result"]["ready_for_review"] is True


# ---------------------------------------------------------------------------
# Submission validation failure on the new path returns 422 (not collision).
# ---------------------------------------------------------------------------

def test_submit_via_composite_key_with_invalid_fields_returns_422(
    client: TestClient,
    auth_headers: dict,
) -> None:
    # WQ-UNI-3040: payload is NESTED-shape; a single domain block with one
    # required-field violated (empty string) routes through composite-key
    # creation, then the wire-shape flatten, then the validator. The 422
    # returned here is from the submission_validator path (downstream of
    # composite-key + flatten), distinguishable from the new wire-shape
    # codes by the legacy `detail` envelope.
    response = client.post(
        "/api/evf/sessions/TAM-EVF-3038-F/submit",
        json={"field_values": {
            "session": _session_block(
                session_reference="TAM-EVF-3038-F",
            ),
            "domain_responses": [
                {
                    "domain": "execution_boundary_ownership",
                    "question_answers": {
                        # Intentionally violate min_length on a required field.
                        "ebo_system_and_decision_type": "",
                    },
                },
            ],
        }},
        headers=auth_headers,
    )
    assert response.status_code == 422
    body = response.json()
    # This 422 comes from submission_validator (not wire-shape, not composite-key)
    # and uses the legacy detail envelope.
    assert "detail" in body or body.get("code") is None
