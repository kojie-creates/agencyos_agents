"""
Tests for Control Inventory Store — WQ-UNI-024.

Run with: pytest tools/control_inventory_test.py -v
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

from tools.control_inventory_store import GovernanceControlInventoryStore


@pytest.fixture
def temp_inventory_dir():
    """Create a temporary directory for test inventory files."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def store(temp_inventory_dir):
    """Create a GovernanceControlInventoryStore with a temporary directory."""
    return GovernanceControlInventoryStore(inventory_dir=temp_inventory_dir)


@pytest.fixture
def sample_control():
    """Sample control dictionary for testing."""
    return {
        "control_id": "CTRL-TEST-001",
        "title": "Test Control",
        "description": "A control for testing purposes.",
        "EU_AI_Act_article": "Article 5",
        "NIST_AI_RMF_function": "Detect",
        "version": "v1.0.0",
        "created_at": "2026-04-17T00:00:00Z",
        "updated_at": "2026-04-17T00:00:00Z",
        "provenance": ["external:test_source"],
        "status": "active",
    }


class TestAddControl:
    """Tests for add_control method."""

    def test_add_control(self, store, sample_control):
        """Adds a control and retrieves it."""
        success, err = store.add_control(sample_control)
        assert success, f"add_control failed: {err}"

        retrieved = store.get_control("CTRL-TEST-001")
        assert retrieved is not None
        assert retrieved["control_id"] == "CTRL-TEST-001"
        assert retrieved["title"] == "Test Control"
        assert retrieved["version"] == "v1.0.0"

    def test_add_control_duplicate_fails(self, store, sample_control):
        """Adding a duplicate control_id fails."""
        store.add_control(sample_control)
        success, err = store.add_control(sample_control)
        assert not success
        assert "already exists" in err


class TestUpdateControlAppendOnly:
    """Tests for append-only update behavior."""

    def test_update_control_append_only(self, store, sample_control):
        """Updates create new versions, old versions preserved."""
        store.add_control(sample_control)

        # Update the control
        success, err = store.update_control(
            "CTRL-TEST-001",
            {
                "title": "Updated Test Control",
                "provenance": ["external:test_source", "https://example.com/source"],
            },
        )
        assert success, f"update_control failed: {err}"

        # Get latest version
        latest = store.get_control("CTRL-TEST-001")
        assert latest["title"] == "Updated Test Control"
        assert latest["version"] == "v1.0.1"  # Incremented

        # Get history - should have 2 versions
        history = store.get_history("CTRL-TEST-001")
        assert len(history) == 2
        assert history[0]["title"] == "Test Control"
        assert history[1]["title"] == "Updated Test Control"

    def test_old_version_preserved_after_update(self, store, sample_control):
        """Old version is preserved and unchanged after update."""
        store.add_control(sample_control)
        original = store.get_control("CTRL-TEST-001")

        store.update_control("CTRL-TEST-001", {"title": "Updated"})
        updated = store.get_control("CTRL-TEST-001")

        history = store.get_history("CTRL-TEST-001")
        original_in_history = next(v for v in history if v["version"] == "v1.0.0")

        assert original["title"] == original_in_history["title"]


class TestGetHistory:
    """Tests for get_history method."""

    def test_get_history(self, store, sample_control):
        """Returns all versions."""
        store.add_control(sample_control)
        store.update_control(
            "CTRL-TEST-001",
            {"title": "V2", "provenance": ["external:source2"]},
        )
        store.update_control(
            "CTRL-TEST-001",
            {"title": "V3", "provenance": ["external:source3"]},
        )

        history = store.get_history("CTRL-TEST-001")
        assert len(history) == 3
        assert history[0]["title"] == "Test Control"
        assert history[1]["title"] == "V2"
        assert history[2]["title"] == "V3"

    def test_get_history_not_found(self, store):
        """Returns empty list for non-existent control."""
        history = store.get_history("CTRL-DOES-NOT-EXIST")
        assert history == []


