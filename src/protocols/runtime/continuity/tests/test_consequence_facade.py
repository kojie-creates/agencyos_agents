"""WQ-UNI-3418 — facade re-export contract for runtime.continuity.consequence.

Asserts the continuity facade exposes the actual WQ-UNI-3277
executed-against-policy incident symbols and re-exports them
object-identically. Behavior tests for the underlying incident
state-machine live in tests/compliance/incidents/ and are not duplicated
here.
"""
from __future__ import annotations

import runtime.continuity.consequence as facade
from src.protocols.runtime.compliance import incidents as src_incidents


INCIDENT_EXPORTS = [
    "AccountabilityOwner",
    "BypassState",
    "BypassStateDowngradeError",
    "DetectionTrigger",
    "ExecutedAgainstPolicyIncident",
    "IncidentState",
    "RemediationLink",
    "SelfVerificationError",
    "can_transition",
    "transition",
]

SPECULATIVE_NAMES = ["IncidentRecord", "IncidentHandle", "record_incident"]


def test_package_import():
    from src.protocols.runtime.continuity import consequence as imported

    assert imported is facade


def test_facade_exposes_incident_exports():
    for name in INCIDENT_EXPORTS:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_all_covers_exports():
    expected = set(INCIDENT_EXPORTS)
    assert expected.issubset(set(facade.__all__))


def test_incident_exports_object_identity():
    assert facade.ExecutedAgainstPolicyIncident is src_incidents.ExecutedAgainstPolicyIncident
    assert facade.IncidentState is src_incidents.IncidentState
    assert facade.transition is src_incidents.transition
    assert facade.can_transition is src_incidents.can_transition
    assert facade.AccountabilityOwner is src_incidents.AccountabilityOwner
    assert facade.BypassState is src_incidents.BypassState
    assert facade.BypassStateDowngradeError is src_incidents.BypassStateDowngradeError
    assert facade.DetectionTrigger is src_incidents.DetectionTrigger
    assert facade.RemediationLink is src_incidents.RemediationLink
    assert facade.SelfVerificationError is src_incidents.SelfVerificationError


def test_no_speculative_names_exported():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(facade, name), f"facade unexpectedly exposes {name}"
        assert name not in facade.__all__


def test_no_runtime_memory_path_used():
    src_file = (facade.__file__ or "").replace("\\", "/")
    assert "runtime/memory/" not in src_file
    for name in INCIDENT_EXPORTS:
        obj = getattr(facade, name)
        mod = getattr(obj, "__module__", "")
        assert not mod.startswith("runtime.memory"), f"{name} sourced from src.protocols.runtime.memory"
