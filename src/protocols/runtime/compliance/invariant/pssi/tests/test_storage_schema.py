"""
OBEXGATE PSSI — Storage Schema Tests
WQ-UNI-406 Phase 3 — Deliverable 3 (Test Coverage)

Requirements:
  - DSIRetentionPolicy.default_policy() returns correct values
  - DSIRetentionPeriod dataclass fields correct
  - All enums have expected members
  - DSISignalRecord has no user_id field (identifier separation)
  - DSIKeyStoreLinkage.from_dict validation
  - DSIAccessAuditEntry.from_dict validation
  - Coverage target: 100%
"""

from __future__ import annotations

from src.protocols.runtime.compliance.invariant.pssi.storage_schema import (
    DSILogType,
    DSIRetentionTier,
    DSIAccessRole,
    DSIComplianceFramework,
    DSIRetentionPeriod,
    DSIRetentionPolicy,
    DSISignalRecord,
    DSIAccessAuditEntry,
    DSIKeyStoreLinkage,
)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

def test_dsi_log_type_members():
    assert DSILogType.DSI_SIGNAL.value == "dsi_signal"
    assert DSILogType.DSI_ACCESS_LOG.value == "dsi_access_log"
    assert DSILogType.DSI_LINKAGE.value == "dsi_linkage"
    assert len(DSILogType) == 3
    print("  DSILogType members OK")


def test_dsi_retention_tier_members():
    assert DSIRetentionTier.ONLINE.value == "online"
    assert DSIRetentionTier.ARCHIVED.value == "archived"
    assert DSIRetentionTier.PURGED.value == "purged"
    assert len(DSIRetentionTier) == 3
    print("  DSIRetentionTier members OK")


def test_dsi_access_role_members():
    assert DSIAccessRole.GOVERNANCE_OPERATOR.value == "governance_operator"
    assert DSIAccessRole.COMPLIANCE_AUDITOR.value == "compliance_auditor"
    assert DSIAccessRole.DATA_SUBJECT.value == "data_subject"
    assert len(DSIAccessRole) == 3
    print("  DSIAccessRole members OK")


def test_dsi_compliance_framework_members():
    assert DSIComplianceFramework.GDPR_ARTICLE_5.value == "gdpr_article_5"
    assert DSIComplianceFramework.GDPR_ARTICLE_4.value == "gdpr_article_4"
    assert DSIComplianceFramework.GDPR_ARTICLE_17.value == "gdpr_article_17"
    assert DSIComplianceFramework.INTERNAL_POLICY.value == "internal_policy"
    assert len(DSIComplianceFramework) == 4
    print("  DSIComplianceFramework members OK")


# ---------------------------------------------------------------------------
# DSIRetentionPeriod
# ---------------------------------------------------------------------------

def test_dsi_retention_period_fields():
    rp = DSIRetentionPeriod(
        duration_days=90,
        tier=DSIRetentionTier.ONLINE,
        description="test description",
    )
    assert rp.duration_days == 90
    assert rp.tier == DSIRetentionTier.ONLINE
    assert rp.description == "test description"
    print("  DSIRetentionPeriod fields OK")


def test_dsi_retention_period_to_dict():
    rp = DSIRetentionPeriod(
        duration_days=90,
        tier=DSIRetentionTier.ONLINE,
        description="test",
    )
    d = rp.to_dict()
    assert d["duration_days"] == 90
    assert d["tier"] == "online"
    assert d["description"] == "test"
    print("  DSIRetentionPeriod.to_dict OK")


# ---------------------------------------------------------------------------
# DSIRetentionPolicy
# ---------------------------------------------------------------------------

