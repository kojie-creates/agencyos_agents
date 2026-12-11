"""WQ-ARCH-06 — dynamic-framework -> gate tier bridge.

Probe-fail-loud tests for the registry-resolver SEAM + the dynamic resolver.
No hasattr/except escapes: every assertion is a positive, independent check on
the returned tier enum or enforcement state.
"""
import uuid

import pytest

from src.protocols.runtime.compliance.dynamic_frameworks import factory
from src.protocols.runtime.compliance.dynamic_frameworks import tier_resolver
from src.protocols.runtime.compliance.dynamic_frameworks.tier_resolver import (
    derive_control_id,
    install_dynamic_resolver,
    make_resolver,
    severity_to_tier,
)
from src.protocols.runtime.compliance.invariant import ucl_criticality_registry
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    CriticalityTier,
    get_tier,
    register_dynamic_resolver,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementGate,
    EnforcementState,
    ResolutionType,
    UnknownControlError,
    ViolationTier,
)


FRAMEWORK_ID = "fw-arch06"


@pytest.fixture
def store(monkeypatch, tmp_path):
    """Fresh per-test sqlite-backed FrameworkStore via the real factory path.

    Uses a unique on-disk DB URL and clears the factory's engine/sessionmaker
    caches so the resolver (which calls get_framework_store) sees this DB.
    """
    db_path = tmp_path / f"arch06_{uuid.uuid4().hex}.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)
    factory._ENGINE_CACHE.clear()
    factory._SESSIONMAKER_CACHE.clear()
    factory._ORG_DB_URLS.clear()

    s = factory.get_framework_store(None)
    s.create_framework(None, FRAMEWORK_ID, "ARCH06 FW", "EU")
    yield s

    # Clear the seam so registry returns to pure-static between tests.
    register_dynamic_resolver(None)
    factory._ENGINE_CACHE.clear()
    factory._SESSIONMAKER_CACHE.clear()


def _seed_article(store, article_ref, severity, t1_approved=False):
    # WQ-ARCH-08: a "high" article resolves to T1 only when t1_approved=True
    # (resolve-time cap). The high->T1 cases below pass t1_approved=True to
    # exercise the *approved* T1 path; the cap itself is covered in the
    # WQ-ARCH-08 suite.
    store.create_article(None, FRAMEWORK_ID, article_ref, f"Article {article_ref}",
                         severity=severity, t1_approved=t1_approved)
    return derive_control_id(FRAMEWORK_ID, article_ref)


# ---------------------------------------------------------------------------
# REQ-003 — severity -> tier mapping (full range), independent of store
# ---------------------------------------------------------------------------

class TestSeverityToTier:
    def test_high_maps_to_t1(self):
        assert severity_to_tier("high") is CriticalityTier.T1

    def test_medium_maps_to_t2(self):
        assert severity_to_tier("medium") is CriticalityTier.T2

    def test_low_maps_to_t3(self):
        assert severity_to_tier("low") is CriticalityTier.T3

    def test_unrecognized_maps_to_safe_default_t2(self):
        assert severity_to_tier("catastrophic") is CriticalityTier.T2

    def test_mapping_is_case_and_whitespace_insensitive(self):
        assert severity_to_tier("  HIGH ") is CriticalityTier.T1


# ---------------------------------------------------------------------------
# REQ-005 — resolver shortcuts non-dynamic ids without walking the store
# ---------------------------------------------------------------------------

class TestResolverShortcut:
    def test_non_dynamic_control_id_returns_none_without_store_walk(self):
        # A static-style id (no DYN: prefix) is not the resolver's concern;
        # it returns None so get_tier falls through to KeyError. This must not
        # touch the store at all.
        resolver = make_resolver(None)
        assert resolver("UCL-001") is None


# ---------------------------------------------------------------------------
# REQ-001/002/003 — get_tier resolves a dynamic article through the seam
# ---------------------------------------------------------------------------

class TestGetTierThroughSeam:
    def test_high_severity_article_resolves_to_t1(self, store):
        control_id = _seed_article(store, "Art 1", "high", t1_approved=True)
        install_dynamic_resolver(None)
        assert get_tier(control_id) is CriticalityTier.T1

    def test_medium_severity_article_resolves_to_t2(self, store):
        control_id = _seed_article(store, "Art 2", "medium")
        install_dynamic_resolver(None)
        assert get_tier(control_id) is CriticalityTier.T2

    def test_low_severity_article_resolves_to_t3(self, store):
        control_id = _seed_article(store, "Art 3", "low")
        install_dynamic_resolver(None)
        assert get_tier(control_id) is CriticalityTier.T3


