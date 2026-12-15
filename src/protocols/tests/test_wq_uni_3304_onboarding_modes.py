"""Tests for WQ-UNI-3304 onboarding modes.

Covers REQ-3304-001..011: mode bindings, strength/consent enumerations,
authority layer mapping, pack eligibility, enterprise lock, default mode,
overlay/agent pack requirement enforcement.
"""

from __future__ import annotations

import threading

import pytest

from src.protocols.runtime.agencyos_local import onboarding as ob
from src.protocols.runtime.agencyos_local.onboarding import (
    eligibility,
    modes as modes_mod,
    selection as selection_mod,
)
from src.protocols.runtime.agencyos_local.onboarding.modes import (
    DEFAULT_MODE,
    MODE_BINDINGS,
    AuthorityLayer,
    ConsentLevel,
    Mode,
    ModeBinding,
    PreflightTolerance,
    StrengthProfile,
)
from src.protocols.runtime.agencyos_local.onboarding.selection import (
    ModeSelectionError,
    set_enterprise_enrolment,
)


@pytest.fixture(autouse=True)
def _reset_state():
    selection_mod.reset_selection()
    yield
    selection_mod.reset_selection()


# REQ-3304-001 — five canonical modes defined with complete attribute set
def test_five_canonical_modes_present():
    assert set(MODE_BINDINGS.keys()) == {
        Mode.M1,
        Mode.M2,
        Mode.M3,
        Mode.M4,
        Mode.M5,
    }
    for mode, binding in MODE_BINDINGS.items():
        assert isinstance(binding, ModeBinding)
        assert binding.mode is mode
        assert isinstance(binding.primary_authority_layer, AuthorityLayer)
        assert isinstance(binding.strength, StrengthProfile)
        assert isinstance(binding.consent, ConsentLevel)
        assert isinstance(binding.preflight_tolerance, PreflightTolerance)


def test_mode_bindings_are_immutable():
    with pytest.raises(TypeError):
        MODE_BINDINGS[Mode.M1] = MODE_BINDINGS[Mode.M2]  # type: ignore[index]
    binding = MODE_BINDINGS[Mode.M1]
    with pytest.raises(Exception):
        binding.strength = StrengthProfile.REGULATED_STRICT  # type: ignore[misc]


# REQ-3304-002 — closed strength profile set; each mode resolves to exactly one
def test_strength_profile_closed_set_and_unique_per_mode():
    closed = {
        StrengthProfile.LENIENT,
        StrengthProfile.OBSERVATION_FIRST,
        StrengthProfile.REGULATED_STRICT,
        StrengthProfile.AGENT_BOUNDED,
        StrengthProfile.ENTERPRISE_CANONICAL,
    }
    used = {b.strength for b in MODE_BINDINGS.values()}
    assert used == closed
    assert MODE_BINDINGS[Mode.M1].strength is StrengthProfile.LENIENT
    assert MODE_BINDINGS[Mode.M2].strength is StrengthProfile.OBSERVATION_FIRST
    assert MODE_BINDINGS[Mode.M3].strength is StrengthProfile.REGULATED_STRICT
    assert MODE_BINDINGS[Mode.M4].strength is StrengthProfile.AGENT_BOUNDED
    assert MODE_BINDINGS[Mode.M5].strength is StrengthProfile.ENTERPRISE_CANONICAL


# REQ-3304-003 — closed consent prompt level set; each mode resolves to exactly one
def test_consent_level_closed_set_and_unique_per_mode():
    closed = {
        ConsentLevel.LOW,
        ConsentLevel.MEDIUM,
        ConsentLevel.HIGH,
        ConsentLevel.BATCHED,
        ConsentLevel.ENTERPRISE_DEFINED,
    }
    used = {b.consent for b in MODE_BINDINGS.values()}
    assert used == closed
    assert MODE_BINDINGS[Mode.M1].consent is ConsentLevel.LOW
    assert MODE_BINDINGS[Mode.M2].consent is ConsentLevel.MEDIUM
    assert MODE_BINDINGS[Mode.M3].consent is ConsentLevel.HIGH
    assert MODE_BINDINGS[Mode.M4].consent is ConsentLevel.BATCHED
    assert MODE_BINDINGS[Mode.M5].consent is ConsentLevel.ENTERPRISE_DEFINED


# REQ-3304-004 — no new authority layer; uses Level 1 canonical four
def test_authority_layers_drawn_from_canonical_four():
    canonical = {
        AuthorityLayer.LOCAL,
        AuthorityLayer.LAN,
        AuthorityLayer.ENTERPRISE,
        AuthorityLayer.REGULATORY_DISCOVERY,
    }
    for binding in MODE_BINDINGS.values():
        assert binding.primary_authority_layer in canonical
    assert eligibility.default_authority_layer(Mode.M5) is AuthorityLayer.ENTERPRISE
    assert eligibility.default_authority_layer(Mode.M1) is AuthorityLayer.LOCAL


# REQ-3304-006 — preflight degradation tolerance: M1 degraded-OK, M2-M5 strict
def test_preflight_tolerance_per_mode():
    assert (
        MODE_BINDINGS[Mode.M1].preflight_tolerance
        is PreflightTolerance.DEGRADED_OK_ON_RESUME
    )
    for mode in (Mode.M2, Mode.M3, Mode.M4, Mode.M5):
        assert MODE_BINDINGS[mode].preflight_tolerance is PreflightTolerance.STRICT


