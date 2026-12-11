"""WQ-HARNESS-01 — Action-boundary taxonomy tests.

The taxonomy is a CLOSED enum + pure data table. No inference logic here
(that is the D1.2 classifier). Extension requires a WQ item.
"""
from __future__ import annotations

import dataclasses

import pytest

from src.protocols.runtime.discovery.action_taxonomy import (
    ACTION_CLASS_SIGNALS,
    ActionClass,
    ActionClassSpec,
)


EXPECTED_CLASSES = [
    "generate",
    "recommend",
    "decide",
    "move_data",
    "trigger_workflow",
    "score_rank",
    "approve_deny",
    "external_tool_call",
]


class TestClosedEnum:
    def test_exactly_the_eight_adr_classes(self):
        assert sorted(e.value for e in ActionClass) == sorted(EXPECTED_CLASSES)

    def test_str_enum_values_are_explicit_strings(self):
        for e in ActionClass:
            assert isinstance(e.value, str)
            assert e == e.value  # str-enum equality

    def test_decide_and_approve_deny_are_distinct(self):
        # ADR open-question resolution: regulatory framing differs.
        assert ActionClass.decide != ActionClass.approve_deny


class TestSignalsTable:
    def test_every_class_has_a_spec(self):
        assert set(ACTION_CLASS_SIGNALS) == set(ActionClass)

    def test_spec_definitions_non_empty(self):
        for spec in ACTION_CLASS_SIGNALS.values():
            assert spec.definition.strip()

    def test_every_class_has_at_least_one_observable_signal(self):
        for spec in ACTION_CLASS_SIGNALS.values():
            assert len(spec.inference_signals) >= 1
            for signal in spec.inference_signals:
                assert signal.strip()

    def test_signals_name_concrete_observable_sources(self):
        # Each signal must reference a concrete field/source so the D1.2
        # classifier can route low-confidence cases to the D0.3 gate.
        observable_markers = (
            "agent_type", "endpoint", "metadata", "config", "iam",
            "credential", "scope", "binding", "schema", "tool", "api",
            "queue", "webhook", "review", "egress", "score",
        )
        for cls, spec in ACTION_CLASS_SIGNALS.items():
            for signal in spec.inference_signals:
                assert any(m in signal.lower() for m in observable_markers), (
                    f"{cls.value}: signal {signal!r} names no observable source"
                )

    def test_spec_is_frozen(self):
        spec = ACTION_CLASS_SIGNALS[ActionClass.generate]
        with pytest.raises(dataclasses.FrozenInstanceError):
            spec.definition = "tampered"

    def test_spec_to_dict_round_trip(self):
        d = ACTION_CLASS_SIGNALS[ActionClass.move_data].to_dict()
        assert d["action_class"] == "move_data"
        assert d["definition"]
        assert isinstance(d["inference_signals"], list)


class TestSpecValidation:
    def test_empty_definition_rejected(self):
        with pytest.raises(ValueError, match="definition"):
            ActionClassSpec(
                action_class=ActionClass.generate,
                definition="",
                inference_signals=("endpoint returns completions",),
            )

    def test_zero_signals_rejected(self):
        with pytest.raises(ValueError, match="inference_signals"):
            ActionClassSpec(
                action_class=ActionClass.generate,
                definition="emits text only",
                inference_signals=(),
            )
