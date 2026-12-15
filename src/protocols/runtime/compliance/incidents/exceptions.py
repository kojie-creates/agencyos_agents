"""Exceptions for the executed-against-policy incident record class.

Defined per WQ-UNI-3277 design §4 and §9.
"""
from __future__ import annotations


class SelfVerificationError(ValueError):
    """Raised when an incident's verifier principal equals its accountability
    owner principal. The Witness tetrad forbids the author of a claim from
    being its final verifier (design §9, §6)."""


class BypassStateDowngradeError(ValueError):
    """Raised when an attempt is made to downgrade ``bypass_detected`` to a
    lower-severity state. The state machine is monotonic (design §4):
    ``indeterminate -> discovered_post_hoc -> known_bypass``. Downgrades are
    forbidden at write time."""
