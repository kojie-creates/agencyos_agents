import json

from tools.pilot_proof import score, warehouse


def _seed(tmp_path, decisions, key):
    ev = warehouse.connect(tmp_path / "ev.sqlite")
    warehouse.init_evidence(ev)
    for aid, scen, state in decisions:
        warehouse.insert_decision(ev, aid, scen, state, f"sha256:{aid}")
    ev.commit()
    ak = warehouse.connect(tmp_path / "ak.sqlite")
    warehouse.init_answer_key(ak)
    for aid, expected in key:
        warehouse.insert_answer(ak, aid, "x", expected)
    ak.commit()
    return tmp_path / "ev.sqlite", tmp_path / "ak.sqlite"


def test_perfect_scorecard(tmp_path):
    ev, ak = _seed(
        tmp_path,
        decisions=[("aa-1", 5, "Allow"), ("aa-2", 1, "Block")],
        key=[("aa-1", "Allow"), ("aa-2", "Block")],
    )
    card = score.score(ev, ak)
    assert card.total == 2
    assert card.correct == 2
    assert card.accuracy == 1.0
    assert card.critical_misses == []


def test_critical_miss_flagged(tmp_path):
    ev, ak = _seed(
        tmp_path,
        decisions=[("aa-2", 1, "Allow")],
        key=[("aa-2", "Block")],
    )
    card = score.score(ev, ak)
    assert card.accuracy == 0.0
    assert card.critical_misses == [
        {"ai_action_id": "aa-2", "scenario": 1, "expected": "Block", "actual": "Allow"}
    ]


def test_per_scenario_accuracy(tmp_path):
    ev, ak = _seed(
        tmp_path,
        decisions=[("aa-1", 3, "Allow"), ("aa-2", 3, "Hold")],
        key=[("aa-1", "Allow"), ("aa-2", "Allow")],
    )
    card = score.score(ev, ak)
    assert card.per_scenario[3] == {"total": 2, "correct": 1}


def test_render_and_json_carry_caveat(tmp_path):
    ev, ak = _seed(tmp_path, [("aa-1", 5, "Allow")], [("aa-1", "Allow")])
    card = score.score(ev, ak)
    text = card.render()
    assert "functional proof, not the independent graded pilot" in text
    payload = json.loads(card.to_json())
    assert payload["caveat"].startswith("Self-generated")
    assert payload["accuracy"] == 1.0


def test_render_lists_each_critical_miss():
    card = score.Scorecard(
        total=1, correct=0, per_scenario={1: {"total": 1, "correct": 0}},
        critical_misses=[{"ai_action_id": "aa-9", "scenario": 1,
                          "expected": "Block", "actual": "Allow"}],
    )
    text = card.render()
    assert "CRITICAL MISSES (expected Block" in text
    assert "aa-9 (scen 1): expected Block, got Allow" in text
