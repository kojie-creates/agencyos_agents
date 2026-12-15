import pytest
from src.protocols.runtime.agencyos_local.lan.discovery import LANPeer, PeerDiscovery


class TestPeerDiscovery:
    def test_discover_returns_registered_peers(self):
        p = LANPeer(
            node_id="n1", host="10.0.0.1", port=8080, onboarding_mode="personal"
        )
        d = PeerDiscovery([p])
        assert d.discover() == [p]

    def test_register_adds_peer(self):
        d = PeerDiscovery()
        p = LANPeer(
            node_id="n2", host="10.0.0.2", port=8080, onboarding_mode="enterprise"
        )
        d.register(p)
        assert p in d.discover()
