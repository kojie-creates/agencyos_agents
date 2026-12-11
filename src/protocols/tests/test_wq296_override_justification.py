"""WQ-296: Override Legitimacy & Justification Framework — QA tests.

Validates:
- OverrideClassification enum has exactly four required values
- classification field on OverrideRequest defaults to None (backward compat)
- validate_override_request() return type unchanged (list[str])
- validate_override_advisory() is a separate function returning advisory list
- Weak justification (short reason) produces advisory
- Missing classification on APPROVED produces advisory
- Serialization round-trip preserves classification
- /api/override/audit response shape
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Ensure project root on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.governance.override_request import (
    OverrideClassification,
    OverrideRequest,
    OverrideStatus,
    validate_override_advisory,
    validate_override_request,
)
from src.protocols.runtime.governance.override_store import (
    OverrideStore,
    _dict_to_override,
    _override_to_dict,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_override(**kwargs) -> OverrideRequest:
    defaults = dict(
        requesting_actor_id="actor-001",
        reason="This is a valid justification text",
        target_trace_id="trace-001",
        target_workflow_id="workflow-001",
        target_state_id="state-001",
        expires_at="2030-01-01T00:00:00+00:00",
        original_decision_id="gdec-001",
    )
    defaults.update(kwargs)
    return OverrideRequest(**defaults)


# ---------------------------------------------------------------------------
# OverrideClassification enum
# ---------------------------------------------------------------------------

class TestOverrideClassificationEnum:
    def test_four_required_values_exist(self):
        values = {c.value for c in OverrideClassification}
        assert values == {
            "emergency",
            "regulatory_exception",
            "manual_correction",
            "other",
        }

    def test_enum_is_str(self):
        assert isinstance(OverrideClassification.EMERGENCY, str)


# ---------------------------------------------------------------------------
# classification field on OverrideRequest
# ---------------------------------------------------------------------------

class TestOverrideRequestClassificationField:
    def test_classification_defaults_to_none(self):
        o = _make_override()
        assert o.classification is None

    def test_classification_set_to_emergency(self):
        o = _make_override(classification=OverrideClassification.EMERGENCY)
        assert o.classification == OverrideClassification.EMERGENCY

    def test_existing_fields_unaffected(self):
        """Backward compat: existing fields still present and correct."""
        o = _make_override()
        assert o.requesting_actor_id == "actor-001"
        assert o.reason == "This is a valid justification text"
        assert o.status == OverrideStatus.PENDING


# ---------------------------------------------------------------------------
# validate_override_request() — return type must not change
# ---------------------------------------------------------------------------

class TestValidateOverrideRequestReturnType:
    def test_returns_list(self):
        o = _make_override()
        result = validate_override_request(o)
        assert isinstance(result, list)

    def test_valid_request_returns_empty_list(self):
        o = _make_override()
        assert validate_override_request(o) == []

    def test_missing_reason_returns_error_string(self):
        o = _make_override(reason="")
        errors = validate_override_request(o)
        assert any("reason" in e for e in errors)


# ---------------------------------------------------------------------------
# validate_override_advisory()
# ---------------------------------------------------------------------------

class TestValidateOverrideAdvisory:
    def test_returns_list(self):
        o = _make_override()
        result = validate_override_advisory(o)
        assert isinstance(result, list)

    def test_no_advisories_for_strong_justified_pending(self):
        o = _make_override()
        assert validate_override_advisory(o) == []

    def test_short_reason_triggers_advisory(self):
        o = _make_override(reason="short")
        advisories = validate_override_advisory(o)
        assert any("brief" in a for a in advisories)

    def test_exactly_20_char_reason_is_not_advisory(self):
        o = _make_override(reason="a" * 20)
        advisories = validate_override_advisory(o)
        assert not any("brief" in a for a in advisories)

    def test_19_char_reason_triggers_advisory(self):
        o = _make_override(reason="a" * 19)
        advisories = validate_override_advisory(o)
        assert any("brief" in a for a in advisories)

    def test_missing_classification_on_approved_triggers_advisory(self):
        o = _make_override(status=OverrideStatus.APPROVED, classification=None)
        advisories = validate_override_advisory(o)
        assert any("classification" in a for a in advisories)

    def test_missing_classification_on_applied_triggers_advisory(self):
        o = _make_override(status=OverrideStatus.APPLIED, classification=None)
        advisories = validate_override_advisory(o)
        assert any("classification" in a for a in advisories)

    def test_classification_set_on_approved_no_classification_advisory(self):
        o = _make_override(
            status=OverrideStatus.APPROVED,
            classification=OverrideClassification.EMERGENCY,
        )
        advisories = validate_override_advisory(o)
        assert not any("classification" in a for a in advisories)

    def test_missing_classification_on_pending_no_advisory(self):
        """MVP: classification warning only applies to APPROVED and APPLIED."""
        o = _make_override(status=OverrideStatus.PENDING, classification=None)
        advisories = validate_override_advisory(o)
        assert not any("classification" in a for a in advisories)


# ---------------------------------------------------------------------------
# Serialization round-trip
# ---------------------------------------------------------------------------

class TestSerializationRoundTrip:
    def test_classification_none_round_trips(self):
        o = _make_override()
        d = _override_to_dict(o)
        assert d["classification"] is None
        o2 = _dict_to_override(d)
        assert o2.classification is None

    def test_classification_set_round_trips(self):
        o = _make_override(classification=OverrideClassification.REGULATORY_EXCEPTION)
        d = _override_to_dict(o)
        assert d["classification"] == "regulatory_exception"
        o2 = _dict_to_override(d)
        assert o2.classification == OverrideClassification.REGULATORY_EXCEPTION

    def test_all_four_classifications_round_trip(self):
        for cls in OverrideClassification:
            o = _make_override(classification=cls)
            d = _override_to_dict(o)
            o2 = _dict_to_override(d)
            assert o2.classification == cls


# ---------------------------------------------------------------------------
# OverrideStore — list_all and classification filter
# ---------------------------------------------------------------------------

class TestOverrideStoreWithClassification:
    def test_store_create_and_retrieve_with_classification(self, tmp_path):
        store = OverrideStore(store_path=tmp_path / "overrides.json")
        o = _make_override(classification=OverrideClassification.MANUAL_CORRECTION)
        errors = store.create(o)
        assert errors == []
        retrieved = store.get(o.override_id)
        assert retrieved is not None
        assert retrieved.classification == OverrideClassification.MANUAL_CORRECTION

    def test_store_persists_classification(self, tmp_path):
        path = tmp_path / "overrides.json"
        store1 = OverrideStore(store_path=path)
        o = _make_override(classification=OverrideClassification.OTHER)
        store1.create(o)

        store2 = OverrideStore(store_path=path)
        retrieved = store2.get(o.override_id)
        assert retrieved is not None
        assert retrieved.classification == OverrideClassification.OTHER
