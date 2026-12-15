"""
WQ-333 — Deep Input Validation & Semantic Guardrails

Tests verify:
  1. Semantic validation rules fire for semantically invalid inputs.
  2. Malformed-but-schema-valid inputs are rejected.
  3. Rejected input attempts are logged with actor_id, rule, and detail.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.semantic.validator import SemanticValidator, SemanticRejection
from src.protocols.runtime.semantic.rejection_log import SemanticRejectionLog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_validator(tmp_path, actor_id: str = "test-actor") -> tuple:
    log_path = str(tmp_path / "semantic_rejection_log.jsonl")
    log = SemanticRejectionLog(log_path=log_path)
    validator = SemanticValidator(actor_id=actor_id, rejection_log=log)
    return validator, log


# ---------------------------------------------------------------------------
# 1. Valid inputs pass without raising
# ---------------------------------------------------------------------------


class TestValidInputsPass:
    def test_simple_dict_passes(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        validator.validate({"action": "approve", "target": "rule-42"})

    def test_nested_dict_within_limit_passes(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        payload = {"a": {"b": {"c": {"d": "leaf"}}}}
        validator.validate(payload)

    def test_list_value_passes(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        validator.validate({"items": ["x", "y", "z"]})


# ---------------------------------------------------------------------------
# 2. Semantic rules fire for invalid inputs
# ---------------------------------------------------------------------------


class TestSemanticRejection:
    def test_empty_payload_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({})
        assert exc_info.value.rule == "empty_payload"

    def test_none_payload_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate(None)
        assert exc_info.value.rule == "empty_payload"

    def test_oversized_string_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        big = "x" * (validator.max_string_length + 1)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"field": big})
        assert exc_info.value.rule == "oversized_string"

    def test_disallowed_key_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"__proto__": "injected"})
        assert exc_info.value.rule == "disallowed_keys"

    def test_null_byte_in_string_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"cmd": "select * from users\x00--"})
        assert exc_info.value.rule == "null_bytes"

    def test_unicode_surrogates_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"text": "bad\uD800value"})
        assert exc_info.value.rule == "unicode_surrogates"

    def test_excessive_nesting_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        # Build a nesting depth of max + 2
        depth = validator.max_nesting_depth + 2
        payload: dict = {}
        node = payload
        for _ in range(depth):
            child: dict = {}
            node["child"] = child
            node = child
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate(payload)
        assert exc_info.value.rule == "excessive_nesting"

    def test_constructor_key_rejected(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"constructor": {"name": "Object"}})
        assert exc_info.value.rule == "disallowed_keys"


# ---------------------------------------------------------------------------
# 3. Rejected attempts are logged
# ---------------------------------------------------------------------------


class TestRejectionLogging:
    def test_rejection_logged_with_actor_id(self, tmp_path):
        validator, log = make_validator(tmp_path, actor_id="svc-a")
        with pytest.raises(SemanticRejection):
            validator.validate({})
        entries = log.get_entries()
        assert len(entries) == 1
        assert entries[0]["actor_id"] == "svc-a"

    def test_rejection_logged_with_rule(self, tmp_path):
        validator, log = make_validator(tmp_path)
        with pytest.raises(SemanticRejection):
            validator.validate({"__proto__": "x"})
        entries = log.get_entries()
        assert entries[0]["rule"] == "disallowed_keys"

    def test_rejection_logged_with_detail(self, tmp_path):
        validator, log = make_validator(tmp_path)
        with pytest.raises(SemanticRejection):
            validator.validate({"cmd": "bad\x00val"})
        entries = log.get_entries()
        assert "detail" in entries[0]
        assert entries[0]["detail"]  # non-empty

    def test_multiple_rejections_all_logged(self, tmp_path):
        validator, log = make_validator(tmp_path)
        for key in ["__proto__", "constructor", "prototype"]:
            with pytest.raises(SemanticRejection):
                validator.validate({key: "x"})
        entries = log.get_entries()
        assert len(entries) == 3

    def test_log_filterable_by_rule(self, tmp_path):
        validator, log = make_validator(tmp_path)
        with pytest.raises(SemanticRejection):
            validator.validate({})  # empty_payload
        with pytest.raises(SemanticRejection):
            validator.validate({"__proto__": "x"})  # disallowed_keys
        assert len(log.get_entries(rule="empty_payload")) == 1
        assert len(log.get_entries(rule="disallowed_keys")) == 1

    def test_log_filterable_by_actor_id(self, tmp_path):
        log_path = str(tmp_path / "log.jsonl")
        log = SemanticRejectionLog(log_path=log_path)
        v1 = SemanticValidator(actor_id="actor-1", rejection_log=log)
        v2 = SemanticValidator(actor_id="actor-2", rejection_log=log)
        with pytest.raises(SemanticRejection):
            v1.validate({})
        with pytest.raises(SemanticRejection):
            v2.validate({})
        assert len(log.get_entries(actor_id="actor-1")) == 1
        assert len(log.get_entries(actor_id="actor-2")) == 1

    def test_log_has_timestamp(self, tmp_path):
        validator, log = make_validator(tmp_path)
        with pytest.raises(SemanticRejection):
            validator.validate({})
        entries = log.get_entries()
        assert "timestamp" in entries[0]
        assert isinstance(entries[0]["timestamp"], float)
        assert entries[0]["timestamp"] > 0


# ---------------------------------------------------------------------------
# 4. Custom rule registration
# ---------------------------------------------------------------------------


class TestCustomRules:
    def test_custom_rule_fires(self, tmp_path):
        validator, log = make_validator(tmp_path)

        def no_debug_flag(payload):
            if payload.get("debug") is True:
                return "debug flag is not permitted in production payloads"
            return None

        validator.register_rule("no_debug_flag", no_debug_flag)

        with pytest.raises(SemanticRejection) as exc_info:
            validator.validate({"action": "run", "debug": True})
        assert exc_info.value.rule == "no_debug_flag"

    def test_custom_rule_pass_does_not_raise(self, tmp_path):
        validator, _ = make_validator(tmp_path)
        validator.register_rule("always_pass", lambda p: None)
        validator.validate({"action": "ok"})  # must not raise

    def test_custom_rule_rejection_is_logged(self, tmp_path):
        validator, log = make_validator(tmp_path)
        validator.register_rule("block_all", lambda p: "blocked by policy")
        with pytest.raises(SemanticRejection):
            validator.validate({"action": "anything"})
        entries = log.get_entries(rule="block_all")
        assert len(entries) == 1


# ---------------------------------------------------------------------------
# 5. No-log mode — rejection still raises even without a log
# ---------------------------------------------------------------------------


class TestNoLog:
    def test_rejection_raises_without_log(self):
        validator = SemanticValidator(actor_id="headless", rejection_log=None)
        with pytest.raises(SemanticRejection):
            validator.validate({})
