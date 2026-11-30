import inspect
import json

from tools.pilot_proof import generate, run, warehouse


def test_run_cannot_reach_the_answer_key():
    src = inspect.getsource(run)
    assert "answer_key" not in src
    assert not hasattr(run, "open_answer_key")
    assert "answer_key" not in inspect.signature(run.run_proof).parameters


def _seed_inputs(tmp_path):
    inputs = tmp_path / "inputs.sqlite"
    ak = tmp_path / "ak.sqlite"
    generate.write_dataset(inputs, ak)
    return inputs


def test_run_writes_a_decision_and_receipt_per_row(tmp_path):
    inputs = _seed_inputs(tmp_path)
    evidence = tmp_path / "evidence.sqlite"
    n = run.run_proof(inputs, evidence, timestamp="2026-06-12T00:00:00+00:00")
    assert n == 1000
    ev = warehouse.connect(evidence)
    assert len(warehouse.read_decisions(ev)) == 1000
    receipts = ev.execute("SELECT receipt_json FROM trust_receipts").fetchall()
    assert len(receipts) == 1000
    one = json.loads(receipts[0]["receipt_json"])
    assert len(one) == 26


def test_run_output_passes_integrity(tmp_path):
    inputs = _seed_inputs(tmp_path)
    run.run_proof(inputs, tmp_path / "evidence.sqlite",
                  timestamp="2026-06-12T00:00:00+00:00")


def test_run_broken_chain_raises(tmp_path, monkeypatch):
    inputs = _seed_inputs(tmp_path)
    monkeypatch.setattr(run, "verify_lineage_chain", lambda receipts: 3)
    try:
        run.run_proof(inputs, tmp_path / "evidence.sqlite")
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "lineage" in str(e)


def test_run_bad_receipt_raises(tmp_path, monkeypatch):
    inputs = _seed_inputs(tmp_path)
    monkeypatch.setattr(run, "verify_receipt_integrity", lambda receipt: False)
    try:
        run.run_proof(inputs, tmp_path / "evidence.sqlite")
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "integrity" in str(e)