def test_dsi_retention_policy_default_policy_values():
    policy = DSIRetentionPolicy.default_policy()

    # Policy ID
    assert policy.policy_id == "dsi-signal-default"

    # Log type
    assert policy.log_type == DSILogType.DSI_SIGNAL

    # ONLINE: 90 days
    assert policy.online_retention.duration_days == 90
    assert policy.online_retention.tier == DSIRetentionTier.ONLINE
    assert "90 days" in policy.online_retention.description

    # ARCHIVED: 365 days (1 year)
    assert policy.archived_retention.duration_days == 365
    assert policy.archived_retention.tier == DSIRetentionTier.ARCHIVED
    assert "1 year" in policy.archived_retention.description

    # HARD CAP: 18 months = 548 days
    assert policy.hard_cap_days == 548

    # Compliance framework
    assert policy.compliance_framework == DSIComplianceFramework.GDPR_ARTICLE_5

    # Notes present
    assert policy.notes is not None
    assert "18-month" in policy.notes

    print("  DSIRetentionPolicy.default_policy() values OK")


def test_dsi_retention_policy_to_dict():
    policy = DSIRetentionPolicy.default_policy()
    d = policy.to_dict()
    assert d["policy_id"] == "dsi-signal-default"
    assert d["log_type"] == "dsi_signal"
    assert d["online_retention"]["duration_days"] == 90
    assert d["archived_retention"]["duration_days"] == 365
    assert d["hard_cap_days"] == 548
    assert d["compliance_framework"] == "gdpr_article_5"
    print("  DSIRetentionPolicy.to_dict OK")


def test_dsi_retention_policy_custom():
    policy = DSIRetentionPolicy(
        policy_id="custom-policy",
        log_type=DSILogType.DSI_ACCESS_LOG,
        online_retention=DSIRetentionPeriod(30, DSIRetentionTier.ONLINE, "30-day online"),
        archived_retention=DSIRetentionPeriod(180, DSIRetentionTier.ARCHIVED, "180-day archive"),
        hard_cap_days=365,
        compliance_framework=DSIComplianceFramework.INTERNAL_POLICY,
        notes="custom notes",
    )
    assert policy.policy_id == "custom-policy"
    assert policy.online_retention.duration_days == 30
    assert policy.archived_retention.duration_days == 180
    assert policy.hard_cap_days == 365
    assert policy.notes == "custom notes"
    print("  DSIRetentionPolicy custom OK")


# ---------------------------------------------------------------------------
# DSISignalRecord — identifier separation: no user_id field
# ---------------------------------------------------------------------------

def test_dsi_signal_record_no_user_id():
    """DSISignalRecord must NOT have a user_id field (Art 4(5) GDPR)."""
    fields = [f.name for f in DSISignalRecord.__dataclass_fields__.values()]
    assert "user_id" not in fields, "DSISignalRecord must not contain user_id field"
    print("  DSISignalRecord identifier separation (no user_id) OK")


def test_dsi_signal_record_fields():
    record = DSISignalRecord(
        signal_id="sig-001",
        instance_id="instance-001",
        score=0.85,
        factors=("confidence_score", "hesitation_latency"),
        latency_ms=500,
        captured_at="2026-04-21T10:00:00Z",
        weights_used={"w1": 0.5},
        trace_id="trace-001",
        turn_number=1,
    )
    assert record.signal_id == "sig-001"
    assert record.instance_id == "instance-001"
    assert record.score == 0.85
    assert record.factors == ("confidence_score", "hesitation_latency")
    assert record.latency_ms == 500
    assert record.captured_at == "2026-04-21T10:00:00Z"
    assert record.weights_used == {"w1": 0.5}
    assert record.trace_id == "trace-001"
    assert record.turn_number == 1
    print("  DSISignalRecord fields OK")


def test_dsi_signal_record_to_dict():
    record = DSISignalRecord(
        signal_id="sig-002",
        instance_id="inst-002",
        score=0.5,
        factors=("revision_behavior",),
        latency_ms=2000,
        captured_at="2026-04-21T12:00:00Z",
        weights_used={"w1": 0.3, "w2": 0.7},
        trace_id="trace-002",
        turn_number=5,
    )
    d = record.to_dict()
    assert d["signal_id"] == "sig-002"
    assert d["instance_id"] == "inst-002"
    assert d["score"] == 0.5
    assert d["factors"] == ["revision_behavior"]
    assert d["latency_ms"] == 2000
    assert d["captured_at"] == "2026-04-21T12:00:00Z"
    assert d["weights_used"] == {"w1": 0.3, "w2": 0.7}
    assert d["trace_id"] == "trace-002"
    assert d["turn_number"] == 5
    print("  DSISignalRecord.to_dict OK")


