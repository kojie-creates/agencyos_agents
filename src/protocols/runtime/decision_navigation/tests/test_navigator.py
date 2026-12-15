"""Tests for WQ-UNI-040 Decision Navigation Layer."""

import pytest
from src.protocols.runtime.decision_navigation.navigator import (
    DecisionNavigationResult,
    NavigationContext,
    NavigationError,
    NavigationPathway,
    NavigationStep,
    generate_navigation,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

WINDOW = ("2026-04-14T00:00:00Z", "2026-04-14T23:59:59Z")


def make_ctx(
    decision_id: str = "decision-abc-123",
    decision_outcome: str = "block",
    regulation_ids: list[str] | None = None,
    entity_type: str = "data_subject",
    context_metadata: dict | None = None,
    window_start: str = WINDOW[0],
    window_end: str = WINDOW[1],
) -> NavigationContext:
    return NavigationContext(
        decision_id=decision_id,
        decision_outcome=decision_outcome,
        regulation_ids=regulation_ids if regulation_ids is not None else ["GDPR"],
        entity_type=entity_type,
        context_metadata=context_metadata or {},
        window_start=window_start,
        window_end=window_end,
    )


# ---------------------------------------------------------------------------
# 1. Result structure and types
# ---------------------------------------------------------------------------

def test_returns_decision_navigation_result():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    assert isinstance(result, DecisionNavigationResult)


def test_result_decision_id_matches_context():
    ctx = make_ctx(decision_id="test-decision-001")
    result = generate_navigation(ctx)
    assert result.decision_id == "test-decision-001"


def test_result_has_navigation_id():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    assert result.navigation_id and len(result.navigation_id) > 0


def test_result_has_generated_at():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    assert "2026" in result.generated_at or result.generated_at.startswith("20")


def test_pathways_is_tuple():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    assert isinstance(result.pathways, tuple)


# ---------------------------------------------------------------------------
# 2. Pathway content — GDPR block / data_subject
# ---------------------------------------------------------------------------

def test_gdpr_block_data_subject_produces_appeal_and_escalation():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="data_subject")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "appeal" in pathway_types
    assert "escalation" in pathway_types


def test_each_pathway_has_regulation_id():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"])
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert pathway.regulation_id == "GDPR"


def test_each_pathway_has_entity_type():
    ctx = make_ctx(entity_type="data_subject")
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert pathway.entity_type == "data_subject"


def test_each_step_has_non_empty_action():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        for step in pathway.steps:
            assert step.action and len(step.action) > 0


def test_each_step_has_non_empty_owner():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        for step in pathway.steps:
            assert step.owner and len(step.owner) > 0


def test_steps_are_sequenced_from_one():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert pathway.steps[0].sequence == 1


def test_steps_are_monotonically_increasing():
    ctx = make_ctx()
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        sequences = [s.sequence for s in pathway.steps]
        assert sequences == list(range(1, len(sequences) + 1))


# ---------------------------------------------------------------------------
# 3. Temporal context
# ---------------------------------------------------------------------------

def test_temporal_context_present_in_every_pathway():
    ctx = make_ctx(window_start="2026-04-14T00:00:00Z", window_end="2026-04-14T23:59:59Z")
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert "2026-04-14T00:00:00Z" in pathway.temporal_context
        assert "2026-04-14T23:59:59Z" in pathway.temporal_context


def test_temporal_context_format():
    ctx = make_ctx(window_start="2026-01-01T00:00:00Z", window_end="2026-01-31T23:59:59Z")
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert " / " in pathway.temporal_context


# ---------------------------------------------------------------------------
# 4. Multi-regulation
# ---------------------------------------------------------------------------

def test_multi_regulation_produces_pathways_for_each():
    ctx = make_ctx(
        decision_outcome="block",
        regulation_ids=["GDPR", "EU_AI_ACT"],
        entity_type="data_subject",
    )
    result = generate_navigation(ctx)
    regulation_ids_in_result = {p.regulation_id for p in result.pathways}
    assert "GDPR" in regulation_ids_in_result
    assert "EU_AI_ACT" in regulation_ids_in_result


def test_pathways_for_regulation_helper():
    ctx = make_ctx(
        decision_outcome="block",
        regulation_ids=["GDPR", "EU_AI_ACT"],
        entity_type="data_subject",
    )
    result = generate_navigation(ctx)
    gdpr_pathways = result.pathways_for_regulation("GDPR")
    assert len(gdpr_pathways) > 0
    assert all(p.regulation_id == "GDPR" for p in gdpr_pathways)


# ---------------------------------------------------------------------------
# 5. Operator pathways
# ---------------------------------------------------------------------------

def test_gdpr_block_operator_produces_compliance_and_remediation():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="operator")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "compliance_action" in pathway_types
    assert "remediation" in pathway_types


def test_eu_ai_act_block_operator_produces_compliance_and_remediation():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["EU_AI_ACT"], entity_type="operator")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "compliance_action" in pathway_types
    assert "remediation" in pathway_types


# ---------------------------------------------------------------------------
# 6. Third-party fallback
# ---------------------------------------------------------------------------

def test_third_party_gdpr_produces_escalation():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="third_party")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "escalation" in pathway_types


def test_third_party_eu_ai_act_produces_escalation():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["EU_AI_ACT"], entity_type="third_party")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "escalation" in pathway_types


# ---------------------------------------------------------------------------
# 7. Pass outcome
# ---------------------------------------------------------------------------

