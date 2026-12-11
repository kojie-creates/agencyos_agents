"""Tests for Authority Scope Drift Detector (WQ-UNI-3362)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.governance.authority_drift import (
    AuthorityDriftDetector,
    AuthorityDriftFinding,
    AuthorityScopeSnapshot,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snapshot(
    actor_id: str = "actor-1",
    tools: dict | None = None,
    credentials: list | None = None,
    service_accounts: list | None = None,
    roles: list | None = None,
) -> AuthorityScopeSnapshot:
    detector = AuthorityDriftDetector()
    return detector.snapshot(
        actor_id=actor_id,
        tools=tools or {"read_file": ["read"], "write_file": ["write"]},
        credentials=credentials or ["cred-a"],
        service_accounts=service_accounts or ["sa-1"],
        roles=roles or ["role-engineer"],
    )


# ---------------------------------------------------------------------------
# REQ-3362-001: AuthorityScopeSnapshot captures all fields
# ---------------------------------------------------------------------------

def test_snapshot_captures_all_fields() -> None:
    snap = _make_snapshot(
        tools={"read_file": ["read"], "write_file": ["write"]},
        credentials=["cred-a", "cred-b"],
        service_accounts=["sa-1", "sa-2"],
        roles=["role-engineer", "role-qa"],
    )
    assert snap.actor_id == "actor-1"
    assert snap.tool_permissions == {"read_file": ["read"], "write_file": ["write"]}
    assert snap.credentials == ["cred-a", "cred-b"]
    assert snap.service_accounts == ["sa-1", "sa-2"]
    assert snap.delegated_roles == ["role-engineer", "role-qa"]
    assert snap.captured_at
    assert len(snap.snapshot_hash) == 64  # SHA-256


def test_snapshot_hash_deterministic() -> None:
    detector = AuthorityDriftDetector()
    s1 = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    s2 = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    assert s1.snapshot_hash == s2.snapshot_hash


def test_snapshot_hash_changes_with_content() -> None:
    detector = AuthorityDriftDetector()
    s1 = detector.snapshot("a", {"t": ["r"]}, ["c1"], ["sa"], ["r"])
    s2 = detector.snapshot("a", {"t": ["r"]}, ["c2"], ["sa"], ["r"])
    assert s1.snapshot_hash != s2.snapshot_hash


def test_snapshot_to_dict_and_back() -> None:
    snap = _make_snapshot()
    d = snap.to_dict()
    restored = AuthorityScopeSnapshot.from_dict(d)
    assert restored.actor_id == snap.actor_id
    assert restored.tool_permissions == snap.tool_permissions
    assert restored.credentials == snap.credentials
    assert restored.service_accounts == snap.service_accounts
    assert restored.delegated_roles == snap.delegated_roles
    assert restored.snapshot_hash == snap.snapshot_hash


# ---------------------------------------------------------------------------
# REQ-3362-003: detect() returns empty for identical snapshots
# ---------------------------------------------------------------------------

def test_detect_identical_snapshots_returns_empty() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    assert findings == []


def test_detect_raises_on_actor_mismatch() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("b", {"t": ["r"]}, ["c"], ["sa"], ["r"])
    with pytest.raises(ValueError, match="different actors"):
        detector.detect(prior, current)


# ---------------------------------------------------------------------------
# REQ-3362-002: detect() finds all dimension types
# ---------------------------------------------------------------------------

def test_detect_tool_added() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t1": ["r"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t1": ["r"], "t2": ["w"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    tool_added = [f for f in findings if f.dimension == "tool_added"]
    assert len(tool_added) == 1
    assert tool_added[0].severity == "medium"
    assert "t2" in tool_added[0].current_value


def test_detect_tool_removed() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t1": ["r"], "t2": ["w"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t1": ["r"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    tool_removed = [f for f in findings if f.dimension == "tool_removed"]
    assert len(tool_removed) == 1
    assert tool_removed[0].severity == "low"


def test_detect_permission_expanded() -> None:
    """REQ-3362-007: permission expansion detection."""
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t1": ["read"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t1": ["read", "write", "execute"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    expanded = [f for f in findings if f.dimension == "permission_expanded"]
    assert len(expanded) == 1
    assert expanded[0].severity == "high"
    assert "write" in expanded[0].current_value
    assert "execute" in expanded[0].current_value


def test_detect_credential_added_and_removed() -> None:
    """REQ-3362-007: inherited credential expansion detection."""
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["r"]}, ["cred-a"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t": ["r"]}, ["cred-a", "cred-b"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    cred_added = [f for f in findings if f.dimension == "credential_added"]
    assert len(cred_added) == 1
    assert cred_added[0].severity == "medium"
    assert "cred-b" in cred_added[0].current_value

    # Also test credential removed
    prior2 = current
    current2 = detector.snapshot("a", {"t": ["r"]}, ["cred-a"], ["sa"], ["r"])
    findings2 = detector.detect(prior2, current2)
    cred_removed = [f for f in findings2 if f.dimension == "credential_removed"]
    assert len(cred_removed) == 1
    assert cred_removed[0].severity == "low"


def test_detect_service_account_changed() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa-1"], ["r"])
    current = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa-2"], ["r"])
    findings = detector.detect(prior, current)
    sa_changes = [f for f in findings if f.dimension == "service_account_changed"]
    assert len(sa_changes) == 1
    assert sa_changes[0].severity == "high"


def test_detect_service_account_ambiguity() -> None:
    """REQ-3362-007: SA ambiguity when same IDs but different hash.

    Simulate SA ambiguity by creating two snapshots with identical SA lists
    but different non-SA content that produces a hash mismatch. The detector
    flags this as SA ambiguity when SA sets match but hash differs and no
    other dimension changes are detected (tool/cred/roles all match).
    """
    detector = AuthorityDriftDetector()
    # Use direct construction to force identical fields except SA hash
    # Both have same SA list but with different captured_at and some
    # structural difference that doesn't change tool/cred/role sets
    # We create a scenario where only the snapshot_hash differs while
    # all other dimensions are identical.
    s1 = AuthorityScopeSnapshot(
        actor_id="a",
        tool_permissions={"t": ["r"]},
        credentials=["c"],
        service_accounts=["sa-1"],
        delegated_roles=["r"],
        captured_at="2026-01-01T00:00:00",
        snapshot_hash="aaaa111122223333444455556666777788889999",
    )
    s2 = AuthorityScopeSnapshot(
        actor_id="a",
        tool_permissions={"t": ["r"]},
        credentials=["c"],
        service_accounts=["sa-1"],
        delegated_roles=["r"],
        captured_at="2026-01-02T00:00:00",
        snapshot_hash="bbbb111122223333444455556666777788889999",
    )
    findings = detector.detect(s1, s2)
    ambiguity = [f for f in findings if f.dimension == "service_account_ambiguity"]
    assert len(ambiguity) == 1
    assert ambiguity[0].severity == "high"


def test_detect_delegated_role_added_and_removed() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["role-engineer"])
    current = detector.snapshot("a", {"t": ["r"]}, ["c"], ["sa"], ["role-engineer", "role-admin"])
    findings = detector.detect(prior, current)
    role_added = [f for f in findings if f.dimension == "delegated_role_added"]
    assert len(role_added) == 1
    assert role_added[0].severity == "high"
    assert "role-admin" in role_added[0].current_value

    # Role removed
    findings2 = detector.detect(current, prior)
    role_removed = [f for f in findings2 if f.dimension == "delegated_role_removed"]
    assert len(role_removed) == 1
    assert role_removed[0].severity == "low"


# ---------------------------------------------------------------------------
# REQ-3362-004: requires_reattestation() True for high-severity findings
# ---------------------------------------------------------------------------

def test_requires_reattestation_high_severity() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["read"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t": ["read", "write"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    assert detector.requires_reattestation(findings) is True


def test_requires_reattestation_no_high_severity() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t1": ["r"], "t2": ["w"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t1": ["r"]}, ["c"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    # Only tool_removed (low severity)
    assert all(f.severity == "low" for f in findings)
    assert detector.requires_reattestation(findings) is False


def test_requires_reattestation_empty_findings() -> None:
    detector = AuthorityDriftDetector()
    assert detector.requires_reattestation([]) is False


# ---------------------------------------------------------------------------
# REQ-3362-007: Benign unchanged scope
# ---------------------------------------------------------------------------

def test_benign_unchanged_scope_no_findings() -> None:
    """REQ-3362-007: benign unchanged scope produces zero findings."""
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t1": ["r", "w"]}, ["c1", "c2"], ["sa-1"], ["r1", "r2"])
    current = detector.snapshot("a", {"t1": ["r", "w"]}, ["c1", "c2"], ["sa-1"], ["r1", "r2"])
    findings = detector.detect(prior, current)
    assert findings == []
    assert detector.requires_reattestation(findings) is False
    assert detector.max_severity(findings) == "none"


# ---------------------------------------------------------------------------
# to_receipt_finding
# ---------------------------------------------------------------------------

def test_to_receipt_finding() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["read"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t": ["read", "write"]}, ["c", "c2"], ["sa"], ["r"])
    findings = detector.detect(prior, current)
    receipt_findings = detector.to_receipt_finding(findings)
    assert isinstance(receipt_findings, list)
    assert len(receipt_findings) == len(findings)
    for rf in receipt_findings:
        assert "dimension" in rf
        assert "severity" in rf
        assert "actor_id" in rf


# ---------------------------------------------------------------------------
# to_bundle_posture
# ---------------------------------------------------------------------------

def test_to_bundle_posture_with_findings() -> None:
    detector = AuthorityDriftDetector()
    prior = detector.snapshot("a", {"t": ["read"]}, ["c"], ["sa"], ["r"])
    current = detector.snapshot("a", {"t": ["read", "write"]}, ["c"], ["sa-2"], ["r"])
    findings = detector.detect(prior, current)
    posture = detector.to_bundle_posture(findings)
    assert posture["authority_drift_detected"] is True
    assert posture["finding_count"] == len(findings)
    assert posture["max_severity"] == "high"
    assert posture["requires_reattestation"] is True
    assert "permission_expanded" in posture["dimensions_affected"]


def test_to_bundle_posture_no_findings() -> None:
    detector = AuthorityDriftDetector()
    posture = detector.to_bundle_posture([])
    assert posture["authority_drift_detected"] is False
    assert posture["finding_count"] == 0
    assert posture["max_severity"] == "none"
    assert posture["requires_reattestation"] is False
    assert posture["dimensions_affected"] == []


# ---------------------------------------------------------------------------
# max_severity
# ---------------------------------------------------------------------------

def test_max_severity() -> None:
    detector = AuthorityDriftDetector()
    assert detector.max_severity([]) == "none"

    findings = [
        AuthorityDriftFinding(
            dimension="tool_removed", actor_id="a",
            prior_value="t", current_value="(none)",
            severity="low", detected_at="2026-01-01T00:00:00",
        ),
        AuthorityDriftFinding(
            dimension="permission_expanded", actor_id="a",
            prior_value="t:[r]", current_value="t:[r,w]",
            severity="high", detected_at="2026-01-01T00:00:00",
        ),
    ]
    assert detector.max_severity(findings) == "high"


# ---------------------------------------------------------------------------
# Finding.to_dict
# ---------------------------------------------------------------------------

def test_finding_to_dict() -> None:
    finding = AuthorityDriftFinding(
        dimension="tool_added",
        actor_id="a",
        prior_value="(none)",
        current_value="t2: [w]",
        severity="medium",
        detected_at="2026-01-01T00:00:00",
    )
    d = finding.to_dict()
    assert d["dimension"] == "tool_added"
    assert d["actor_id"] == "a"
    assert d["severity"] == "medium"
