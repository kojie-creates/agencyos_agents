# WQ-UNI-334
"""
runtime/compliance/eu_ai_act/tests/test_wq_uni_334_art9_registration.py

WQ-UNI-334: EU AI Act Article 9 High-Risk AI System Registration Tests.

Tests cover:
    - Schema: RegistrationState, Art9Registration, RegistrationLifecycleEvent
    - Store: Art9RegistrationStore append/query operations
    - Engine: create/activate/update/withdraw lifecycle transitions
    - EU Database surface: abstract interface and stub implementation
    - ImmutableEventLog event emissions for all state transitions
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

# Schema tests
from src.protocols.runtime.compliance.eu_ai_act.art9_registration_schema import (
    RegistrationState,
    Art9Registration,
    RegistrationLifecycleEvent,
    Art9RegistrationError,
    InvalidStateTransitionError,
    RegistrationNotFoundError,
    ActivationPrerequisitesNotMetError,
)

# Store tests
from src.protocols.runtime.compliance.eu_ai_act.art9_registration_store import (
    Art9RegistrationStore,
)

# Engine tests
from src.protocols.runtime.compliance.eu_ai_act.art9_registration_engine import (
    Art9RegistrationEngine,
    Art9RegistrationError as EngineError,
    ART9_REGISTRATION_CREATED,
    ART9_REGISTRATION_ACTIVATED,
    ART9_REGISTRATION_UPDATED,
    ART9_REGISTRATION_WITHDRAWN,
)

# EU Database surface tests
from src.protocols.runtime.compliance.eu_ai_act.art9_eu_database_surface import (
    EUDatabaseSubmissionSurface,
    EUDatabaseSubmissionResult,
    StubEUDatabaseSubmissionSurface,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Mock ImmutableEventLog that captures all append_event calls."""
    log = MagicMock()
    log.append_event = MagicMock(return_value="mock-event-id")
    return log


@pytest.fixture
def store():
    """Fresh Art9RegistrationStore for each test."""
    return Art9RegistrationStore()


@pytest.fixture
def engine(mock_event_log, store):
    """Fresh Art9RegistrationEngine for each test."""
    return Art9RegistrationEngine(
        event_log=mock_event_log,
        store=store,
        region="EU",
        jurisdiction="EU",
    )


# ---------------------------------------------------------------------------
# Schema Tests -- RegistrationState
# ---------------------------------------------------------------------------

class TestRegistrationState:
    def test_all_states_have_string_values(self):
        assert RegistrationState.PENDING.value == "pending"
        assert RegistrationState.ACTIVE.value == "active"
        assert RegistrationState.UPDATED.value == "updated"
        assert RegistrationState.WITHDRAWN.value == "withdrawn"

    def test_state_is_str_enum(self):
        assert isinstance(RegistrationState.PENDING, str)
        assert RegistrationState.PENDING == "pending"


# ---------------------------------------------------------------------------
# Schema Tests -- Art9Registration
# ---------------------------------------------------------------------------