class TestValidateUpdate:
    """Tests for external_origin_grounding validation."""

    def test_validate_update_rejects_non_provenance(self, store, sample_control):
        """Update without provenance fails validation."""
        store.add_control(sample_control)

        # Try to update without provenance
        success, err = store.update_control(
            "CTRL-TEST-001",
            {"title": "No Provenance Update"},
        )
        assert not success
        assert "external source" in err.lower() or "provenance" in err.lower()

    def test_validate_update_rejects_internal_only_provenance(self, store, sample_control):
        """Update with only internal provenance fails validation."""
        store.add_control(sample_control)

        success, err = store.update_control(
            "CTRL-TEST-001",
            {"title": "Internal Only", "provenance": ["internal:some_doc"]},
        )
        assert not success
        assert "external source" in err.lower()

    def test_validate_update_accepts_external_provenance(self, store, sample_control):
        """Update with external: source passes validation."""
        store.add_control(sample_control)

        success, err = store.update_control(
            "CTRL-TEST-001",
            {"title": "External Provenance", "provenance": ["external:new_source"]},
        )
        assert success, f"Should accept external: prefix: {err}"

    def test_validate_update_accepts_url_provenance(self, store, sample_control):
        """Update with URL provenance passes validation."""
        store.add_control(sample_control)

        success, err = store.update_control(
            "CTRL-TEST-001",
            {
                "title": "URL Provenance",
                "provenance": ["https://eur-lex.europa.eu/legal-content/EN/TXT/"],
            },
        )
        assert success, f"Should accept URL provenance: {err}"

    def test_validate_update_accepts_mixed_provenance(self, store, sample_control):
        """Update with mixed internal/external provenance passes."""
        store.add_control(sample_control)

        success, err = store.update_control(
            "CTRL-TEST-001",
            {
                "title": "Mixed Provenance",
                "provenance": ["internal:doc1", "external:doc2", "https://example.com/doc3"],
            },
        )
        assert success, f"Should accept mixed provenance with at least one external: {err}"


class TestListControls:
    """Tests for list_controls method."""

    def test_list_controls_returns_latest_only(self, store, sample_control):
        """list_controls returns only latest versions."""
        store.add_control(sample_control)

        # Add another control
        store.add_control(
            {
                **sample_control,
                "control_id": "CTRL-TEST-002",
                "title": "Second Control",
            }
        )

        # Update first control
        store.update_control(
            "CTRL-TEST-001",
            {"title": "Updated", "provenance": ["external:source"]},
        )

        controls = store.list_controls()
        assert len(controls) == 2

        ctrl1 = next(c for c in controls if c["control_id"] == "CTRL-TEST-001")
        ctrl2 = next(c for c in controls if c["control_id"] == "CTRL-TEST-002")

        assert ctrl1["title"] == "Updated"  # Latest version
        assert ctrl2["title"] == "Second Control"

    def test_list_controls_empty(self, temp_inventory_dir):
        """list_controls returns empty list when no controls exist."""
        store = GovernanceControlInventoryStore(inventory_dir=temp_inventory_dir)
        assert store.list_controls() == []


class TestThreadSafety:
    """Tests for thread-safety mechanisms."""

    def test_lock_exists(self, store):
        """Store has a lock attribute for thread safety."""
        assert hasattr(store, "_lock")
        assert store._lock is not None

    def test_concurrent_updates_dont_corrupt(self, store, sample_control):
        """Concurrent updates maintain consistency."""
        import threading

        store.add_control(sample_control)

        errors = []

        def update_thread():
            for _ in range(5):
                try:
                    store.update_control(
                        "CTRL-TEST-001",
                        {"title": "Concurrent", "provenance": ["external:source"]},
                    )
                except Exception as e:
                    errors.append(str(e))

        threads = [threading.Thread(target=update_thread) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0, f"Errors during concurrent updates: {errors}"
        # All versions should be present (1 initial + 3 threads * 5 updates = 16)
        history = store.get_history("CTRL-TEST-001")
        assert len(history) == 16
