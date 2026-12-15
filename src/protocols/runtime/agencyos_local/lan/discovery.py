"""LAN peer discovery."""
from __future__ import annotations
import dataclasses
import typing as t

@dataclasses.dataclass(frozen=True)
class LANPeer:
    node_id: str
    host: str
    port: int
    onboarding_mode: str

class PeerDiscovery:
    def __init__(self, peers = None):
        self._peers = peers or []

    def discover(self):
        return list(self._peers)

    def register(self, peer):
        if peer not in self._peers:
            self._peers.append(peer)
