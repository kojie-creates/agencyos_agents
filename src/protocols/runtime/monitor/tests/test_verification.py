"""AssuranceStatus + VerificationResult tests (WQ-UNI-3376)."""
from __future__ import annotations

import pytest

from src.protocols.runtime.monitor import (
    AssuranceStatus,
    MonitorTarget,
    VerificationResult,
)


def test_assurance_status_has_five_values():
    values = {s.value for s in AssuranceStatus}
    assert values == {"current", "stale", "failed", "saturated", "unknown"}


def test_verification_result_defaults():
    r = VerificationResult(
        monitor_id="m1",
        target=MonitorTarget.monitor,
        status=AssuranceStatus.current,
    )
    assert r.evidence == {}
    assert "T" in r.observed_at
    assert r.notes is None


def test_blank_monitor_id_rejected():
    with pytest.raises(ValueError, match="monitor_id"):
        VerificationResult(
            monitor_id="",
            target=MonitorTarget.monitor,
            status=AssuranceStatus.current,
        )


def test_to_dict_includes_target_and_status_values():
    r = VerificationResult(
        monitor_id="m1",
        target=MonitorTarget.claim_gate,
        status=AssuranceStatus.stale,
        evidence={"k": "v"},
        notes="reload pending",
    )
    d = r.to_dict()
    assert d["target"] == "claim_gate"
    assert d["status"] == "stale"
    assert d["evidence"] == {"k": "v"}
    assert d["notes"] == "reload pending"
