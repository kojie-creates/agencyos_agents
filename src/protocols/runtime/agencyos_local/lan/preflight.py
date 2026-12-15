"""LAN preflight check."""
from __future__ import annotations

class LANPreflightResult:
    def __init__(self, node_id, passed, reason=""):
        self.node_id = node_id
        self.passed = passed
        self.reason = reason

class LANPreflight:
    def check(self, peer_results):
        return all(r.passed for r in peer_results)
