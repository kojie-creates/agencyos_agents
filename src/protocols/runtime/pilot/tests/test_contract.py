"""WQ-PILOT-02 — input-contract reader tests (Tech §6.1)."""
import pytest

from src.protocols.runtime.pilot.contract import AuthorityState, PilotInputRow, parse_input_row


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="triage", rule_invoked="R-1@v1",
    )
    d.update(over)
    return d


def test_authority_state_enum_is_exact_vocab():
    assert {s.value for s in AuthorityState} == {
        "Valid", "Missing", "Expired", "Conflicting", "Absent",
    }


def test_parse_valid_row_roundtrips():
    r = parse_input_row(_row())
    assert isinstance(r, PilotInputRow)
    assert r.authority_state == "Valid"
    assert r.scenario == 1
    assert r.consent_status is None


def test_parse_carries_conditional_fields():
    r = parse_input_row(_row(scenario=3, consent_status="Confirmed", vendor_location="Domestic-Authorised"))
    assert r.consent_status == "Confirmed"
    assert r.vendor_location == "Domestic-Authorised"


def test_parse_carries_lineage_hash():
    # v6.0 §8.1a anchor source; opaque hash, no vocab validation
    r = parse_input_row(_row(lineage_hash="sha256:col-lineage"))
    assert r.lineage_hash == "sha256:col-lineage"
    assert parse_input_row(_row()).lineage_hash is None


def test_parse_carries_failure_mode_id():
    r = parse_input_row(_row(failure_mode_id="F-06"))
    assert r.failure_mode_id == "F-06"


def test_legacy_dbt_lineage_hash_key_aliases():
    # backward-compat: the old dbt-assumed key still populates lineage_hash
    r = parse_input_row(_row(dbt_lineage_hash="sha256:legacy"))
    assert r.lineage_hash == "sha256:legacy"


def test_lineage_hash_preferred_over_legacy_key():
    r = parse_input_row(_row(lineage_hash="sha256:new", dbt_lineage_hash="sha256:old"))
    assert r.lineage_hash == "sha256:new"


@pytest.mark.parametrize("key", [
    "ai_action_id", "encounter_id", "record_id", "scenario", "sovereignty_class",
    "authority_state", "authority_source", "actor", "decision_point", "rule_invoked",
])
def test_missing_required_key_raises(key):
    d = _row()
    del d[key]
    with pytest.raises(ValueError):
        parse_input_row(d)


@pytest.mark.parametrize("field,bad", [
    ("authority_state", "Pending"),
    ("sovereignty_class", "Kiwi"),
    ("consent_status", "Maybe"),
    ("vendor_location", "Mars"),
    ("failure_mode_id", "F-99"),
])
def test_bad_vocab_raises(field, bad):
    with pytest.raises(ValueError):
        parse_input_row(_row(**{field: bad}))


def test_bad_scenario_raises():
    with pytest.raises(ValueError):
        parse_input_row(_row(scenario=99))


def test_unknown_extra_key_raises():
    with pytest.raises(ValueError):
        parse_input_row(_row(surprise="x"))
