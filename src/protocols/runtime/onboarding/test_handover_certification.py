"""
Tests for WQ-UNI-145 — Handover Certification Engine.

Covers:
  - Certification issuance
  - Revocation
  - Certificate retrieval
  - System_id uniqueness (one active per system)
  - Valid/invalid states
"""

import pytest
from src.protocols.runtime.onboarding.handover_certification import (
    HandoverCertificate,
    HandoverCertificateStore,
    HandoverCertificationEngine,
    HandoverCertificationError,
)


class TestHandoverCertificate:
    """Tests for the HandoverCertificate dataclass."""

    def test_certificate_creation(self):
        """Test basic certificate creation with all fields."""
        cert = HandoverCertificate(
            cert_id="cert-001",
            system_id="sys-alpha",
            from_role="Engineering",
            to_role="Operations",
            conditions=["security_review", "performance_tests"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        assert cert.cert_id == "cert-001"
        assert cert.system_id == "sys-alpha"
        assert cert.from_role == "Engineering"
        assert cert.to_role == "Operations"
        assert cert.conditions == ["security_review", "performance_tests"]
        assert cert.certified_at == "2026-04-14T10:00:00+00:00"
        assert cert.valid is True

    def test_certificate_frozen(self):
        """Test that certificate is immutable."""
        cert = HandoverCertificate(
            cert_id="cert-002",
            system_id="sys-beta",
            from_role="Dev",
            to_role="Prod",
            conditions=["tests_passed"],
            certified_at="2026-04-14T11:00:00+00:00",
            valid=True,
        )
        with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
            cert.cert_id = "cert-003"

    def test_certificate_to_dict(self):
        """Test certificate serialization to dictionary."""
        cert = HandoverCertificate(
            cert_id="cert-004",
            system_id="sys-gamma",
            from_role="QA",
            to_role="Release",
            conditions=["regression_passed"],
            certified_at="2026-04-14T12:00:00+00:00",
            valid=True,
        )
        d = cert.to_dict()
        assert d["cert_id"] == "cert-004"
        assert d["system_id"] == "sys-gamma"
        assert d["from_role"] == "QA"
        assert d["to_role"] == "Release"
        assert d["conditions"] == ["regression_passed"]
        assert d["certified_at"] == "2026-04-14T12:00:00+00:00"
        assert d["valid"] is True


class TestHandoverCertificateStore:
    """Tests for the HandoverCertificateStore."""

    def test_store_and_retrieve_certificate(self):
        """Test storing and retrieving a certificate by cert_id."""
        store = HandoverCertificateStore()
        cert = HandoverCertificate(
            cert_id="cert-store-001",
            system_id="sys-001",
            from_role="RoleA",
            to_role="RoleB",
            conditions=["cond1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert)
        retrieved = store.get_certificate("cert-store-001")
        assert retrieved == cert

    def test_get_nonexistent_certificate(self):
        """Test retrieving a certificate that doesn't exist."""
        store = HandoverCertificateStore()
        result = store.get_certificate("nonexistent")
        assert result is None

    def test_get_active_certificate_by_system_id(self):
        """Test retrieving active certificate by system_id."""
        store = HandoverCertificateStore()
        cert = HandoverCertificate(
            cert_id="cert-active-001",
            system_id="sys-active",
            from_role="From",
            to_role="To",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert)
        active = store.get_active_certificate("sys-active")
        assert active == cert

    def test_revoked_certificate_not_active(self):
        """Test that revoked certificate is not returned as active."""
        store = HandoverCertificateStore()
        cert = HandoverCertificate(
            cert_id="cert-revoke-001",
            system_id="sys-revoke",
            from_role="From",
            to_role="To",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert)
        store.revoke_certificate("cert-revoke-001")
        active = store.get_active_certificate("sys-revoke")
        assert active is None

    def test_revoke_certificate(self):
        """Test revoking a certificate."""
        store = HandoverCertificateStore()
        cert = HandoverCertificate(
            cert_id="cert-revoke-002",
            system_id="sys-revoke2",
            from_role="From",
            to_role="To",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert)
        revoked = store.revoke_certificate("cert-revoke-002")
        assert revoked is not None
        assert revoked.valid is False
        assert revoked.cert_id == "cert-revoke-002"

    def test_revoke_nonexistent_certificate(self):
        """Test revoking a certificate that doesn't exist."""
        store = HandoverCertificateStore()
        result = store.revoke_certificate("nonexistent")
        assert result is None

    def test_revoke_already_revoked_certificate(self):
        """Test revoking an already revoked certificate."""
        store = HandoverCertificateStore()
        cert = HandoverCertificate(
            cert_id="cert-double-revoke",
            system_id="sys-double",
            from_role="From",
            to_role="To",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert)
        revoked1 = store.revoke_certificate("cert-double-revoke")
        revoked2 = store.revoke_certificate("cert-double-revoke")
        assert revoked1.valid is False
        assert revoked2.valid is False
        assert revoked1.cert_id == revoked2.cert_id

    def test_new_certificate_supersedes_active(self):
        """Test that new certificate for same system supersedes previous."""
        store = HandoverCertificateStore()
        cert1 = HandoverCertificate(
            cert_id="cert-super-001",
            system_id="sys-super",
            from_role="From1",
            to_role="To1",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        cert2 = HandoverCertificate(
            cert_id="cert-super-002",
            system_id="sys-super",
            from_role="From2",
            to_role="To2",
            conditions=["c2"],
            certified_at="2026-04-14T11:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert1)
        store.store_certificate(cert2)
        active = store.get_active_certificate("sys-super")
        assert active == cert2
        assert active.from_role == "From2"

    def test_list_all_certificates(self):
        """Test listing all certificates."""
        store = HandoverCertificateStore()
        cert1 = HandoverCertificate(
            cert_id="cert-list-001",
            system_id="sys-1",
            from_role="From",
            to_role="To",
            conditions=["c1"],
            certified_at="2026-04-14T10:00:00+00:00",
            valid=True,
        )
        cert2 = HandoverCertificate(
            cert_id="cert-list-002",
            system_id="sys-2",
            from_role="From",
            to_role="To",
            conditions=["c2"],
            certified_at="2026-04-14T11:00:00+00:00",
            valid=True,
        )
        store.store_certificate(cert1)
        store.store_certificate(cert2)
        all_certs = store.list_all_certificates()
        assert len(all_certs) == 2
        assert cert1 in all_certs
        assert cert2 in all_certs


class TestHandoverCertificationEngine:
    """Tests for the HandoverCertificationEngine."""

    def test_certify(self):
        """Test certification issuance."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-engine-001",
            from_role="Engineering",
            to_role="Operations",
            conditions=["security_review", "load_tests"],
        )
        assert cert.cert_id is not None
        assert cert.system_id == "sys-engine-001"
        assert cert.from_role == "Engineering"
        assert cert.to_role == "Operations"
        assert cert.conditions == ["security_review", "load_tests"]
        assert cert.valid is True
        # Verify ISO8601 UTC format
        assert "+00:00" in cert.certified_at or "Z" in cert.certified_at

    def test_certify_generates_unique_cert_ids(self):
        """Test that each certification gets a unique cert_id."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert1 = engine.certify(
            system_id="sys-unique-001",
            from_role="A",
            to_role="B",
            conditions=["c1"],
        )
        cert2 = engine.certify(
            system_id="sys-unique-002",
            from_role="A",
            to_role="B",
            conditions=["c1"],
        )
        assert cert1.cert_id != cert2.cert_id

    def test_revoke(self):
        """Test certificate revocation."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-revoke-engine",
            from_role="From",
            to_role="To",
            conditions=["c1"],
        )
        revoked = engine.revoke(cert.cert_id)
        assert revoked.valid is False
        assert revoked.cert_id == cert.cert_id

    def test_revoke_nonexistent_certificate(self):
        """Test revoking a non-existent certificate raises error."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        with pytest.raises(HandoverCertificationError) as exc_info:
            engine.revoke("nonexistent-cert-id")
        assert "Certificate not found" in str(exc_info.value)

    def test_get_certificate(self):
        """Test retrieving certificate by system_id."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-get-001",
            from_role="From",
            to_role="To",
            conditions=["c1"],
        )
        retrieved = engine.get_certificate("sys-get-001")
        assert retrieved == cert

    def test_get_nonexistent_certificate(self):
        """Test retrieving certificate for system with none."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        result = engine.get_certificate("nonexistent-system")
        assert result is None

    def test_get_certificate_after_revocation(self):
        """Test that revoked certificate is not returned."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-revoke-get",
            from_role="From",
            to_role="To",
            conditions=["c1"],
        )
        engine.revoke(cert.cert_id)
        retrieved = engine.get_certificate("sys-revoke-get")
        assert retrieved is None

    def test_new_certification_supersedes_previous(self):
        """Test that new certification supersedes the previous one."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert1 = engine.certify(
            system_id="sys-supersede",
            from_role="Role1",
            to_role="Role2",
            conditions=["condition1"],
        )
        cert2 = engine.certify(
            system_id="sys-supersede",
            from_role="Role2",
            to_role="Role3",
            conditions=["condition2"],
        )
        retrieved = engine.get_certificate("sys-supersede")
        assert retrieved == cert2
        assert retrieved.from_role == "Role2"
        assert retrieved.to_role == "Role3"
        # Previous cert still exists in store but is not active
        stored_cert1 = store.get_certificate(cert1.cert_id)
        assert stored_cert1 == cert1

    def test_multiple_systems_independent(self):
        """Test that certificates for different systems are independent."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert_a = engine.certify(
            system_id="sys-a",
            from_role="From",
            to_role="To",
            conditions=["c1"],
        )
        cert_b = engine.certify(
            system_id="sys-b",
            from_role="From",
            to_role="To",
            conditions=["c2"],
        )
        retrieved_a = engine.get_certificate("sys-a")
        retrieved_b = engine.get_certificate("sys-b")
        assert retrieved_a == cert_a
        assert retrieved_b == cert_b

    def test_valid_state_tracking(self):
        """Test valid/invalid state tracking."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-valid-test",
            from_role="From",
            to_role="To",
            conditions=["c1"],
        )
        assert cert.valid is True
        retrieved = engine.get_certificate("sys-valid-test")
        assert retrieved.valid is True
        revoked = engine.revoke(cert.cert_id)
        assert revoked.valid is False
        after_revoke = engine.get_certificate("sys-valid-test")
        assert after_revoke is None

    def test_empty_conditions_list(self):
        """Test certification with empty conditions list."""
        store = HandoverCertificateStore()
        engine = HandoverCertificationEngine(store)
        cert = engine.certify(
            system_id="sys-empty-conds",
            from_role="From",
            to_role="To",
            conditions=[],
        )
        assert cert.conditions == []
        assert cert.valid is True
