"""LAN coordination."""
from __future__ import annotations
import typing as t

LANWarning = t.NewType("LANWarning", str)

class Coordination:
    def __init__(self):
        self._warnings = []

    def propagate_warning(self, warning):
        self._warnings.append(warning)

    def get_warnings(self):
        return list(self._warnings)

    def resolve_shared_rule(self, rule_ref, peer_results):
        return all(peer_results)