# REQ-3304-008 — pack eligibility per mode
def test_eligible_rule_packs_per_mode():
    available = [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
        ("p_mon", eligibility.PACK_KIND_MONITORING),
        ("p_reg", eligibility.PACK_KIND_REGULATED_OVERLAY),
        ("p_agent", eligibility.PACK_KIND_AGENT_EXECUTION),
        ("p_ent", eligibility.PACK_KIND_ENTERPRISE),
    ]
    assert eligibility.eligible_rule_packs(Mode.M1, available) == [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
    ]
    assert eligibility.eligible_rule_packs(Mode.M2, available) == [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
        ("p_mon", eligibility.PACK_KIND_MONITORING),
    ]
    assert eligibility.eligible_rule_packs(Mode.M3, available) == [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
        ("p_mon", eligibility.PACK_KIND_MONITORING),
        ("p_reg", eligibility.PACK_KIND_REGULATED_OVERLAY),
    ]
    assert eligibility.eligible_rule_packs(Mode.M4, available) == [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
        ("p_agent", eligibility.PACK_KIND_AGENT_EXECUTION),
    ]
    assert eligibility.eligible_rule_packs(Mode.M5, available) == [
        ("p_default", eligibility.PACK_KIND_DEFAULT),
        ("p_ent", eligibility.PACK_KIND_ENTERPRISE),
    ]


def test_eligible_rule_packs_empty_input_returns_empty():
    assert eligibility.eligible_rule_packs(Mode.M3, []) == []


# REQ-3304-010 — selection mechanics
def test_default_mode_when_unselected_is_m2():
    assert ob.current_mode() is DEFAULT_MODE
    assert DEFAULT_MODE is Mode.M2


def test_record_selection_persists_in_process():
    assert ob.record_selection(Mode.M3) is Mode.M3
    assert ob.current_mode() is Mode.M3
    assert ob.record_selection(Mode.M1) is Mode.M1
    assert ob.current_mode() is Mode.M1


def test_record_selection_same_mode_is_noop():
    ob.record_selection(Mode.M2)
    assert ob.record_selection(Mode.M2) is Mode.M2


# REQ-3304-011 — M5 cannot be user-downgraded; enterprise lock forces M5
def test_enterprise_enrolment_forces_and_locks_m5():
    result = set_enterprise_enrolment(True)
    assert result is Mode.M5
    assert ob.current_mode() is Mode.M5
    with pytest.raises(ModeSelectionError):
        ob.record_selection(Mode.M3)
    assert ob.current_mode() is Mode.M5
    # Re-enrolment to M5 is a no-op and allowed
    assert ob.record_selection(Mode.M5) is Mode.M5
    # Un-enrolment restores selection to default
    set_enterprise_enrolment(False)
    assert ob.current_mode() is DEFAULT_MODE


def test_is_mode_change_allowed_rules():
    # same-mode no-op allowed
    assert eligibility.is_mode_change_allowed(Mode.M2, Mode.M2, False) is True
    # normal user transitions allowed
    assert eligibility.is_mode_change_allowed(Mode.M1, Mode.M3, False) is True
    # enterprise-enrolled cannot leave M5
    assert eligibility.is_mode_change_allowed(Mode.M5, Mode.M3, True) is False
    # enterprise-enrolled cannot enter non-M5
    assert eligibility.is_mode_change_allowed(Mode.M2, Mode.M1, True) is False
    # enterprise-enrolled M5 -> M5 allowed
    assert eligibility.is_mode_change_allowed(Mode.M5, Mode.M5, True) is True
    # defence-in-depth: non-downgradable mode without enrolment still rejects
    # downgrade (covers binding-table evolution where M5 might be reached
    # without enrolment).
    assert eligibility.is_mode_change_allowed(Mode.M5, Mode.M1, False) is False


def test_record_selection_thread_safe_concurrent_writers():
    results: list[Mode] = []
    barrier = threading.Barrier(8)

    def worker(target: Mode) -> None:
        barrier.wait()
        try:
            results.append(ob.record_selection(target))
        except ModeSelectionError:
            pass

    threads = [
        threading.Thread(target=worker, args=(m,))
        for m in (Mode.M1, Mode.M2, Mode.M3, Mode.M4) * 2
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert ob.current_mode() in {Mode.M1, Mode.M2, Mode.M3, Mode.M4}


def test_reset_selection_clears_both_selection_and_enrolment():
    set_enterprise_enrolment(True)
    assert ob.current_mode() is Mode.M5
    selection_mod.reset_selection()
    assert ob.current_mode() is DEFAULT_MODE


# REQ-3304-012 — public surface exported
def test_public_surface_exports():
    expected = {
        "Mode",
        "StrengthProfile",
        "ConsentLevel",
        "PreflightTolerance",
        "MODE_BINDINGS",
        "ModeBinding",
        "eligible_rule_packs",
        "default_authority_layer",
        "is_mode_change_allowed",
        "current_mode",
        "record_selection",
        "reset_selection",
    }
    assert expected.issubset(set(ob.__all__))


# Module-level guard: ModeSelectionError must remain a RuntimeError subclass
def test_mode_selection_error_is_runtime_error():
    assert issubclass(ModeSelectionError, RuntimeError)


# Force-touch `modes` module attribute for coverage of import-time wiring
def test_modes_module_default_mode_constant():
    assert modes_mod.DEFAULT_MODE is Mode.M2