def test_dsi_signal_record_from_dict_valid():
    data = {
        "signal_id": "sig-003",
        "instance_id": "inst-003",
        "score": 0.75,
        "factors": ["confidence_score"],
        "latency_ms": 1000,
        "captured_at": "2026-04-21T14:00:00Z",
        "weights_used": {},
        "trace_id": "trace-003",
        "turn_number": 10,
    }
    record = DSISignalRecord.from_dict(data)
    assert record.signal_id == "sig-003"
    assert record.score == 0.75
    print("  DSISignalRecord.from_dict valid OK")


def test_dsi_signal_record_from_dict_missing_fields():
    # Missing required field
    data = {
        "signal_id": "sig-004",
        "instance_id": "inst-004",
        # missing score, factors, latency_ms, captured_at, weights_used, trace_id, turn_number
    }
    try:
        DSISignalRecord.from_dict(data)
        raise AssertionError("Should have raised ValueError")
    except ValueError as e:
        assert "missing required fields" in str(e)
    print("  DSISignalRecord.from_dict missing fields OK")


# ---------------------------------------------------------------------------
# DSIAccessAuditEntry
# ---------------------------------------------------------------------------

def test_dsi_access_audit_entry_fields():
    entry = DSIAccessAuditEntry(
        access_id="acc-001",
        signal_id="sig-001",
        accessor_role=DSIAccessRole.COMPLIANCE_AUDITOR,
        accessor_identity="auditor_001",
        instance_id="inst-001",
        access_purpose="compliance_audit",
        accessed_at="2026-04-21T10:00:00Z",
        access_type="read",
    )
    assert entry.access_id == "acc-001"
    assert entry.signal_id == "sig-001"
    assert entry.accessor_role == DSIAccessRole.COMPLIANCE_AUDITOR
    assert entry.accessor_identity == "auditor_001"
    assert entry.instance_id == "inst-001"
    assert entry.access_purpose == "compliance_audit"
    assert entry.accessed_at == "2026-04-21T10:00:00Z"
    assert entry.access_type == "read"
    print("  DSIAccessAuditEntry fields OK")


def test_dsi_access_audit_entry_to_dict():
    entry = DSIAccessAuditEntry(
        access_id="acc-002",
        signal_id="sig-002",
        accessor_role=DSIAccessRole.DATA_SUBJECT,
        accessor_identity="user_042",
        instance_id="inst-002",
        access_purpose="gdpr_article_17_erasure",
        accessed_at="2026-04-21T11:00:00Z",
        access_type="delete",
    )
    d = entry.to_dict()
    assert d["access_id"] == "acc-002"
    assert d["accessor_role"] == "data_subject"
    assert d["access_type"] == "delete"
    print("  DSIAccessAuditEntry.to_dict OK")


def test_dsi_access_audit_entry_from_dict_valid():
    data = {
        "access_id": "acc-003",
        "signal_id": "sig-003",
        "accessor_role": "governance_operator",
        "accessor_identity": "gov_op_001",
        "instance_id": "inst-003",
        "access_purpose": "retention_tier_transition",
        "accessed_at": "2026-04-21T12:00:00Z",
        "access_type": "archive",
    }
    entry = DSIAccessAuditEntry.from_dict(data)
    assert entry.accessor_role == DSIAccessRole.GOVERNANCE_OPERATOR
    assert entry.access_type == "archive"
    print("  DSIAccessAuditEntry.from_dict valid OK")


def test_dsi_access_audit_entry_from_dict_missing_fields():
    data = {
        "access_id": "acc-004",
        "signal_id": "sig-004",
        # missing accessor_role, accessor_identity, instance_id, access_purpose, accessed_at, access_type
    }
    try:
        DSIAccessAuditEntry.from_dict(data)
        raise AssertionError("Should have raised ValueError")
    except ValueError as e:
        assert "missing required fields" in str(e)
    print("  DSIAccessAuditEntry.from_dict missing fields OK")


