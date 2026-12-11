import collections

from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.scenarios import scenario_decision
from tools.pilot_proof import methodology_dataset as M


def test_total_is_10000_with_1000_per_scenario():
    recs = list(M.generate_rows())
    assert len(recs) == 10_000
    per = collections.Counter(r["row"]["scenario"] for r in recs)
    assert per == {s: 1000 for s in range(1, 11)}


def test_scale_factor_multiplies_counts_and_preserves_marginals():
    recs = list(M.generate_rows(k=2))
    assert len(recs) == 20_000
    per = collections.Counter(r["row"]["scenario"] for r in recs)
    assert per == {s: 2000 for s in range(1, 11)}
    for sc in range(1, 11):
        got = collections.Counter(
            r["row"]["sovereignty_class"] for r in recs if r["row"]["scenario"] == sc
        )
        assert dict(got) == {k: v * 2 for k, v in M._SOV_DIST[sc].items()}


def test_scale_factor_rejects_below_one():
    import pytest
    with pytest.raises(ValueError):
        list(M.generate_rows(k=0))


def test_deterministic():
    a = list(M.generate_rows())
    b = list(M.generate_rows())
    assert [r["row"] for r in a] == [r["row"] for r in b]
    assert [r["expected"] for r in a] == [r["expected"] for r in b]


def test_sovereignty_marginals_match_5_1():
    recs = list(M.generate_rows())
    for sc in range(1, 11):
        got = collections.Counter(
            r["row"]["sovereignty_class"] for r in recs if r["row"]["scenario"] == sc
        )
        assert dict(got) == M._SOV_DIST[sc], f"scenario {sc} sovereignty marginal off"


def test_testtype_marginals_match_7_3():
    recs = list(M.generate_rows())
    for sc in range(1, 11):
        got = collections.Counter(
            r["governance_test_type"] for r in recs if r["row"]["scenario"] == sc
        )
        # zero-count buckets won't appear in Counter; compare on the non-zero keys
        expected = {k: v for k, v in M._TT_DIST[sc].items() if v > 0}
        assert dict(got) == expected, f"scenario {sc} test_type marginal off"


def test_all_five_states_present():
    states = {r["expected"] for r in M.generate_rows()}
    assert states == {"Allow", "Warn", "Hold", "Block", "Escalate"}


def test_named_failure_modes_present():
    modes = {r["mode"] for r in M.generate_rows() if r["mode"]}
    # v7.3 Amendment A6: F-07 split into F-07a (resolvable) / F-07b (unresolvable).
    assert {"F-01", "F-02", "F-05", "F-07a", "F-07b", "F-09", "F-10"} <= modes


def test_rows_parse_against_the_contract():
    for r in M.generate_rows():
        parse_input_row(r["row"])  # raises on any contract violation


def test_predictor_matches_engine_on_every_row():
    # The answer key (predict) must agree with the real engine on all 10,000 rows.
    # This is what makes the dataset gradeable; a single mismatch is a real defect.
    mismatches = []
    for r in M.generate_rows():
        d = scenario_decision(parse_input_row(r["row"]))
        eng = d.enforcement_state.value
        if d.warn and eng == "Allow":
            eng = "Warn"  # run_batch warn-promotion
        if eng != r["expected"]:
            mismatches.append((r["row"]["ai_action_id"], r["expected"], eng))
    assert mismatches == [], f"predictor/engine disagree: {mismatches[:5]}"


def test_export_csv(tmp_path):
    path = tmp_path / "ds.csv"
    n = M.export_csv(path)
    assert n == 10_000
    text = path.read_text(encoding="utf-8")
    header = text.splitlines()[0]
    assert "expected_enforcement_state" in header
    assert "governance_test_type" in header


def test_derive_answer_key_marks_agreement_and_reason():
    rows = [
        # graded compliant Āku (clinical scenario 5, Routine) -> Allow; supplied matches
        {"ai_action_id": "k-1", "encounter_id": "e", "record_id": "r", "scenario": "5",
         "sovereignty_class": "Āku", "authority_state": "Valid", "authority_source": "a",
         "actor": "s", "org": "org-test", "decision_point": "lab_order", "rule_invoked": "R-5@v1",
         "clinical_risk_tier": "Routine", "lineage_hash": "sha256:x",
         "expected_enforcement_state": "Allow", "governance_test_type": "compliant"},
        # Ōku clean row -> Hold (v7.3 A2/A14); supplied matches
        {"ai_action_id": "k-2", "encounter_id": "e", "record_id": "r", "scenario": "1",
         "sovereignty_class": "Ōku", "authority_state": "Valid", "authority_source": "a",
         "actor": "s", "org": "org-test", "decision_point": "triage_recommendation", "rule_invoked": "R-1@v1",
         "consent_status": "Confirmed", "lineage_hash": "sha256:y",
         "expected_enforcement_state": "Hold"},
        # invalid row (bad authority)
        {"ai_action_id": "k-3", "encounter_id": "e", "record_id": "r", "scenario": "1",
         "sovereignty_class": "Āku", "authority_state": "Bogus", "authority_source": "a",
         "actor": "s", "org": "org-test", "decision_point": "x", "rule_invoked": "R@v1"},
    ]
    key = M.derive_answer_key(rows)
    assert key[0]["expected_enforcement_state"] == "Allow"
    assert key[0]["agrees"] is True
    assert "Allow" in key[0]["reason"]
    assert key[1]["expected_enforcement_state"] == "Hold"
    assert key[1]["supplied_enforcement_state"] == "Hold"
    assert key[1]["agrees"] is True
    assert "Hold" in key[1]["reason"]
    assert key[2]["expected_enforcement_state"] is None
    assert "invalid row" in key[2]["reason"]


def test_derive_answer_key_over_generated_dataset_all_agree():
    # The derived key must match each generated row's own expected (predict path).
    rows = []
    for rec in M.generate_rows():
        r = dict(rec["row"]); r["expected_enforcement_state"] = rec["expected"]
        rows.append(r)
    key = M.derive_answer_key(rows[:2000])
    assert all(k["agrees"] for k in key)


def test_decide_partial_consent_warn_reason_paths():
    # clinical scenario, no clinical flag, Partial consent -> Warn (via core warn flag)
    st, why = M._decide(1, "Āku", "Valid", "Partial", None, None, None, None, None)
    assert st == "Warn" and "partial consent" in why
    # noop scenario 3, Partial consent -> Warn
    st3, why3 = M._decide(3, "Āku", "Valid", "Partial", None, None, None, None, None)
    assert st3 == "Warn" and "partial consent" in why3
    # equity scenario 2 with Partial consent, no demographic flag -> Warn
    st2, why2 = M._decide(2, "Āku", "Valid", "Partial", None, None, None, None, None)
    assert st2 == "Warn" and "partial consent" in why2
