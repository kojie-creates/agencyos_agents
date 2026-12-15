"""
WQ-SEC-006: Integration tests for ceremony orchestration (ceremony.py).

Tests bootstrap flow, share file serialization, audit trail, topology
defaults, attestation, and stub trigger enforcement.
"""

from __future__ import annotations

import json
import os

import pytest

from src.protocols.runtime.ceremony.ceremony import (
    bootstrap,
    expand,
    revoke,
    rotate,
    verify_reconstruction,
)
from src.protocols.runtime.ceremony.shamir import generate_shares
from src.protocols.runtime.ceremony.types import CeremonyConfig, CeremonyTrigger, Topology
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


TEST_SECRET = bytes([1]) + b"\xab" * 31


@pytest.fixture
def event_log(tmp_path):
    """Create an in-memory-backed ImmutableEventLog via temp file."""
    log_path = tmp_path / "ceremony_events.jsonl"
    return ImmutableEventLog(str(log_path), enable_crypto=False)


class TestBootstrapCeremony:
    """Bootstrap ceremony end-to-end tests."""

    def test_bootstrap_creates_share_files(self, tmp_path, event_log):
        """Bootstrap with 2-of-3 creates 3 JSON files under output_dir."""
        output_dir = str(tmp_path / "shares")
        config = CeremonyConfig(
            topology=Topology.ON_PREM, m=2, n=3, output_dir=output_dir
        )
        record = bootstrap(TEST_SECRET, config, event_log)

        assert record.m == 2
        assert record.n == 3
        assert record.trigger == CeremonyTrigger.BOOTSTRAP
        assert record.ceremony_id != ""

        for i in range(1, 4):
            path = os.path.join(output_dir, f"share-{i:03d}.json")
            assert os.path.isfile(path), f"Missing share file: {path}"

    def test_share_file_json_schema(self, tmp_path, event_log):
        """Each share file has all required JSON keys."""
        output_dir = str(tmp_path / "shares")
        config = CeremonyConfig(
            topology=Topology.ON_PREM, m=2, n=3, output_dir=output_dir
        )
        record = bootstrap(TEST_SECRET, config, event_log)

        required_keys = {
            "ceremony_id", "index", "value_hex", "threshold",
            "total", "prime_hex", "key_fingerprint",
        }
        for i in range(1, 4):
            path = os.path.join(output_dir, f"share-{i:03d}.json")
            with open(path, "r") as f:
                data = json.load(f)
            assert required_keys.issubset(data.keys()), (
                f"Share {i} missing keys: {required_keys - data.keys()}"
            )
            assert data["ceremony_id"] == record.ceremony_id
            assert data["threshold"] == 2
            assert data["total"] == 3
            assert data["index"] == i

    def test_bootstrap_writes_audit_record(self, tmp_path, event_log):
        """Bootstrap writes an audit record to the event log."""
        output_dir = str(tmp_path / "shares")
        config = CeremonyConfig(
            topology=Topology.ON_PREM, m=2, n=3, output_dir=output_dir
        )
        record = bootstrap(TEST_SECRET, config, event_log)

        events = event_log.get_events(trace_id=record.ceremony_id)
        assert len(events) == 1
        event = events[0]
        assert event.event_type == "arbiter_ceremony_event"
        assert event.payload["source"] == "arbiter_ceremony"
        assert event.payload["ceremony_id"] == record.ceremony_id
        assert event.payload["trigger"] == "bootstrap"

    def test_audit_payload_shape(self, tmp_path, event_log):
        """Audit payload has all required fields per spec."""
        output_dir = str(tmp_path / "shares")
        config = CeremonyConfig(
            topology=Topology.ON_PREM, m=2, n=3, output_dir=output_dir
        )
        record = bootstrap(TEST_SECRET, config, event_log)

        events = event_log.get_events(trace_id=record.ceremony_id)
        payload = events[0].payload
        required = {
            "source", "ceremony_id", "trigger", "topology",
            "m", "n", "key_fingerprint_pre", "key_fingerprint_post",
            "shareholder_fingerprints", "attestation", "timestamp",
        }
        assert required.issubset(payload.keys()), (
            f"Missing payload keys: {required - payload.keys()}"
        )

    def test_attestation_present(self, tmp_path, event_log):
        """Bootstrap record has a non-empty attestation field."""
        output_dir = str(tmp_path / "shares")
        config = CeremonyConfig(
            topology=Topology.ON_PREM, m=2, n=3, output_dir=output_dir
        )
        record = bootstrap(TEST_SECRET, config, event_log)

        assert record.attestation != ""
        assert len(record.attestation) > 0
        # Ed25519 signature is 128 hex chars
        assert len(record.attestation) == 128