# ---------------------------------------------------------------------------
# DSIKeyStoreLinkage
# ---------------------------------------------------------------------------

def test_dsi_key_store_linkage_fields():
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-001",
        signal_id="sig-001",
        instance_id="inst-001",
        encrypted_user_binding="enc_binding_xyz",
        created_at="2026-04-21T10:00:00Z",
        purpose="data_subject_rights",
    )
    assert linkage.linkage_id == "link-001"
    assert linkage.signal_id == "sig-001"
    assert linkage.instance_id == "inst-001"
    assert linkage.encrypted_user_binding == "enc_binding_xyz"
    assert linkage.created_at == "2026-04-21T10:00:00Z"
    assert linkage.purpose == "data_subject_rights"
    print("  DSIKeyStoreLinkage fields OK")


def test_dsi_key_store_linkage_to_dict():
    linkage = DSIKeyStoreLinkage(
        linkage_id="link-002",
        signal_id="sig-002",
        instance_id="inst-002",
        encrypted_user_binding="enc_abc123",
        created_at="2026-04-21T11:00:00Z",
        purpose="right_to_erasure",
    )
    d = linkage.to_dict()
    assert d["linkage_id"] == "link-002"
    assert d["encrypted_user_binding"] == "enc_abc123"
    assert d["purpose"] == "right_to_erasure"
    print("  DSIKeyStoreLinkage.to_dict OK")


def test_dsi_key_store_linkage_from_dict_valid():
    data = {
        "linkage_id": "link-003",
        "signal_id": "sig-003",
        "instance_id": "inst-003",
        "encrypted_user_binding": "enc_final",
        "created_at": "2026-04-21T12:00:00Z",
        "purpose": "regulatory_review",
    }
    linkage = DSIKeyStoreLinkage.from_dict(data)
    assert linkage.linkage_id == "link-003"
    assert linkage.encrypted_user_binding == "enc_final"
    print("  DSIKeyStoreLinkage.from_dict valid OK")


def test_dsi_key_store_linkage_from_dict_missing_fields():
    data = {
        "linkage_id": "link-004",
        "signal_id": "sig-004",
        # missing instance_id, encrypted_user_binding, created_at, purpose
    }
    try:
        DSIKeyStoreLinkage.from_dict(data)
        raise AssertionError("Should have raised ValueError")
    except ValueError as e:
        assert "missing required fields" in str(e)
    print("  DSIKeyStoreLinkage.from_dict missing fields OK")


# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

def run():
    print("\n[PSSI Storage Schema Tests — WQ-UNI-406 Phase 3]")
    tests = [
        # Enums
        test_dsi_log_type_members,
        test_dsi_retention_tier_members,
        test_dsi_access_role_members,
        test_dsi_compliance_framework_members,
        # DSIRetentionPeriod
        test_dsi_retention_period_fields,
        test_dsi_retention_period_to_dict,
        # DSIRetentionPolicy
        test_dsi_retention_policy_default_policy_values,
        test_dsi_retention_policy_to_dict,
        test_dsi_retention_policy_custom,
        # DSISignalRecord
        test_dsi_signal_record_no_user_id,
        test_dsi_signal_record_fields,
        test_dsi_signal_record_to_dict,
        test_dsi_signal_record_from_dict_valid,
        test_dsi_signal_record_from_dict_missing_fields,
        # DSIAccessAuditEntry
        test_dsi_access_audit_entry_fields,
        test_dsi_access_audit_entry_to_dict,
        test_dsi_access_audit_entry_from_dict_valid,
        test_dsi_access_audit_entry_from_dict_missing_fields,
        # DSIKeyStoreLinkage
        test_dsi_key_store_linkage_fields,
        test_dsi_key_store_linkage_to_dict,
        test_dsi_key_store_linkage_from_dict_valid,
        test_dsi_key_store_linkage_from_dict_missing_fields,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"  FAILED {test.__name__}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    success = run()
    exit(0 if success else 1)