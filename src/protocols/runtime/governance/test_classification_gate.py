"""WQ-UNI-3543 — Tests for classification_gate."""
from __future__ import annotations

import pytest
from src.protocols.runtime.governance.classification_gate import (
    classify_governed_input,
    ensure_classified,
    ClassificationResult,
)
from src.protocols.runtime.governance.data_classification import DataClassification


def test_classify_governed_input_creates_classification():
    result = classify_governed_input("test raw input")
    assert result.classified is True
    assert result.classified_input.classification == DataClassification.INTERNAL
    assert result.classified_input.source == "user_submission"
    assert result.classified_input.classified_by == "classification_gate"


def test_classify_governed_input_hashes_raw_value():
    r1 = classify_governed_input("hello")
    r2 = classify_governed_input("hello")
    assert r1.classified_input.input_ref == r2.classified_input.input_ref
    r3 = classify_governed_input("world")
    assert r1.classified_input.input_ref != r3.classified_input.input_ref


def test_classify_governed_input_never_stores_raw_value():
    result = classify_governed_input("secret data")
    d = result.classified_input.to_dict()
    assert "secret data" not in d["input_ref"]
    assert len(d["input_ref"]) == 64  # SHA-256 hex


def test_classify_governed_input_creates_lineage():
    result = classify_governed_input("test")
    assert result.lineage is not None
    assert result.lineage.input_ref == result.classified_input.input_ref
    assert result.lineage.usage_context == "intake"
    assert result.lineage.classification == DataClassification.INTERNAL


def test_classify_governed_input_custom_source():
    result = classify_governed_input("test", source="external_feed",
                                     classified_by="test_runner")
    assert result.classified_input.source == "external_feed"
    assert result.classified_input.classified_by == "test_runner"


def test_classify_governed_input_custom_classification():
    result = classify_governed_input("test",
                                     classification=DataClassification.REGULATED)
    assert result.classified_input.classification == DataClassification.REGULATED
    assert result.lineage.classification == DataClassification.REGULATED


def test_ensure_classified_defaults_to_internal():
    result = ensure_classified("any input")
    assert result.classified_input.classification == DataClassification.INTERNAL


def test_classification_result_to_dict():
    result = classify_governed_input("test")
    d = result.to_dict()
    assert d["classified"] is True
    assert d["classification"] == "internal"
    assert d["source"] == "user_submission"
    assert d["classified_by"] == "classification_gate"
    assert "classified_at" in d
    assert "lineage_id" in d
    assert d["usage_context"] == "intake"
    # Never exposes raw value
    assert "raw_input" not in d
    assert "raw" not in d
    assert "value" not in d


def test_classify_different_inputs_produce_different_refs():
    r1 = classify_governed_input("input A")
    r2 = classify_governed_input("input B")
    assert r1.classified_input.input_ref != r2.classified_input.input_ref
    assert r1.lineage.lineage_id != r2.lineage.lineage_id
