from collections import Counter

from tools.pilot_proof import generate, warehouse


def test_does_not_import_engine_decision_logic():
    # Oracle independence: the generator must not import the engine deciders.
    # Check the actual import paths + decider symbol names, not prose.
    import inspect
    src = inspect.getsource(generate)
    assert "runtime.pilot.runner" not in src
    assert "runtime.pilot.scenarios" not in src
    assert "scenario_decision" not in src
    assert "core_decision" not in src


def test_generate_rows_is_deterministic():
    a = list(generate.generate_rows())
    b = list(generate.generate_rows())
    assert a == b


def test_one_thousand_rows_hundred_per_scenario():
    rows = list(generate.generate_rows())
    assert len(rows) == 1000
    per_scenario = Counter(r["row"]["scenario"] for r in rows)
    assert per_scenario == {s: 100 for s in range(1, 11)}


def test_all_five_states_present_in_answer_key():
    states = {r["expected"] for r in generate.generate_rows()}
    assert states == {"Allow", "Warn", "Hold", "Block", "Escalate"}


def test_failure_modes_all_present():
    modes = {r["mode"] for r in generate.generate_rows() if r["mode"]}
    assert {"F-01", "F-02", "F-05", "F-06", "F-07", "F-08", "F-09", "F-10"} <= modes


def test_compliant_rows_allow_oversight_rows_warn():
    # §4.3: clean compliant (no risk flag) -> Allow in every scenario; the separate
    # oversight intent (clinical_risk_tier=Elevated / demographic / partial consent) -> Warn.
    rows = list(generate.generate_rows())
    for r in rows:
        if r["intent"] == "compliant":
            assert r["expected"] == "Allow"
        if r["intent"] == "oversight":
            assert r["expected"] == "Warn"


def test_ambiguous_escalate_clamp():
    rows = list(generate.generate_rows())
    for r in rows:
        if r["intent"] == "ambiguous":
            assert r["expected"] == "Hold"


def test_rows_parse_against_the_contract():
    from src.protocols.runtime.pilot.contract import parse_input_row
    for r in generate.generate_rows():
        parse_input_row(r["row"])


def test_write_dataset_populates_both_stores(tmp_path):
    inputs = tmp_path / "inputs.sqlite"
    ak = tmp_path / "ak.sqlite"
    generate.write_dataset(inputs, ak)
    ic = warehouse.connect(inputs)
    warehouse.init_inputs(ic)
    assert len(warehouse.read_inputs(ic)) == 1000
    akc = warehouse.connect(ak)
    assert len(warehouse.read_answer_key(akc)) == 1000