class TestTopologyDefaults:
    """Topology-aware M-of-N default derivation."""

    def test_topology_defaults_on_prem(self):
        """on_prem defaults to 2-of-3."""
        config = CeremonyConfig(topology=Topology.ON_PREM)
        m, n = config.resolve_m_n()
        assert m == 2
        assert n == 3

    def test_topology_defaults_partner_cloud(self):
        """partner_cloud defaults to 2-of-3."""
        config = CeremonyConfig(topology=Topology.PARTNER_CLOUD)
        m, n = config.resolve_m_n()
        assert m == 2
        assert n == 3

    def test_topology_defaults_sovereign_cloud(self):
        """sovereign_cloud defaults to 3-of-5."""
        config = CeremonyConfig(topology=Topology.SOVEREIGN_CLOUD)
        m, n = config.resolve_m_n()
        assert m == 3
        assert n == 5

    def test_topology_defaults_federated(self):
        """federated defaults to 3-of-5."""
        config = CeremonyConfig(topology=Topology.FEDERATED)
        m, n = config.resolve_m_n()
        assert m == 3
        assert n == 5

    def test_explicit_m_overrides_default(self):
        """Explicit m overrides topology default."""
        config = CeremonyConfig(topology=Topology.SOVEREIGN_CLOUD, m=4)
        m, n = config.resolve_m_n()
        assert m == 4
        assert n == 5  # from sovereign_cloud default

    def test_m_greater_than_n_raises(self):
        """Explicit m > default n raises ValueError."""
        config = CeremonyConfig(topology=Topology.ON_PREM, m=5)
        with pytest.raises(ValueError):
            config.resolve_m_n()


class TestVerifyReconstruction:
    """Reconstruction verification tests."""

    def test_verify_reconstruction_pass(self):
        """Correct fingerprint passes verification."""
        shares, fp = generate_shares(TEST_SECRET, m=2, n=3)
        assert verify_reconstruction(shares[:2], fp) is True

    def test_verify_reconstruction_wrong_fingerprint(self):
        """Wrong fingerprint fails verification."""
        shares, _ = generate_shares(TEST_SECRET, m=2, n=3)
        wrong_fp = "00" * 32
        assert verify_reconstruction(shares[:2], wrong_fp) is False

    def test_verify_reconstruction_insufficient_shares(self):
        """Insufficient shares fails verification gracefully."""
        shares, fp = generate_shares(TEST_SECRET, m=2, n=3)
        # Only 1 share -- reconstruction yields wrong secret, fingerprint fails
        assert verify_reconstruction([shares[0]], fp) is False

    def test_verify_reconstruction_empty_shares(self):
        """Empty share list fails verification via ValueError catch."""
        assert verify_reconstruction([], "00" * 32) is False


class TestStubTriggers:
    """Stub trigger enforcement tests."""

    def test_rotate_stub_raises_not_implemented(self, event_log):
        """rotate() raises NotImplementedError."""
        config = CeremonyConfig(topology=Topology.ON_PREM)
        with pytest.raises(NotImplementedError):
            rotate(TEST_SECRET, config, event_log)

    def test_revoke_stub_raises_not_implemented(self, event_log):
        """revoke() raises NotImplementedError."""
        config = CeremonyConfig(topology=Topology.ON_PREM)
        with pytest.raises(NotImplementedError):
            revoke(config, event_log)

    def test_expand_stub_raises_not_implemented(self, event_log):
        """expand() raises NotImplementedError."""
        config = CeremonyConfig(topology=Topology.ON_PREM)
        with pytest.raises(NotImplementedError):
            expand(config, event_log)
