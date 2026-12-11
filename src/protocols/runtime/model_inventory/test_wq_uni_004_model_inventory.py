"""
Tests for the Model Inventory Layer — WQ-UNI-004.

Covers:
- Schema construction and immutability (ModelRecord frozen dataclass)
- ModelInventoryStore: register, get, list_active, deprecate, retire
- ModelVersionTracker: record_version, get_history, is_current
- Error paths: duplicate registration, invalid status transitions
"""
# WQ-UNI-004
from __future__ import annotations

import pytest

from src.protocols.runtime.model_inventory.schema import ModelRecord, ModelStatus, RiskTier
from src.protocols.runtime.model_inventory.store import ModelInventoryStore
from src.protocols.runtime.model_inventory.version_tracker import ModelVersionTracker

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

REGISTERED_AT = "2026-04-14T00:00:00Z"


def make_record(
    model_id: str = "openai/gpt-4o",
    name: str = "GPT-4o",
    provider: str = "OpenAI",
    version: str = "2024-05-13",
    registered_at: str = REGISTERED_AT,
    risk_tier: RiskTier = RiskTier.HIGH,
    frameworks: list[str] | None = None,
    status: ModelStatus = ModelStatus.ACTIVE,
) -> ModelRecord:
    return ModelRecord(
        model_id=model_id,
        name=name,
        provider=provider,
        version=version,
        registered_at=registered_at,
        risk_tier=risk_tier,
        frameworks=frameworks if frameworks is not None else ["EU-AI-Act"],
        status=status,
    )


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------


class TestModelRecord:
    def test_construction(self) -> None:
        record = make_record()
        assert record.model_id == "openai/gpt-4o"
        assert record.risk_tier is RiskTier.HIGH
        assert record.status is ModelStatus.ACTIVE

    def test_frozen(self) -> None:
        record = make_record()
        with pytest.raises((AttributeError, TypeError)):
            record.status = ModelStatus.DEPRECATED  # type: ignore[misc]

    def test_risk_tier_values(self) -> None:
        assert RiskTier.HIGH.value == "high"
        assert RiskTier.MEDIUM.value == "medium"
        assert RiskTier.LOW.value == "low"

    def test_model_status_values(self) -> None:
        assert ModelStatus.ACTIVE.value == "active"
        assert ModelStatus.DEPRECATED.value == "deprecated"
        assert ModelStatus.RETIRED.value == "retired"

    def test_frameworks_list(self) -> None:
        record = make_record(frameworks=["EU-AI-Act", "NIST-RMF"])
        assert record.frameworks == ["EU-AI-Act", "NIST-RMF"]


# ---------------------------------------------------------------------------
# Store tests
# ---------------------------------------------------------------------------


class TestModelInventoryStore:
    def setup_method(self) -> None:
        self.store = ModelInventoryStore()

    def test_register_and_get(self) -> None:
        record = make_record()
        self.store.register(record)
        retrieved = self.store.get("openai/gpt-4o")
        assert retrieved == record

    def test_get_missing_returns_none(self) -> None:
        assert self.store.get("nonexistent/model") is None

    def test_duplicate_registration_raises(self) -> None:
        self.store.register(make_record())
        with pytest.raises(ValueError, match="already registered"):
            self.store.register(make_record())

    def test_list_active_returns_only_active(self) -> None:
        self.store.register(make_record(model_id="m1"))
        self.store.register(make_record(model_id="m2"))
        self.store.register(make_record(model_id="m3"))
        self.store.deprecate("m2")
        active_ids = {r.model_id for r in self.store.list_active()}
        assert active_ids == {"m1", "m3"}

    def test_list_active_empty(self) -> None:
        assert self.store.list_active() == []

    def test_deprecate_active_model(self) -> None:
        self.store.register(make_record())
        self.store.deprecate("openai/gpt-4o")
        assert self.store.get("openai/gpt-4o").status is ModelStatus.DEPRECATED

    def test_deprecate_non_active_raises(self) -> None:
        self.store.register(make_record())
        self.store.deprecate("openai/gpt-4o")
        with pytest.raises(ValueError, match="Cannot deprecate"):
            self.store.deprecate("openai/gpt-4o")

    def test_deprecate_missing_raises(self) -> None:
        with pytest.raises(KeyError):
            self.store.deprecate("ghost/model")

    def test_retire_active_model_rejected(self) -> None:
        """ACTIVE→RETIRED is not allowed; must deprecate first."""
        self.store.register(make_record())
        with pytest.raises(ValueError, match="Cannot retire"):
            self.store.retire("openai/gpt-4o")

    def test_retire_deprecated_model(self) -> None:
        self.store.register(make_record())
        self.store.deprecate("openai/gpt-4o")
        self.store.retire("openai/gpt-4o")
        assert self.store.get("openai/gpt-4o").status is ModelStatus.RETIRED

    def test_retire_already_retired_raises(self) -> None:
        self.store.register(make_record())
        self.store.deprecate("openai/gpt-4o")
        self.store.retire("openai/gpt-4o")
        with pytest.raises(ValueError, match="already retired"):
            self.store.retire("openai/gpt-4o")

    def test_retire_missing_raises(self) -> None:
        with pytest.raises(KeyError):
            self.store.retire("ghost/model")

    def test_retired_not_in_list_active(self) -> None:
        self.store.register(make_record())
        self.store.deprecate("openai/gpt-4o")
        self.store.retire("openai/gpt-4o")
        assert self.store.list_active() == []


