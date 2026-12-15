"""Tests for WQ-ARCH-14 — stamp EnforcementDecision.regulation_binding.

Covers:
  - stamp_regulation_binding helper (bound / unbound framework).
  - DispatchEnforcementBridge.evaluate_for_framework (stamped / unstamped).
  - PRISM _derive_regulatory_basis non-empty when bound, [] when not.
  - regression: existing evaluate_dispatch_admission path leaves
    regulation_binding=None (no cross-wiring).

The binding store persists to disk; every test uses an isolated tmp_path
data_path so the real runtime/data/regulation_version_bindings.json is never
touched. The gate is patched (mirroring test_wq_uni_161_enforcement_bridge.py)
so tests do not depend on the live UCL registry.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.compliance.regulation_binding_stamp import stamp_regulation_binding
from src.protocols.runtime.compliance.regulation_version_binding import (
    RegulationVersionBinding,
    RegulationVersionBindingStore,
)
from src.protocols.runtime.prism.enforcement_explainer import _derive_regulatory_basis


_BOUND_FRAMEWORK = "EU_AI_ACT"
_BOUND_VERSION = "2024-06"
_UNBOUND_FRAMEWORK = "NIS2"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_decision(control_id="UCL-003"):
    return EnforcementDecision(
        decision_id=str(uuid.uuid4()),
        enforcement_state=EnforcementState.ALLOWED,
        violation_id=str(uuid.uuid4()),
        control_id=control_id,
        tier=ViolationTier.T2,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=tuple(),
        exception_eligible=True,
        authority_required=None,
        temporal_context=_ts(),
    )


def make_store(tmp_path, *, with_binding: bool) -> RegulationVersionBindingStore:
    """Isolated store; optionally pre-ingested with a current EU_AI_ACT binding."""
    store = RegulationVersionBindingStore(
        data_path=tmp_path / "regulation_version_bindings.json"
    )
    if with_binding:
        store.ingest(
            RegulationVersionBinding(
                engine_id="eu_ai_act_compliance_v1",
                framework_id=_BOUND_FRAMEWORK,
                bound_version=_BOUND_VERSION,
                bound_effective_date="2024-06-01",
                ingested_at=_ts(),
                ingested_by="Architect",
                source_ref="https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
            )
        )
    return store


# ---------------------------------------------------------------------------
# Helper: stamp_regulation_binding
# ---------------------------------------------------------------------------

def test_stamp_bound_framework_sets_binding(tmp_path):
    """Bound framework -> regulation_binding.framework_id == framework_id."""
    store = make_store(tmp_path, with_binding=True)
    decision = make_decision()

    result = stamp_regulation_binding(decision, _BOUND_FRAMEWORK, store)

    assert result is decision
    assert result.regulation_binding is not None
    assert result.regulation_binding.framework_id == _BOUND_FRAMEWORK
    assert result.regulation_binding.bound_version == _BOUND_VERSION


def test_stamp_unbound_framework_is_noop(tmp_path):
    """Unbound framework -> regulation_binding stays None, decision unchanged."""
    store = make_store(tmp_path, with_binding=True)  # only EU_AI_ACT bound
    decision = make_decision()
    control_id_before = decision.control_id

    result = stamp_regulation_binding(decision, _UNBOUND_FRAMEWORK, store)

    assert result is decision
    assert result.regulation_binding is None
    # decision otherwise unchanged
    assert result.control_id == control_id_before


def test_stamp_empty_store_is_noop(tmp_path):
    """No binding ingested at all -> no-op, no error."""
    store = make_store(tmp_path, with_binding=False)
    decision = make_decision()

    result = stamp_regulation_binding(decision, _BOUND_FRAMEWORK, store)

    assert result.regulation_binding is None


# ---------------------------------------------------------------------------
# Helper + PRISM: regulatory_basis non-empty when bound, [] when not
# ---------------------------------------------------------------------------

def test_stamped_decision_yields_nonempty_prism_basis(tmp_path):
    store = make_store(tmp_path, with_binding=True)
    decision = stamp_regulation_binding(make_decision(), _BOUND_FRAMEWORK, store)

    basis = _derive_regulatory_basis(decision)

    assert basis == [f"{_BOUND_FRAMEWORK} (version {_BOUND_VERSION})"]


def test_unstamped_decision_yields_empty_prism_basis(tmp_path):
    store = make_store(tmp_path, with_binding=True)
    decision = stamp_regulation_binding(make_decision(), _UNBOUND_FRAMEWORK, store)

    assert _derive_regulatory_basis(decision) == []


# ---------------------------------------------------------------------------
# Bridge: evaluate_for_framework
# ---------------------------------------------------------------------------

def test_evaluate_for_framework_bound_stamps_and_explains(tmp_path):
    """evaluate_for_framework(bound) -> stamped; PRISM basis non-empty."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    store = make_store(tmp_path, with_binding=True)
    bridge = DispatchEnforcementBridge(binding_store=store)
    decision = make_decision()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_for_framework(
            framework_id=_BOUND_FRAMEWORK,
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
        )

    assert result.regulation_binding is not None
    assert result.regulation_binding.framework_id == _BOUND_FRAMEWORK
    assert _derive_regulatory_basis(result) == [
        f"{_BOUND_FRAMEWORK} (version {_BOUND_VERSION})"
    ]


def test_evaluate_for_framework_unbound_leaves_none(tmp_path):
    """evaluate_for_framework(unbound) -> regulation_binding None, basis []."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    store = make_store(tmp_path, with_binding=True)
    bridge = DispatchEnforcementBridge(binding_store=store)
    decision = make_decision()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_for_framework(
            framework_id=_UNBOUND_FRAMEWORK,
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
        )

    assert result.regulation_binding is None
    assert _derive_regulatory_basis(result) == []


def test_default_binding_store_is_constructed(tmp_path):
    """No binding_store supplied -> bridge still holds a usable store (default)."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    bridge = DispatchEnforcementBridge()
    assert isinstance(bridge._binding_store, RegulationVersionBindingStore)


# ---------------------------------------------------------------------------
# Regression: existing evaluate_dispatch_admission path is untouched
# ---------------------------------------------------------------------------

def test_existing_evaluate_path_leaves_binding_none(tmp_path):
    """Old path (evaluate_dispatch_admission) never stamps regulation_binding."""
    from src.protocols.runtime.dispatch.enforcement_bridge import DispatchEnforcementBridge

    store = make_store(tmp_path, with_binding=True)
    bridge = DispatchEnforcementBridge(binding_store=store)
    decision = make_decision()

    with patch.object(bridge, "_gate") as mock_gate:
        mock_gate.evaluate.return_value = decision
        result = bridge.evaluate_dispatch_admission(
            violation_id=decision.violation_id,
            control_id=decision.control_id,
            resolution_type=decision.resolution_type,
            unblocking_conditions=[],
        )

    assert result.regulation_binding is None
    assert _derive_regulatory_basis(result) == []