def test_pass_outcome_gdpr_operator_produces_compliance_action():
    ctx = make_ctx(decision_outcome="pass", regulation_ids=["GDPR"], entity_type="operator")
    result = generate_navigation(ctx)
    assert any(p.pathway_type == "compliance_action" for p in result.pathways)


def test_pass_outcome_gdpr_data_subject_produces_compliance_action():
    ctx = make_ctx(decision_outcome="pass", regulation_ids=["GDPR"], entity_type="data_subject")
    result = generate_navigation(ctx)
    assert any(p.pathway_type == "compliance_action" for p in result.pathways)


# ---------------------------------------------------------------------------
# 8. Degrade outcome
# ---------------------------------------------------------------------------

def test_degrade_gdpr_data_subject_produces_appeal_and_compliance():
    ctx = make_ctx(decision_outcome="degrade", regulation_ids=["GDPR"], entity_type="data_subject")
    result = generate_navigation(ctx)
    pathway_types = {p.pathway_type for p in result.pathways}
    assert "appeal" in pathway_types
    assert "compliance_action" in pathway_types


# ---------------------------------------------------------------------------
# 9. Error outcome
# ---------------------------------------------------------------------------

def test_error_gdpr_operator_produces_remediation():
    ctx = make_ctx(decision_outcome="error", regulation_ids=["GDPR"], entity_type="operator")
    result = generate_navigation(ctx)
    assert any(p.pathway_type == "remediation" for p in result.pathways)


# ---------------------------------------------------------------------------
# 10. Input validation — raises, never silently skips
# ---------------------------------------------------------------------------

def test_empty_decision_id_raises_value_error():
    ctx = make_ctx(decision_id="")
    with pytest.raises(ValueError, match="decision_id"):
        generate_navigation(ctx)


def test_blank_decision_id_raises_value_error():
    ctx = make_ctx(decision_id="   ")
    with pytest.raises(ValueError, match="decision_id"):
        generate_navigation(ctx)


def test_empty_regulation_ids_raises_value_error():
    ctx = make_ctx(regulation_ids=[])
    with pytest.raises(ValueError, match="regulation_ids"):
        generate_navigation(ctx)


def test_blank_entity_type_raises_value_error():
    ctx = make_ctx(entity_type="")
    with pytest.raises(ValueError, match="entity_type"):
        generate_navigation(ctx)


def test_unknown_outcome_raises_navigation_error():
    ctx = make_ctx(decision_outcome="unknown_outcome")
    with pytest.raises(NavigationError):
        generate_navigation(ctx)


def test_unknown_regulation_raises_navigation_error():
    ctx = make_ctx(regulation_ids=["NONEXISTENT_REG"])
    with pytest.raises(NavigationError, match="NONEXISTENT_REG"):
        generate_navigation(ctx)


def test_unknown_entity_type_raises_navigation_error():
    ctx = make_ctx(entity_type="unknown_entity")
    with pytest.raises(NavigationError):
        generate_navigation(ctx)


def test_partial_unknown_regulation_raises_not_skips():
    """If one regulation is unknown, raise rather than silently skip it."""
    ctx = make_ctx(
        decision_outcome="block",
        regulation_ids=["GDPR", "NONEXISTENT"],
        entity_type="data_subject",
    )
    with pytest.raises(NavigationError, match="NONEXISTENT"):
        generate_navigation(ctx)


# ---------------------------------------------------------------------------
# 11. Determinism
# ---------------------------------------------------------------------------

def test_deterministic_coverage_pct():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="data_subject")
    r1 = generate_navigation(ctx)
    r2 = generate_navigation(ctx)
    # pathway types must be identical
    assert {p.pathway_type for p in r1.pathways} == {p.pathway_type for p in r2.pathways}


def test_deterministic_step_count():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="operator")
    r1 = generate_navigation(ctx)
    r2 = generate_navigation(ctx)
    step_counts_1 = sorted(len(p.steps) for p in r1.pathways)
    step_counts_2 = sorted(len(p.steps) for p in r2.pathways)
    assert step_counts_1 == step_counts_2


def test_deterministic_step_actions():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="data_subject")
    r1 = generate_navigation(ctx)
    r2 = generate_navigation(ctx)
    actions_1 = sorted(s.action for p in r1.pathways for s in p.steps)
    actions_2 = sorted(s.action for p in r2.pathways for s in p.steps)
    assert actions_1 == actions_2


# ---------------------------------------------------------------------------
# 12. Pathway IDs are unique
# ---------------------------------------------------------------------------

def test_pathway_ids_are_unique():
    ctx = make_ctx(
        decision_outcome="block",
        regulation_ids=["GDPR", "EU_AI_ACT"],
        entity_type="data_subject",
    )
    result = generate_navigation(ctx)
    ids = result.pathway_ids()
    assert len(ids) == len(set(ids))


def test_step_ids_are_unique():
    ctx = make_ctx(decision_outcome="block", regulation_ids=["GDPR"], entity_type="operator")
    result = generate_navigation(ctx)
    step_ids = [s.step_id for p in result.pathways for s in p.steps]
    assert len(step_ids) == len(set(step_ids))


# ---------------------------------------------------------------------------
# 13. Decision_id propagated to every pathway
# ---------------------------------------------------------------------------

def test_decision_id_propagated_to_all_pathways():
    ctx = make_ctx(
        decision_id="propagation-test-999",
        decision_outcome="block",
        regulation_ids=["GDPR", "EU_AI_ACT"],
        entity_type="data_subject",
    )
    result = generate_navigation(ctx)
    for pathway in result.pathways:
        assert pathway.decision_id == "propagation-test-999"