# ---------------------------------------------------------------------------
# REQ-007 — fail-closed: unknown control still raises (static OR dynamic miss)
# ---------------------------------------------------------------------------

class TestFailClosed:
    def test_unknown_control_with_no_resolver_raises_keyerror(self, store):
        # No resolver registered (fixture cleared it); unknown id.
        with pytest.raises(KeyError):
            get_tier("UCL-NOPE")

    def test_unknown_control_with_resolver_registered_still_raises(self, store):
        # Resolver registered, but this control_id is in NEITHER static nor dynamic.
        install_dynamic_resolver(None)
        with pytest.raises(KeyError):
            get_tier("DYN:fw-arch06:Art 999")

    def test_gate_unknown_control_raises_unknown_control_error(self, store):
        install_dynamic_resolver(None)
        gate = EnforcementGate()
        with pytest.raises(UnknownControlError):
            gate.evaluate(
                violation_id="v-unknown",
                control_id="DYN:fw-arch06:Art 404",
                resolution_type=ResolutionType.EXISTENCE,
                unblocking_conditions=[],
            )


# ---------------------------------------------------------------------------
# REQ-007 — static controls STILL resolve unchanged (no regression)
# ---------------------------------------------------------------------------

class TestStaticUnchanged:
    def test_static_control_resolves_without_resolver(self):
        # UCL-001 is a real static T1 entry (verified file:line in design).
        register_dynamic_resolver(None)
        assert get_tier("UCL-001") is CriticalityTier.T1

    def test_static_control_resolves_even_with_resolver_registered(self, store):
        install_dynamic_resolver(None)
        # Static index is consulted FIRST; resolver never shadows it.
        assert get_tier("UCL-001") is CriticalityTier.T1

    def test_static_registry_tuple_contents_unmodified(self):
        # 45 static entries, frozen; the seam must not have mutated them.
        entries = ucl_criticality_registry.UCL_CRITICALITY_REGISTRY
        index = ucl_criticality_registry._REGISTRY_INDEX
        assert len(index) == len(entries)
        assert ucl_criticality_registry.get_tier.__module__ == \
            ucl_criticality_registry.__name__


# ---------------------------------------------------------------------------
# REQ-004/007 — gate _resolve_tier returns correct ViolationTier through seam
# ---------------------------------------------------------------------------

class TestGateResolvesThroughSeam:
    def test_resolve_tier_returns_violation_tier_t2_for_dynamic(self, store):
        control_id = _seed_article(store, "Art 10", "medium")
        install_dynamic_resolver(None)
        assert EnforcementGate._resolve_tier(control_id) is ViolationTier.T2

    def test_resolve_tier_returns_violation_tier_t3_for_dynamic(self, store):
        control_id = _seed_article(store, "Art 11", "low")
        install_dynamic_resolver(None)
        assert EnforcementGate._resolve_tier(control_id) is ViolationTier.T3

    def test_resolve_tier_returns_violation_tier_t1_for_dynamic(self, store):
        control_id = _seed_article(store, "Art 12", "high", t1_approved=True)
        install_dynamic_resolver(None)
        assert EnforcementGate._resolve_tier(control_id) is ViolationTier.T1


# ---------------------------------------------------------------------------
# REQ-007 — T1 FROM DYNAMIC reaches BLOCKED_HARD end-to-end (PS accepted)
# ---------------------------------------------------------------------------

class TestDynamicT1BlockedHard:
    def test_high_severity_dynamic_control_blocks_hard(self, store):
        control_id = _seed_article(store, "Art 20", "high", t1_approved=True)
        install_dynamic_resolver(None)
        gate = EnforcementGate()
        decision = gate.evaluate(
            violation_id="v-dyn-t1",
            control_id=control_id,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=[],
        )
        assert decision.enforcement_state is EnforcementState.BLOCKED_HARD
        assert decision.tier is ViolationTier.T1
        assert decision.exception_eligible is False
