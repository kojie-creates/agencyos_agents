"""
Tests for WQ-UNI-155 — Intake Expectation Disclosure & Acceptance Engine.

Covers:
  - DisclosureItem dataclass is frozen
  - IntakeAcceptance dataclass is frozen
  - IntakeDisclosureEngine.register_disclosure() persists item
  - IntakeDisclosureEngine.record_acceptance() creates and persists record
  - IntakeDisclosureEngine.check_acceptance() returns correct boolean
  - IntakeDisclosureEngine.list_required_items() returns only required items
  - ip_hash handling (optional, can be None)
  - accepted_at is ISO8601 UTC format
  - Thread safety of store operations
  - All required items must be accepted for check_acceptance to return True
"""

from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError

from src.protocols.runtime.onboarding.intake_disclosure import (
    DisclosureItem,
    IntakeAcceptance,
    IntakeDisclosureEngine,
    IntakeDisclosureStore,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_store() -> IntakeDisclosureStore:
    return IntakeDisclosureStore()


def _make_engine() -> tuple[IntakeDisclosureEngine, IntakeDisclosureStore]:
    store = IntakeDisclosureStore()
    engine = IntakeDisclosureEngine(store)
    return engine, store


def _make_required_item(item_id: str = "item-001") -> DisclosureItem:
    return DisclosureItem(
        item_id=item_id,
        category="privacy",
        description="This is a required privacy disclosure.",
        required_acknowledgment=True,
    )


def _make_optional_item(item_id: str = "item-002") -> DisclosureItem:
    return DisclosureItem(
        item_id=item_id,
        category="terms",
        description="This is an optional terms disclosure.",
        required_acknowledgment=False,
    )


# ---------------------------------------------------------------------------
# Dataclass immutability tests
# ---------------------------------------------------------------------------

class TestDisclosureItemImmutability:

    def test_disclosure_item_is_frozen(self) -> None:
        item = _make_required_item()
        with pytest.raises(FrozenInstanceError):
            item.item_id = "modified"  # type: ignore[misc]

    def test_disclosure_item_all_fields_present(self) -> None:
        item = DisclosureItem(
            item_id="test-001",
            category="security",
            description="Security disclosure",
            required_acknowledgment=True,
        )
        assert item.item_id == "test-001"
        assert item.category == "security"
        assert item.description == "Security disclosure"
        assert item.required_acknowledgment is True


class TestIntakeAcceptanceImmutability:

    def test_intake_acceptance_is_frozen(self) -> None:
        acceptance = IntakeAcceptance(
            acceptance_id="acc-001",
            user_id="user-001",
            disclosed_items=["item-001"],
            accepted_at="2026-04-14T12:00:00Z",
            ip_hash=None,
        )
        with pytest.raises(FrozenInstanceError):
            acceptance.user_id = "modified"  # type: ignore[misc]

    def test_intake_acceptance_all_fields_present(self) -> None:
        acceptance = IntakeAcceptance(
            acceptance_id="acc-001",
            user_id="user-001",
            disclosed_items=["item-001", "item-002"],
            accepted_at="2026-04-14T12:00:00+00:00",
            ip_hash="sha256:abc123",
        )
        assert acceptance.acceptance_id == "acc-001"
        assert acceptance.user_id == "user-001"
        assert acceptance.disclosed_items == ["item-001", "item-002"]
        assert acceptance.accepted_at == "2026-04-14T12:00:00+00:00"
        assert acceptance.ip_hash == "sha256:abc123"

    def test_intake_acceptance_ip_hash_can_be_none(self) -> None:
        acceptance = IntakeAcceptance(
            acceptance_id="acc-001",
            user_id="user-001",
            disclosed_items=["item-001"],
            accepted_at="2026-04-14T12:00:00+00:00",
            ip_hash=None,
        )
        assert acceptance.ip_hash is None


# ---------------------------------------------------------------------------
# IntakeDisclosureEngine.register_disclosure
# ---------------------------------------------------------------------------

class TestRegisterDisclosure:

    def test_register_single_disclosure(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)
        retrieved = store.get_disclosure(item.item_id)
        assert retrieved is not None
        assert retrieved.item_id == item.item_id
        assert retrieved.category == item.category
        assert retrieved.description == item.description
        assert retrieved.required_acknowledgment == item.required_acknowledgment

    def test_register_multiple_disclosures(self) -> None:
        engine, store = _make_engine()
        item1 = _make_required_item("item-001")
        item2 = _make_optional_item("item-002")
        item3 = DisclosureItem(
            item_id="item-003",
            category="security",
            description="Security disclosure",
            required_acknowledgment=True,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)
        engine.register_disclosure(item3)

        assert store.get_disclosure("item-001") is not None
        assert store.get_disclosure("item-002") is not None
        assert store.get_disclosure("item-003") is not None
        assert len(store.list_all_disclosures()) == 3

    def test_register_overwrites_existing_same_item_id(self) -> None:
        engine, store = _make_engine()
        item1 = _make_required_item("item-001")
        item2 = DisclosureItem(
            item_id="item-001",
            category="updated",
            description="Updated description",
            required_acknowledgment=False,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        retrieved = store.get_disclosure("item-001")
        assert retrieved is not None
        assert retrieved.category == "updated"
        assert retrieved.required_acknowledgment is False


# ---------------------------------------------------------------------------
# IntakeDisclosureEngine.record_acceptance
# ---------------------------------------------------------------------------

class TestRecordAcceptance:

    def test_record_acceptance_creates_record(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        acceptance = engine.record_acceptance(
            user_id="user-001",
            item_ids=["item-001"],
            ip_hash=None,
        )

        assert acceptance.acceptance_id  # non-empty uuid
        assert acceptance.user_id == "user-001"
        assert acceptance.disclosed_items == ["item-001"]
        assert acceptance.accepted_at  # non-empty timestamp
        assert acceptance.ip_hash is None

    def test_record_acceptance_with_ip_hash(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        acceptance = engine.record_acceptance(
            user_id="user-001",
            item_ids=["item-001"],
            ip_hash="sha256:abc123def456",
        )

        assert acceptance.ip_hash == "sha256:abc123def456"

    def test_record_acceptance_persists_to_store(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        acceptance = engine.record_acceptance(
            user_id="user-001",
            item_ids=["item-001"],
            ip_hash=None,
        )

        acceptances = store.get_acceptances_by_user("user-001")
        assert len(acceptances) == 1
        assert acceptances[0].acceptance_id == acceptance.acceptance_id

    def test_record_acceptance_multiple_items(self) -> None:
        engine, store = _make_engine()
        item1 = _make_required_item("item-001")
        item2 = _make_optional_item("item-002")
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        acceptance = engine.record_acceptance(
            user_id="user-001",
            item_ids=["item-001", "item-002"],
            ip_hash=None,
        )

        assert acceptance.disclosed_items == ["item-001", "item-002"]

    def test_record_acceptance_generates_unique_ids(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        a1 = engine.record_acceptance("user-001", ["item-001"])
        a2 = engine.record_acceptance("user-001", ["item-001"])

        assert a1.acceptance_id != a2.acceptance_id

    def test_accepted_at_is_iso8601_utc(self) -> None:
        import re
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        acceptance = engine.record_acceptance("user-001", ["item-001"])

        # ISO8601 UTC format: YYYY-MM-DDTHH:MM:SS.ffffff+00:00 or similar
        iso_pattern = r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}'
        assert re.match(iso_pattern, acceptance.accepted_at) is not None


# ---------------------------------------------------------------------------
# IntakeDisclosureEngine.check_acceptance
# ---------------------------------------------------------------------------

class TestCheckAcceptance:

    def test_returns_false_before_any_acceptance(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        assert engine.check_acceptance("user-001") is False

    def test_returns_true_after_accepting_required_item(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        engine.record_acceptance("user-001", ["item-001"])

        assert engine.check_acceptance("user-001") is True

    def test_returns_true_when_no_required_items(self) -> None:
        engine, store = _make_engine()
        # Register only optional items
        item = _make_optional_item()
        engine.register_disclosure(item)

        # No required items means nothing to accept — should return True
        assert engine.check_acceptance("user-001") is True

    def test_returns_false_if_only_partial_acceptance(self) -> None:
        engine, store = _make_engine()
        item1 = DisclosureItem(
            item_id="item-001",
            category="privacy",
            description="First required disclosure",
            required_acknowledgment=True,
        )
        item2 = DisclosureItem(
            item_id="item-002",
            category="security",
            description="Second required disclosure",
            required_acknowledgment=True,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        # Accept only one of two required items
        engine.record_acceptance("user-001", ["item-001"])

        assert engine.check_acceptance("user-001") is False

    def test_returns_true_after_accepting_all_required_items(self) -> None:
        engine, store = _make_engine()
        item1 = DisclosureItem(
            item_id="item-001",
            category="privacy",
            description="First required disclosure",
            required_acknowledgment=True,
        )
        item2 = DisclosureItem(
            item_id="item-002",
            category="security",
            description="Second required disclosure",
            required_acknowledgment=True,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        # Accept both required items
        engine.record_acceptance("user-001", ["item-001", "item-002"])

        assert engine.check_acceptance("user-001") is True

    def test_accepting_optional_items_not_required(self) -> None:
        engine, store = _make_engine()
        required = _make_required_item("item-001")
        optional = _make_optional_item("item-002")
        engine.register_disclosure(required)
        engine.register_disclosure(optional)

        # Accept only the optional item, not the required one
        engine.record_acceptance("user-001", ["item-002"])

        # Should still be False because required item not accepted
        assert engine.check_acceptance("user-001") is False

    def test_acceptance_across_multiple_records(self) -> None:
        engine, store = _make_engine()
        item1 = DisclosureItem(
            item_id="item-001",
            category="privacy",
            description="First required disclosure",
            required_acknowledgment=True,
        )
        item2 = DisclosureItem(
            item_id="item-002",
            category="security",
            description="Second required disclosure",
            required_acknowledgment=True,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        # Accept items in separate transactions
        engine.record_acceptance("user-001", ["item-001"])
        engine.record_acceptance("user-001", ["item-002"])

        # Should return True because both items accepted across records
        assert engine.check_acceptance("user-001") is True

    def test_different_users_have_separate_acceptance_state(self) -> None:
        engine, store = _make_engine()
        item = _make_required_item()
        engine.register_disclosure(item)

        engine.record_acceptance("user-001", ["item-001"])

        # user-002 has not accepted
        assert engine.check_acceptance("user-002") is False


# ---------------------------------------------------------------------------
# IntakeDisclosureEngine.list_required_items
# ---------------------------------------------------------------------------

class TestListRequiredItems:

    def test_returns_only_required_items(self) -> None:
        engine, store = _make_engine()
        required = _make_required_item("item-001")
        optional = _make_optional_item("item-002")
        engine.register_disclosure(required)
        engine.register_disclosure(optional)

        required_items = engine.list_required_items()

        assert len(required_items) == 1
        assert required_items[0].item_id == "item-001"
        assert required_items[0].required_acknowledgment is True

    def test_returns_empty_list_when_no_required_items(self) -> None:
        engine, store = _make_engine()
        optional = _make_optional_item()
        engine.register_disclosure(optional)

        required_items = engine.list_required_items()

        assert len(required_items) == 0

    def test_returns_all_required_items(self) -> None:
        engine, store = _make_engine()
        item1 = DisclosureItem(
            item_id="item-001",
            category="privacy",
            description="Privacy disclosure",
            required_acknowledgment=True,
        )
        item2 = DisclosureItem(
            item_id="item-002",
            category="security",
            description="Security disclosure",
            required_acknowledgment=True,
        )
        item3 = DisclosureItem(
            item_id="item-003",
            category="terms",
            description="Terms disclosure",
            required_acknowledgment=True,
        )
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)
        engine.register_disclosure(item3)

        required_items = engine.list_required_items()

        assert len(required_items) == 3
        item_ids = {item.item_id for item in required_items}
        assert item_ids == {"item-001", "item-002", "item-003"}


# ---------------------------------------------------------------------------
# Thread safety tests
# ---------------------------------------------------------------------------

class TestIntakeDisclosureStoreThreadSafety:

    def test_concurrent_disclosure_registrations(self) -> None:
        import threading

        store = IntakeDisclosureStore()
        n = 50

        def register(i: int) -> None:
            item = DisclosureItem(
                item_id=f"item-{i:03d}",
                category="test",
                description=f"Test disclosure {i}",
                required_acknowledgment=(i % 2 == 0),
            )
            store.register_disclosure(item)

        threads = [threading.Thread(target=register, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_disclosures()) == n

    def test_concurrent_acceptance_recordings(self) -> None:
        import threading

        store = IntakeDisclosureStore()
        n = 50

        def record(i: int) -> None:
            acceptance = IntakeAcceptance(
                acceptance_id=f"acc-{i:03d}",
                user_id=f"user-{i:03d}",
                disclosed_items=["item-001"],
                accepted_at="2026-04-14T12:00:00+00:00",
                ip_hash=None,
            )
            store.record_acceptance(acceptance)

        threads = [threading.Thread(target=record, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(store.list_all_acceptances()) == n

    def test_concurrent_check_acceptance(self) -> None:
        import threading

        store = IntakeDisclosureStore()
        engine = IntakeDisclosureEngine(store)

        # Register a required item
        item = _make_required_item()
        store.register_disclosure(item)

        results: list[bool] = []
        lock = threading.Lock()

        def check(i: int) -> None:
            result = engine.check_acceptance(f"user-{i:03d}")
            with lock:
                results.append(result)

        threads = [threading.Thread(target=check, args=(i,)) for i in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All should return False (no acceptances recorded)
        assert all(r is False for r in results)


# ---------------------------------------------------------------------------
# Integration-style tests
# ---------------------------------------------------------------------------

class TestIntegrationScenarios:

    def test_full_onboarding_flow(self) -> None:
        """Test a complete onboarding flow with multiple disclosures."""
        engine, store = _make_engine()

        # Register disclosures
        privacy_item = DisclosureItem(
            item_id="privacy-001",
            category="privacy",
            description="Privacy policy disclosure",
            required_acknowledgment=True,
        )
        terms_item = DisclosureItem(
            item_id="terms-001",
            category="terms",
            description="Terms of service disclosure",
            required_acknowledgment=True,
        )
        security_item = DisclosureItem(
            item_id="security-001",
            category="security",
            description="Security practices disclosure",
            required_acknowledgment=True,
        )
        marketing_item = DisclosureItem(
            item_id="marketing-001",
            category="marketing",
            description="Marketing preferences (optional)",
            required_acknowledgment=False,
        )

        engine.register_disclosure(privacy_item)
        engine.register_disclosure(terms_item)
        engine.register_disclosure(security_item)
        engine.register_disclosure(marketing_item)

        # Verify 3 required items
        required = engine.list_required_items()
        assert len(required) == 3

        # User accepts all required items
        acceptance = engine.record_acceptance(
            user_id="new-user-001",
            item_ids=["privacy-001", "terms-001", "security-001"],
            ip_hash="sha256:xyz789",
        )

        # Verify acceptance record
        assert acceptance.user_id == "new-user-001"
        assert len(acceptance.disclosed_items) == 3
        assert acceptance.ip_hash == "sha256:xyz789"

        # Verify compliance check passes
        assert engine.check_acceptance("new-user-001") is True

    def test_partial_acceptance_then_complete(self) -> None:
        """Test user accepting items in stages."""
        engine, store = _make_engine()

        item1 = _make_required_item("item-001")
        item2 = _make_required_item("item-002")
        engine.register_disclosure(item1)
        engine.register_disclosure(item2)

        # First session: accept item1
        engine.record_acceptance("user-001", ["item-001"], ip_hash="hash-1")

        # Not yet compliant
        assert engine.check_acceptance("user-001") is False

        # Second session: accept item2
        engine.record_acceptance("user-001", ["item-002"], ip_hash="hash-2")

        # Now compliant
        assert engine.check_acceptance("user-001") is True

        # Verify both acceptances recorded
        acceptances = store.get_acceptances_by_user("user-001")
        assert len(acceptances) == 2