class TestArt9Registration:
    def test_create_pending_registration(self):
        reg = Art9Registration(
            registration_id="reg-1",
            system_id="sys-1",
            annex_iii_category="biometric",
            state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.registration_id == "reg-1"
        assert reg.system_id == "sys-1"
        assert reg.state == RegistrationState.PENDING
        assert reg.withdrawn_at is None
        assert reg.submitted_at is None
        assert reg.art9_package_ref == ""
        assert reg.conformity_pack_ref == ""

    def test_create_active_registration(self):
        reg = Art9Registration(
            registration_id="reg-2",
            system_id="sys-1",
            annex_iii_category="biometric",
            state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:01Z",
            submitted_at="2026-04-20T00:00:01Z",
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
        )
        assert reg.state == RegistrationState.ACTIVE
        assert reg.submitted_at == "2026-04-20T00:00:01Z"
        assert reg.art9_package_ref == "pkg-art9-1"
        assert reg.conformity_pack_ref == "pack-1"

    def test_create_withdrawn_registration(self):
        reg = Art9Registration(
            registration_id="reg-3",
            system_id="sys-1",
            annex_iii_category="biometric",
            state=RegistrationState.WITHDRAWN,
            created_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:03Z",
            withdrawn_at="2026-04-20T00:00:03Z",
        )
        assert reg.state == RegistrationState.WITHDRAWN
        assert reg.withdrawn_at == "2026-04-20T00:00:03Z"

    def test_to_dict(self):
        reg = Art9Registration(
            registration_id="reg-1",
            system_id="sys-1",
            annex_iii_category="biometric",
            state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z",
            updated_at="2026-04-20T00:00:00Z",
        )
        d = reg.to_dict()
        assert d["registration_id"] == "reg-1"
        assert d["system_id"] == "sys-1"
        assert d["state"] == "pending"
        assert d["annex_iii_category"] == "biometric"

    def test_is_active_true_for_active(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_active() is True

    def test_is_active_true_for_updated(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.UPDATED,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_active() is True

    def test_is_active_false_for_pending(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_active() is False

    def test_is_active_false_for_withdrawn(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.WITHDRAWN,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_active() is False

    def test_is_terminal_true_for_withdrawn(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.WITHDRAWN,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_terminal() is True

    def test_is_terminal_false_for_active(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        assert reg.is_terminal() is False

    def test_immutability(self):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        with pytest.raises(AttributeError):
            reg.state = RegistrationState.ACTIVE


# ---------------------------------------------------------------------------
# Schema Tests -- RegistrationLifecycleEvent
# ---------------------------------------------------------------------------

class TestRegistrationLifecycleEvent:
    def test_create_event_with_from_state(self):
        event = RegistrationLifecycleEvent(
            event_id="evt-1",
            registration_id="reg-1",
            from_state=RegistrationState.PENDING,
            to_state=RegistrationState.ACTIVE,
            triggered_by="Engineering",
            timestamp="2026-04-20T00:00:01Z",
        )
        assert event.event_id == "evt-1"
        assert event.from_state == RegistrationState.PENDING
        assert event.to_state == RegistrationState.ACTIVE
        assert event.triggered_by == "Engineering"

    def test_create_event_without_from_state(self):
        event = RegistrationLifecycleEvent(
            event_id="evt-1",
            registration_id="reg-1",
            from_state=None,
            to_state=RegistrationState.PENDING,
            triggered_by="Engineering",
            timestamp="2026-04-20T00:00:00Z",
        )
        assert event.from_state is None
        assert event.to_state == RegistrationState.PENDING

    def test_to_dict(self):
        event = RegistrationLifecycleEvent(
            event_id="evt-1",
            registration_id="reg-1",
            from_state=None,
            to_state=RegistrationState.PENDING,
            triggered_by="Engineering",
            timestamp="2026-04-20T00:00:00Z",
        )
        d = event.to_dict()
        assert d["event_id"] == "evt-1"
        assert d["registration_id"] == "reg-1"
        assert d["from_state"] is None
        assert d["to_state"] == "pending"

    def test_to_dict_with_from_state(self):
        event = RegistrationLifecycleEvent(
            event_id="evt-1",
            registration_id="reg-1",
            from_state=RegistrationState.PENDING,
            to_state=RegistrationState.ACTIVE,
            triggered_by="Engineering",
            timestamp="2026-04-20T00:00:01Z",
        )
        d = event.to_dict()
        assert d["from_state"] == "pending"
        assert d["to_state"] == "active"


# ---------------------------------------------------------------------------
# Schema Tests -- Exceptions
# ---------------------------------------------------------------------------

class TestRegistrationExceptions:
    def test_invalid_state_transition_error(self):
        err = InvalidStateTransitionError(
            registration_id="reg-1",
            from_state=RegistrationState.PENDING,
            to_state=RegistrationState.UPDATED,
        )
        assert err.registration_id == "reg-1"
        assert err.from_state == RegistrationState.PENDING
        assert err.to_state == RegistrationState.UPDATED
        assert "Invalid transition" in str(err)
        assert "pending" in str(err)
        assert "updated" in str(err)

    def test_registration_not_found_error(self):
        err = RegistrationNotFoundError("reg-99")
        assert err.registration_id == "reg-99"
        assert "not found" in str(err)

    def test_activation_prerequisites_not_met_error(self):
        err = ActivationPrerequisitesNotMetError("reg-1", "art9_package_ref")
        assert err.registration_id == "reg-1"
        assert err.missing_prerequisite == "art9_package_ref"
        assert "missing art9_package_ref" in str(err)


# ---------------------------------------------------------------------------
# Store Tests
# ---------------------------------------------------------------------------

class TestArt9RegistrationStore:
    def test_append_and_get(self, store):
        reg = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        store.append(reg)
        retrieved = store.get("reg-1")
        assert retrieved is not None
        assert retrieved.registration_id == "reg-1"
        assert retrieved.state == RegistrationState.PENDING

    def test_get_not_found(self, store):
        result = store.get("nonexistent")
        assert result is None

    def test_append_same_id_different_state_allowed(self, store):
        """Appending same registration_id with different state is allowed
        (state transitions create new records in the history chain)."""
        reg1 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        reg2 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:01Z",
        )
        store.append(reg1)
        store.append(reg2)  # Same ID, different state — allowed
        assert store.get("reg-1") == reg2  # Latest state returned

    def test_get_by_system(self, store):
        reg1 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        reg2 = Art9Registration(
            registration_id="reg-2", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:01Z", updated_at="2026-04-20T00:00:01Z",
        )
        store.append(reg1)
        store.append(reg2)

        results = store.get_by_system("sys-1")
        assert len(results) == 2
        assert results[0].registration_id == "reg-1"
        assert results[1].registration_id == "reg-2"

    def test_get_by_system_empty(self, store):
        results = store.get_by_system("nonexistent")
        assert results == []

    def test_get_by_state(self, store):
        reg1 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        reg2 = Art9Registration(
            registration_id="reg-2", system_id="sys-2",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:01Z", updated_at="2026-04-20T00:00:01Z",
        )
        reg3 = Art9Registration(
            registration_id="reg-3", system_id="sys-3",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:02Z", updated_at="2026-04-20T00:00:02Z",
        )
        store.append(reg1)
        store.append(reg2)
        store.append(reg3)

        pending = store.get_by_state(RegistrationState.PENDING)
        assert len(pending) == 2
        active = store.get_by_state(RegistrationState.ACTIVE)
        assert len(active) == 1

    def test_get_active_by_system(self, store):
        reg1 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        reg2 = Art9Registration(
            registration_id="reg-2", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:01Z", updated_at="2026-04-20T00:00:01Z",
        )
        reg3 = Art9Registration(
            registration_id="reg-3", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.UPDATED,
            created_at="2026-04-20T00:00:02Z", updated_at="2026-04-20T00:00:02Z",
        )
        store.append(reg1)
        store.append(reg2)
        store.append(reg3)

        active = store.get_active_by_system("sys-1")
        assert len(active) == 2
        # Should include ACTIVE and UPDATED, not PENDING
        assert all(r.is_active() for r in active)

    def test_list_all(self, store):
        reg1 = Art9Registration(
            registration_id="reg-1", system_id="sys-1",
            annex_iii_category="biometric", state=RegistrationState.PENDING,
            created_at="2026-04-20T00:00:00Z", updated_at="2026-04-20T00:00:00Z",
        )
        reg2 = Art9Registration(
            registration_id="reg-2", system_id="sys-2",
            annex_iii_category="biometric", state=RegistrationState.ACTIVE,
            created_at="2026-04-20T00:00:01Z", updated_at="2026-04-20T00:00:01Z",
        )
        store.append(reg1)
        store.append(reg2)

        all_regs = store.list_all()
        assert len(all_regs) == 2


# ---------------------------------------------------------------------------
# Engine Tests -- Create
# ---------------------------------------------------------------------------

class TestEngineCreate:
    def test_create_registration_emits_event(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
        )
        assert reg.state == RegistrationState.PENDING
        assert reg.system_id == "sys-1"
        assert reg.annex_iii_category == "biometric"
        assert reg.art9_package_ref == "pkg-art9-1"
        assert reg.conformity_pack_ref == "pack-1"
        assert reg.created_at is not None
        assert mock_event_log.append_event.called

        # Verify event payload
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == ART9_REGISTRATION_CREATED
        assert call_kwargs["payload"]["event_family"] == "art9_registration"
        assert call_kwargs["payload"]["system_id"] == "sys-1"
        assert call_kwargs["payload"]["to_state"] == "pending"

    def test_create_registration_without_refs(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        assert reg.state == RegistrationState.PENDING
        assert reg.art9_package_ref == ""
        assert reg.conformity_pack_ref == ""

    def test_create_registration_stores_record(self, engine, store):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        retrieved = engine.get_registration(reg.registration_id)
        assert retrieved is not None
        assert retrieved.registration_id == reg.registration_id


# ---------------------------------------------------------------------------
# Engine Tests -- Activate
# ---------------------------------------------------------------------------

class TestEngineActivate:
    def test_activate_pending_registration(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        activated = engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        assert activated.state == RegistrationState.ACTIVE
        assert activated.submitted_at is not None
        assert activated.art9_package_ref == "pkg-art9-1"
        assert activated.conformity_pack_ref == "pack-1"

        # Verify event
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == ART9_REGISTRATION_ACTIVATED
        assert call_kwargs["payload"]["from_state"] == "pending"
        assert call_kwargs["payload"]["to_state"] == "active"

    def test_activate_resolves_refs_from_creation(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
        )
        # Activate without passing refs — should resolve from creation
        activated = engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="",  # empty, should resolve from creation
            conformity_pack_ref="",  # empty, should resolve from creation
            triggered_by="Engineering",
        )
        assert activated.state == RegistrationState.ACTIVE
        assert activated.art9_package_ref == "pkg-art9-1"
        assert activated.conformity_pack_ref == "pack-1"

    def test_activate_not_found(self, engine):
        with pytest.raises(RegistrationNotFoundError):
            engine.activate(
                registration_id="nonexistent",
                art9_package_ref="pkg-art9-1",
                conformity_pack_ref="pack-1",
                triggered_by="Engineering",
            )

    def test_activate_already_active_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        with pytest.raises(InvalidStateTransitionError):
            engine.activate(
                registration_id=reg.registration_id,
                art9_package_ref="pkg-art9-1",
                conformity_pack_ref="pack-1",
                triggered_by="Engineering",
            )

    def test_activate_missing_art9_ref_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            # art9_package_ref not set
            conformity_pack_ref="pack-1",
        )
        with pytest.raises(ActivationPrerequisitesNotMetError, match="art9_package_ref"):
            engine.activate(
                registration_id=reg.registration_id,
                art9_package_ref="",  # empty
                conformity_pack_ref="pack-1",
                triggered_by="Engineering",
            )

    def test_activate_missing_conformity_ref_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            art9_package_ref="pkg-art9-1",
            # conformity_pack_ref not set
        )
        with pytest.raises(ActivationPrerequisitesNotMetError, match="conformity_pack_ref"):
            engine.activate(
                registration_id=reg.registration_id,
                art9_package_ref="pkg-art9-1",
                conformity_pack_ref="",  # empty
                triggered_by="Engineering",
            )


# ---------------------------------------------------------------------------
# Engine Tests -- Update
# ---------------------------------------------------------------------------

class TestEngineUpdate:
    def test_update_active_registration(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        updated = engine.update(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert updated.state == RegistrationState.UPDATED
        assert updated.art9_package_ref == "pkg-art9-1"

        # Verify event
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == ART9_REGISTRATION_UPDATED
        assert call_kwargs["payload"]["from_state"] == "active"
        assert call_kwargs["payload"]["to_state"] == "updated"

    def test_update_already_updated_registration(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.update(registration_id=reg.registration_id, triggered_by="Engineering")
        # Second update — from UPDATED to UPDATED
        updated = engine.update(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert updated.state == RegistrationState.UPDATED

    def test_update_pending_registration_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        with pytest.raises(InvalidStateTransitionError):
            engine.update(registration_id=reg.registration_id, triggered_by="Engineering")

    def test_update_withdrawn_registration_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.withdraw(registration_id=reg.registration_id, triggered_by="Engineering")
        with pytest.raises(InvalidStateTransitionError):
            engine.update(registration_id=reg.registration_id, triggered_by="Engineering")


# ---------------------------------------------------------------------------
# Engine Tests -- Withdraw
# ---------------------------------------------------------------------------

class TestEngineWithdraw:
    def test_withdraw_active_registration(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        withdrawn = engine.withdraw(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert withdrawn.state == RegistrationState.WITHDRAWN
        assert withdrawn.withdrawn_at is not None
        assert withdrawn.is_terminal() is True

        # Verify event
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == ART9_REGISTRATION_WITHDRAWN
        assert call_kwargs["payload"]["from_state"] == "active"
        assert call_kwargs["payload"]["to_state"] == "withdrawn"

    def test_withdraw_updated_registration(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.update(registration_id=reg.registration_id, triggered_by="Engineering")
        withdrawn = engine.withdraw(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert withdrawn.state == RegistrationState.WITHDRAWN
        assert withdrawn.withdrawn_at is not None

    def test_withdraw_pending_registration_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        with pytest.raises(InvalidStateTransitionError):
            engine.withdraw(registration_id=reg.registration_id, triggered_by="Engineering")

    def test_withdraw_already_withdrawn_raises(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.withdraw(registration_id=reg.registration_id, triggered_by="Engineering")
        with pytest.raises(InvalidStateTransitionError):
            engine.withdraw(registration_id=reg.registration_id, triggered_by="Engineering")


# ---------------------------------------------------------------------------
# Engine Tests -- Query
# ---------------------------------------------------------------------------

class TestEngineQuery:
    def test_get_registration(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        retrieved = engine.get_registration(reg.registration_id)
        assert retrieved is not None
        assert retrieved.registration_id == reg.registration_id

    def test_get_registration_not_found(self, engine):
        result = engine.get_registration("nonexistent")
        assert result is None

    def test_get_registrations_by_system(self, engine):
        reg1 = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        reg2 = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        regs = engine.get_registrations_by_system("sys-1")
        # Two distinct registrations (different IDs), both PENDING
        assert len(regs) == 2
        assert regs[0].registration_id == reg1.registration_id
        assert regs[1].registration_id == reg2.registration_id

    def test_get_active_registration(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        # Not yet active
        assert engine.get_active_registration("sys-1") is None
        # Activate
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        active = engine.get_active_registration("sys-1")
        assert active is not None
        assert active.state == RegistrationState.ACTIVE

    def test_get_active_registration_returns_most_recent(self, engine):
        reg1 = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        reg2 = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg1.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg2.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        active = engine.get_active_registration("sys-1")
        # Should be the most recently activated
        assert active.registration_id == reg2.registration_id


# ---------------------------------------------------------------------------
# Engine Tests -- EU Database Payload Construction
# ---------------------------------------------------------------------------

class TestEnginePayload:
    def test_build_payload_pending(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
        )
        payload = engine.build_eu_database_payload(
            registration=reg,
            provider_name="Test Provider",
            provider_country="DE",
            system_name="Test System",
            system_serial="SN-001",
        )
        assert payload.system_id == "sys-1"
        assert payload.provider_name == "Test Provider"
        assert payload.provider_country == "DE"
        assert payload.annex_iii_category == "biometric"
        assert payload.status == "pending"
        assert payload.art9_package_ref == "pkg-art9-1"
        assert payload.conformity_pack_ref == "pack-1"

    def test_build_payload_active(self, engine):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        activated = engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        payload = engine.build_eu_database_payload(
            registration=activated,
            provider_name="Test Provider",
            provider_country="FR",
            system_name="Test System",
            system_serial="SN-001",
        )
        assert payload.status == "active"


# ---------------------------------------------------------------------------
# Engine Tests -- Region/Jurisdiction Binding
# ---------------------------------------------------------------------------

class TestEngineRegionBinding:
    def test_event_emission_has_region_and_jurisdiction(self, engine, mock_event_log):
        engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["region"] == "EU"
        assert call_kwargs["jurisdiction"] == "EU"
        assert call_kwargs["ai_system_id"] == "sys-1"


# ---------------------------------------------------------------------------
# EU Database Surface Tests -- Abstract Interface
# ---------------------------------------------------------------------------

class TestEUDatabaseSubmissionSurface:
    def test_cannot_instantiate_abstract_class(self):
        with pytest.raises(TypeError):
            EUDatabaseSubmissionSurface()

    def test_stub_implementation(self):
        stub = StubEUDatabaseSubmissionSurface()
        assert isinstance(stub, EUDatabaseSubmissionSurface)

    def test_stub_submit_returns_success(self):
        stub = StubEUDatabaseSubmissionSurface()
        result = stub.submit_registration({"test": "payload"})
        assert result.success is True
        assert result.submission_id is not None
        assert result.submission_id.startswith("stub-submission-")
        assert result.error_code is None
        assert result.error_message is None

    def test_stub_update_returns_success(self):
        stub = StubEUDatabaseSubmissionSurface()
        result = stub.update_registration(
            registration_id="reg-1",
            payload={"test": "payload"},
        )
        assert result.success is True
        assert result.submission_id is not None
        assert result.submission_id.startswith("stub-update-")

    def test_stub_withdraw_returns_success(self):
        stub = StubEUDatabaseSubmissionSurface()
        result = stub.withdraw_registration(
            registration_id="reg-1",
            reason="Test withdrawal",
        )
        assert result.success is True
        assert result.submission_id is not None
        assert result.submission_id.startswith("stub-withdrawal-")


# ---------------------------------------------------------------------------
# EU Database Submission Result Tests
# ---------------------------------------------------------------------------

class TestEUDatabaseSubmissionResult:
    def test_success_factory(self):
        result = EUDatabaseSubmissionResult.success_result("sub-123")
        assert result.success is True
        assert result.submission_id == "sub-123"
        assert result.error_code is None
        assert result.error_message is None
        assert result.submitted_at is not None

    def test_success_factory_with_timestamp(self):
        result = EUDatabaseSubmissionResult.success_result(
            "sub-123",
            submitted_at="2026-04-20T00:00:00Z",
        )
        assert result.submitted_at == "2026-04-20T00:00:00Z"

    def test_failure_factory(self):
        result = EUDatabaseSubmissionResult.failure_result(
            error_code="ERR_001",
            error_message="Submission failed",
        )
        assert result.success is False
        assert result.submission_id is None
        assert result.error_code == "ERR_001"
        assert result.error_message == "Submission failed"


# ---------------------------------------------------------------------------
# Full Lifecycle Integration Tests
# ---------------------------------------------------------------------------

class TestFullLifecycle:
    def test_full_happy_path_lifecycle(self, engine, mock_event_log):
        # 1. Create PENDING registration
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
        )
        assert reg.state == RegistrationState.PENDING
        assert mock_event_log.append_event.call_count == 1

        # 2. Activate → ACTIVE
        activated = engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        assert activated.state == RegistrationState.ACTIVE
        assert mock_event_log.append_event.call_count == 2

        # 3. Update → UPDATED
        updated = engine.update(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert updated.state == RegistrationState.UPDATED
        assert mock_event_log.append_event.call_count == 3

        # 4. Withdraw → WITHDRAWN
        withdrawn = engine.withdraw(
            registration_id=reg.registration_id,
            triggered_by="Engineering",
        )
        assert withdrawn.state == RegistrationState.WITHDRAWN
        assert withdrawn.is_terminal() is True
        assert mock_event_log.append_event.call_count == 4

    def test_all_events_have_correct_event_types(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
        )
        engine.activate(
            registration_id=reg.registration_id,
            art9_package_ref="pkg-art9-1",
            conformity_pack_ref="pack-1",
            triggered_by="Engineering",
        )
        engine.update(registration_id=reg.registration_id, triggered_by="Engineering")
        engine.withdraw(registration_id=reg.registration_id, triggered_by="Engineering")

        calls = mock_event_log.append_event.call_args_list
        assert calls[0].kwargs["event_type"] == ART9_REGISTRATION_CREATED
        assert calls[1].kwargs["event_type"] == ART9_REGISTRATION_ACTIVATED
        assert calls[2].kwargs["event_type"] == ART9_REGISTRATION_UPDATED
        assert calls[3].kwargs["event_type"] == ART9_REGISTRATION_WITHDRAWN

    def test_trace_id_passed_through(self, engine, mock_event_log):
        reg = engine.create_registration(
            system_id="sys-1",
            annex_iii_category="biometric",
            triggered_by="Engineering",
            trace_id="my-trace-123",
        )
        call_kwargs = mock_event_log.append_event.call_args.kwargs
        assert call_kwargs["trace_id"] == "my-trace-123"
