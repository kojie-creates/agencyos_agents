from tools.pilot_proof import proof


def test_full_pipeline_grades_clean(tmp_path):
    card = proof.run_all(tmp_path, timestamp="2026-06-12T00:00:00+00:00")
    # The independent oracle and the engine are two encodings of v6.0; on this
    # deliberately-constructed dataset they must agree everywhere.
    assert card.total == 1000
    assert card.critical_misses == []
    assert card.accuracy == 1.0
    for s in range(1, 11):
        assert card.per_scenario[s]["total"] == 100
    assert (tmp_path / "scorecard.json").exists()


def test_rerun_overwrites_existing_stores(tmp_path):
    # Second run finds the prior .sqlite files and unlinks them for a clean run.
    proof.run_all(tmp_path, timestamp="2026-06-12T00:00:00+00:00")
    card = proof.run_all(tmp_path, timestamp="2026-06-12T00:00:00+00:00")
    assert card.total == 1000
    assert card.accuracy == 1.0
