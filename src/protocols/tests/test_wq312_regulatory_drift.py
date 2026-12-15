"""
Tests for WQ-312 — Regulatory Drift Detection & Revalidation.

Success criteria:
  1. No mapping remains valid indefinitely.
  2. Stale compliance is surfaced automatically.
"""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.compliance.regulatory_framework import RegulatoryFramework, RegulatoryFrameworkStore
from src.protocols.runtime.compliance.regulatory_drift import (
    StaleFramework,
    get_stale_frameworks,
    trigger_revalidation,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_store(tmp_path: Path, frameworks: list[dict]) -> RegulatoryFrameworkStore:
    data_file = tmp_path / "regulatory_frameworks.json"
    data_file.write_text(
        json.dumps({"current": {f["framework_id"]: f for f in frameworks}, "history": {}}),
        encoding="utf-8",
    )
    return RegulatoryFrameworkStore(data_path=data_file)


def _framework(framework_id: str, expires_at=None, last_validated_at=None) -> dict:
    return {
        "framework_id": framework_id,
        "name": f"Framework {framework_id}",
        "version": "1.0",
        "effective_date": "2024-01-01",
        "ingested_at": "2024-01-01T00:00:00+00:00",
        "source_url": None,
        "expires_at": expires_at,
        "last_validated_at": last_validated_at,
    }


NOW = datetime(2026, 4, 12, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Test: frameworks with no expiry set are stale (success criterion 1 & 2)
# ---------------------------------------------------------------------------


def test_framework_without_expiry_is_stale(tmp_path):
    """A framework with expires_at=None must appear as stale (never_set)."""
    store = _make_store(tmp_path, [_framework("fw-001")])
    stale = get_stale_frameworks(store, now=NOW)
    assert len(stale) == 1
    assert stale[0].framework_id == "fw-001"
    assert stale[0].reason == "never_set"


def test_expired_framework_is_stale(tmp_path):
    """A framework whose expires_at is in the past must appear as stale (expired)."""
    store = _make_store(tmp_path, [_framework("fw-002", expires_at="2025-01-01")])
    stale = get_stale_frameworks(store, now=NOW)
    assert len(stale) == 1
    assert stale[0].framework_id == "fw-002"
    assert stale[0].reason == "expired"


def test_valid_framework_not_stale(tmp_path):
    """A framework with a future expires_at must NOT appear as stale."""
    store = _make_store(tmp_path, [_framework("fw-003", expires_at="2027-01-01")])
    stale = get_stale_frameworks(store, now=NOW)
    assert stale == []


def test_mixed_frameworks_only_stale_returned(tmp_path):
    """Only stale frameworks are returned when mixed with valid ones."""
    store = _make_store(tmp_path, [
        _framework("fw-stale-1"),                     # never set
        _framework("fw-stale-2", expires_at="2025-12-31"),  # expired
        _framework("fw-valid", expires_at="2027-06-01"),    # valid
    ])
    stale = get_stale_frameworks(store, now=NOW)
    stale_ids = {s.framework_id for s in stale}
    assert stale_ids == {"fw-stale-1", "fw-stale-2"}
    assert "fw-valid" not in stale_ids


# ---------------------------------------------------------------------------
# Test: trigger_revalidation advances expiry (success criterion 1)
# ---------------------------------------------------------------------------


def test_trigger_revalidation_sets_expiry(tmp_path):
    """trigger_revalidation must set expires_at and last_validated_at."""
    store = _make_store(tmp_path, [_framework("fw-reval")])
    validated_at = "2026-04-12T10:00:00+00:00"
    updated = trigger_revalidation(store, "fw-reval", validated_at=validated_at, ttl_days=365)
    assert updated.expires_at == "2027-04-12"
    assert updated.last_validated_at == validated_at


def test_trigger_revalidation_persisted(tmp_path):
    """After revalidation the record must be stale-free when queried."""
    store = _make_store(tmp_path, [_framework("fw-reval2")])
    # Before revalidation — stale
    stale_before = get_stale_frameworks(store, now=NOW)
    assert any(s.framework_id == "fw-reval2" for s in stale_before)

    trigger_revalidation(store, "fw-reval2", validated_at="2026-04-12T00:00:00+00:00", ttl_days=365)

    # After revalidation — no longer stale
    stale_after = get_stale_frameworks(store, now=NOW)
    assert not any(s.framework_id == "fw-reval2" for s in stale_after)


def test_trigger_revalidation_unknown_id_raises(tmp_path):
    """trigger_revalidation on an unknown framework_id must raise KeyError."""
    store = _make_store(tmp_path, [])
    with pytest.raises(KeyError):
        trigger_revalidation(store, "does-not-exist")


# ---------------------------------------------------------------------------
# Test: RegulatoryFramework dataclass backward compatibility
# ---------------------------------------------------------------------------


def test_regulatory_framework_new_fields_optional():
    """RegulatoryFramework can be constructed without new fields (defaults None)."""
    fw = RegulatoryFramework(
        framework_id="fw-compat",
        name="Compat Framework",
        version="1.0",
        effective_date="2024-01-01",
        ingested_at="2024-01-01T00:00:00+00:00",
    )
    assert fw.expires_at is None
    assert fw.last_validated_at is None


def test_regulatory_framework_new_fields_set():
    """RegulatoryFramework stores expires_at and last_validated_at when provided."""
    fw = RegulatoryFramework(
        framework_id="fw-new",
        name="New Framework",
        version="2.0",
        effective_date="2025-01-01",
        ingested_at="2025-01-01T00:00:00+00:00",
        expires_at="2026-01-01",
        last_validated_at="2025-01-01T00:00:00+00:00",
    )
    assert fw.expires_at == "2026-01-01"
    assert fw.last_validated_at == "2025-01-01T00:00:00+00:00"