# ---------------------------------------------------------------------------
# Version tracker tests
# ---------------------------------------------------------------------------


class TestModelVersionTracker:
    def setup_method(self) -> None:
        self.tracker = ModelVersionTracker()

    def test_record_and_get_history(self) -> None:
        self.tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z")
        self.tracker.record_version("m1", "1.1", "2026-02-01T00:00:00Z")
        assert self.tracker.get_history("m1") == ["1.0", "1.1"]

    def test_get_history_unknown_model(self) -> None:
        assert self.tracker.get_history("unknown") == []

    def test_is_current_true(self) -> None:
        self.tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z")
        self.tracker.record_version("m1", "2.0", "2026-03-01T00:00:00Z")
        assert self.tracker.is_current("m1", "2.0") is True

    def test_is_current_false_old_version(self) -> None:
        self.tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z")
        self.tracker.record_version("m1", "2.0", "2026-03-01T00:00:00Z")
        assert self.tracker.is_current("m1", "1.0") is False

    def test_is_current_no_history(self) -> None:
        assert self.tracker.is_current("unknown", "1.0") is False

    def test_multiple_models_independent(self) -> None:
        self.tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z")
        self.tracker.record_version("m2", "3.0", "2026-01-01T00:00:00Z")
        assert self.tracker.is_current("m1", "1.0") is True
        assert self.tracker.is_current("m2", "3.0") is True
        assert self.tracker.get_history("m1") == ["1.0"]
        assert self.tracker.get_history("m2") == ["3.0"]

    def test_history_order_preserved(self) -> None:
        versions = ["0.1", "0.2", "1.0", "1.1", "2.0"]
        for i, v in enumerate(versions):
            self.tracker.record_version("m1", v, f"2026-0{i+1}-01T00:00:00Z")
        assert self.tracker.get_history("m1") == versions


# ---------------------------------------------------------------------------
# WQ-UNI-3151 — version_hash + lookup_by_hash + is_current_hash
# ---------------------------------------------------------------------------


class TestVersionHashIntegration:
    """WQ-UNI-3151: ModelRecord.version_hash, store.lookup_by_hash,
    store.update_version_hash, ModelVersionTracker.is_current_hash."""

    def test_record_default_hash_is_none(self) -> None:
        record = make_record()
        assert record.version_hash is None

    def test_record_with_hash(self) -> None:
        record = ModelRecord(
            model_id="m1",
            name="m1",
            provider="p",
            version="1",
            registered_at=REGISTERED_AT,
            risk_tier=RiskTier.LOW,
            frameworks=[],
            status=ModelStatus.ACTIVE,
            version_hash="abc123",
        )
        assert record.version_hash == "abc123"

    def test_lookup_by_hash_found(self) -> None:
        store = ModelInventoryStore()
        store.register(make_record(model_id="m1"))
        store.update_version_hash("m1", "deadbeef")
        result = store.lookup_by_hash("deadbeef")
        assert result is not None
        assert result.model_id == "m1"

    def test_lookup_by_hash_missing(self) -> None:
        store = ModelInventoryStore()
        store.register(make_record(model_id="m1"))
        assert store.lookup_by_hash("nope") is None

    def test_lookup_by_hash_none_returns_none(self) -> None:
        store = ModelInventoryStore()
        store.register(make_record(model_id="m1"))  # version_hash is None
        # Searching for None must NOT match a record whose hash is None.
        assert store.lookup_by_hash(None) is None

    def test_lookup_by_hash_empty_string_returns_none(self) -> None:
        store = ModelInventoryStore()
        store.register(make_record(model_id="m1"))
        assert store.lookup_by_hash("") is None

    def test_update_version_hash_replaces(self) -> None:
        store = ModelInventoryStore()
        store.register(make_record(model_id="m1"))
        new = store.update_version_hash("m1", "h1")
        assert new.version_hash == "h1"
        assert store.get("m1").version_hash == "h1"

    def test_update_version_hash_missing_raises(self) -> None:
        store = ModelInventoryStore()
        with pytest.raises(KeyError):
            store.update_version_hash("ghost", "h1")

    def test_record_version_with_hash(self) -> None:
        tracker = ModelVersionTracker()
        tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z", hash="h1")
        assert tracker.is_current_hash("m1", "h1") is True

    def test_is_current_hash_no_history(self) -> None:
        tracker = ModelVersionTracker()
        assert tracker.is_current_hash("unknown", "h1") is False

    def test_is_current_hash_latest_has_no_hash(self) -> None:
        tracker = ModelVersionTracker()
        tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z")  # no hash
        assert tracker.is_current_hash("m1", "h1") is False

    def test_is_current_hash_mismatch(self) -> None:
        tracker = ModelVersionTracker()
        tracker.record_version("m1", "1.0", "2026-01-01T00:00:00Z", hash="h1")
        tracker.record_version("m1", "2.0", "2026-02-01T00:00:00Z", hash="h2")
        assert tracker.is_current_hash("m1", "h1") is False
        assert tracker.is_current_hash("m1", "h2") is True
