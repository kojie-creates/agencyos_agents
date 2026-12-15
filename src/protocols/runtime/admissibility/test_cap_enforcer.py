"""
Tests for CapEnforcer -- WQ-UNI-3178 (Item 4c)
===============================================
Unit tests for runtime system cap enforcement at admission gate.

Tests cover:
  - check() returns None when within cap
  - check() returns AdmissionPipelineResult when cap exceeded
  - check() returns None for uncapped (Regulated) tier
  - check() returns result for unknown tier (fail-closed)
  - check() returns result when MeteringStore is unavailable
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.admissibility.cap_enforcer import CapEnforcer
from src.protocols.runtime.admissibility.admission_pipeline import AdmissionPipelineResult
from src.protocols.runtime.metering.store import MeteringStoreError


@pytest.fixture
def mock_store():
    """Return a MagicMock MeteringStore."""
    store = MagicMock()
    store.get_period_total.return_value = 3
    return store


@pytest.fixture
def mock_tier_mapper():
    """Return a MagicMock TierMapper."""
    mapper = MagicMock()
    mapper.system_cap.return_value = 10
    return mapper


@pytest.fixture
def enforcer(mock_store, mock_tier_mapper):
    """Return a CapEnforcer with mocked dependencies."""
    return CapEnforcer(metering_store=mock_store, tier_mapper=mock_tier_mapper)


class TestCapEnforcerCheck:
    """Tests for CapEnforcer.check()."""

    def test_within_cap_returns_none(self, enforcer):
        """check() returns None when current total is below cap."""
        result = enforcer.check(
            tenant_id="tenant-ok",
            tier_name="Starter",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is None

    def test_at_cap_returns_blocked(self, enforcer, mock_store):
        """check() returns blocked result when current total equals cap."""
        mock_store.get_period_total.return_value = 10  # At exact cap
        result = enforcer.check(
            tenant_id="tenant-atcap",
            tier_name="Starter",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is not None
        assert result.admitted is False
        assert "governance_scope_exceeded" in result.rejection_reason
        assert result.gate_failed == 4

    def test_over_cap_returns_blocked(self, enforcer, mock_store):
        """check() returns blocked result when current total exceeds cap."""
        mock_store.get_period_total.return_value = 15  # Over cap
        result = enforcer.check(
            tenant_id="tenant-over",
            tier_name="Starter",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is not None
        assert result.admitted is False

    def test_regulated_tier_uncapped(self, enforcer, mock_tier_mapper):
        """check() returns None for Regulated tier (uncapped)."""
        mock_tier_mapper.system_cap.return_value = None
        result = enforcer.check(
            tenant_id="tenant-regulated",
            tier_name="Regulated",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is None

    def test_unknown_tier_returns_blocked(self, enforcer, mock_tier_mapper):
        """check() returns blocked result for unknown tier (fail-closed)."""
        mock_tier_mapper.system_cap.side_effect = ValueError("unknown tier")
        result = enforcer.check(
            tenant_id="tenant-unknown",
            tier_name="BogusTier",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is not None
        assert result.admitted is False
        assert "unknown tier" in result.rejection_reason
        assert result.gate_failed == 4

    def test_store_unavailable_returns_blocked(self, enforcer, mock_store):
        """check() returns blocked when MeteringStore is unavailable."""
        mock_store.get_period_total.side_effect = MeteringStoreError("PG down")
        result = enforcer.check(
            tenant_id="tenant-storefail",
            tier_name="Starter",
            period_start="2026-05-01T00:00:00Z",
        )
        assert result is not None
        assert result.admitted is False
        assert "metering store unavailable" in result.rejection_reason

    def test_check_calls_store_with_correct_args(self, enforcer, mock_store, mock_tier_mapper):
        """check() calls MeteringStore.get_period_total with correct args."""
        mock_tier_mapper.system_cap.return_value = 10
        enforcer.check(
            tenant_id="tenant-args",
            tier_name="Growth",
            period_start="2026-05-01T00:00:00Z",
        )
        mock_store.get_period_total.assert_called_once_with(
            tenant_id="tenant-args",
            period_start="2026-05-01T00:00:00Z",
        )

    def test_check_calls_tier_mapper_with_correct_args(self, enforcer, mock_tier_mapper):
        """check() calls TierMapper.system_cap with correct tier name."""
        mock_tier_mapper.system_cap.return_value = 10
        enforcer.check(
            tenant_id="t",
            tier_name="Enterprise",
            period_start="2026-05-01T00:00:00Z",
        )
        mock_tier_mapper.system_cap.assert_called_once_with("Enterprise")
