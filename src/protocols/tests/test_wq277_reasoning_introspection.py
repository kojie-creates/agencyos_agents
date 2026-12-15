"""Tests for WQ-277: Model Reasoning Introspection Layer."""
import pytest
from src.protocols.runtime.reasoning.schema import ModelReasoning
from src.protocols.runtime.reasoning.config import ReasoningConfig
from src.protocols.runtime.reasoning.capturer import ReasoningCapturer
from src.protocols.runtime.reasoning.redactor import ReasoningRedactor
from src.protocols.runtime.reasoning.store import ReasoningStore
from src.protocols.runtime.reasoning.api import ReasoningAPI


def make_capturer(enabled=True, redact=True):
    return ReasoningCapturer(ReasoningConfig(enabled=enabled, redact_raw_output=redact))


class TestCapture:
    def test_capture_with_full_signals(self):
        cap = make_capturer()
        r = cap.capture(
            decision_id="dec-001",
            tool_calls=[{"name": "check_policy", "args": {}}],
            model_metadata={"model_name": "gpt-4", "provider": "openai", "version": "1.0"},
            reasoning_summary="Policy check passed",
            confidence_score=0.95,
        )
        assert r is not None
        assert r.decision_id == "dec-001"
        assert r.reasoning_summary == "Policy check passed"
        assert r.confidence_score == 0.95
        assert len(r.tool_calls) == 1
        assert r.redacted is False

    def test_fallback_summarize(self):
        cap = make_capturer()
        summary = cap.fallback_summarize(
            [{"name": "eval_rule"}, {"name": "check_boundary"}],
            decision_outcome="approved"
        )
        assert "eval_rule" in summary
        assert "approved" in summary

    def test_disabled_returns_none(self):
        cap = make_capturer(enabled=False)
        r = cap.capture(decision_id="dec-002")
        assert r is None

    def test_non_blocking_on_bad_input(self):
        cap = make_capturer()
        r = cap.capture()
        assert r is not None


class TestRedaction:
    def test_redact_strips_intermediate_outputs(self):
        cap = make_capturer(redact=False)
        r = cap.capture(
            intermediate_outputs=[{"step": "raw thinking"}],
            reasoning_summary="Test",
        )
        redactor = ReasoningRedactor()
        config = ReasoningConfig(redact_raw_output=True)
        redacted = redactor.redact(r, config)
        assert redacted.intermediate_outputs == ()
        assert redacted.redacted is True

    def test_redact_filters_metadata_keys(self):
        cap = make_capturer(redact=False)
        r = cap.capture(
            model_metadata={"model_name": "x", "secret_key": "HIDDEN", "provider": "y"},
            reasoning_summary="Test",
        )
        redactor = ReasoningRedactor()
        config = ReasoningConfig(redact_raw_output=True, allowed_metadata_keys=["model_name", "provider", "version"])
        redacted = redactor.redact(r, config)
        assert "secret_key" not in redacted.model_metadata
        assert "model_name" in redacted.model_metadata

    def test_no_raw_cot_fields(self):
        fields = ModelReasoning.__dataclass_fields__.keys()
        assert "chain_of_thought" not in fields
        assert "raw_reasoning" not in fields


class TestStore:
    def test_store_and_retrieve_by_decision(self):
        cap = make_capturer()
        store = ReasoningStore()
        r = cap.capture(decision_id="dec-003", reasoning_summary="test")
        store.append(r)
        retrieved = store.get_by_decision("dec-003")
        assert retrieved is not None
        assert retrieved.reasoning_id == r.reasoning_id

    def test_missing_decision_returns_none(self):
        store = ReasoningStore()
        assert store.get_by_decision("nonexistent") is None


class TestAPI:
    def test_api_returns_dict_with_decision_id(self):
        cap = make_capturer()
        store = ReasoningStore()
        r = cap.capture(decision_id="dec-004", reasoning_summary="API test")
        store.append(r)
        api = ReasoningAPI(store, ReasoningConfig(redact_raw_output=False))
        result = api.get_reasoning_by_decision("dec-004")
        assert result is not None
        assert result["decision_id"] == "dec-004"

    def test_api_redacts_when_configured(self):
        cap = make_capturer(redact=False)
        store = ReasoningStore()
        r = cap.capture(
            decision_id="dec-005",
            intermediate_outputs=[{"raw": "sensitive"}],
            reasoning_summary="Test",
        )
        store.append(r)
        api = ReasoningAPI(store, ReasoningConfig(redact_raw_output=True))
        result = api.get_reasoning_by_decision("dec-005")
        assert result["intermediate_outputs"] == []
        assert result["redacted"] is True

    def test_api_returns_none_for_unknown_decision(self):
        store = ReasoningStore()
        api = ReasoningAPI(store)
        assert api.get_reasoning_by_decision("no-such-id") is None


def test_reasoning_carries_rule_reference():
    store = ReasoningStore()
    r = ModelReasoning(
        reasoning_id="rid-rule-1",
        decision_id="did-rule-1",
        reasoning_summary="rule linkage test",
        confidence_score=0.9,
        tool_calls=({"name": "evaluate_rule", "rule_id": "R-TEST", "result": "PASS"},),
        intermediate_outputs=(),
        model_metadata={},
        redacted=False,
        captured_at="2026-04-12T00:00:00Z",
    )
    store.save(r)

    results = store.get_by_rule("R-TEST")
    assert len(results) == 1
    assert results[0].reasoning_id == "rid-rule-1"
    assert any(e.get("rule_id") == "R-TEST" for e in results[0].tool_calls)

    assert store.get_by_rule("R-ABSENT") == []
