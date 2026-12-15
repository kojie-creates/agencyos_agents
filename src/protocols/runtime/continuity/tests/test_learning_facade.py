"""WQ-UNI-3416 — facade re-export contract for runtime.continuity.learning.

Asserts the continuity facade exposes the actual WQ-UNI-3295 learning
lifecycle symbols and re-exports them object-identically. Behavior tests
for the underlying state machine live in
runtime/governance/resilience/tests/test_learning_lifecycle.py and are
not duplicated here.
"""
from __future__ import annotations

import runtime.continuity.learning as facade
from src.protocols.runtime.governance.resilience import (
    learning_lifecycle as src_lifecycle,
    learning_receipt as src_receipt,
)


LIFECYCLE_EXPORTS = [
    "LearningReceiptLedger",
    "apply_approved",
    "approve_proposal",
    "export_ledger",
    "promote_to_proposal",
    "promote_to_recommendation",
    "reject",
    "submit_observation",
    "withdraw",
]

RECEIPT_EXPORTS = [
    "LearningProposal",
    "LearningReceipt",
    "LearningState",
]

SPECULATIVE_NAMES = ["LearningObservation", "LifecycleHandle"]


def test_package_import():
    from src.protocols.runtime.continuity import learning as imported

    assert imported is facade


def test_facade_exposes_lifecycle_exports():
    for name in LIFECYCLE_EXPORTS:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_exposes_receipt_exports():
    for name in RECEIPT_EXPORTS:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_all_covers_exports():
    expected = set(LIFECYCLE_EXPORTS) | set(RECEIPT_EXPORTS)
    assert expected.issubset(set(facade.__all__))


def test_lifecycle_exports_object_identity():
    assert facade.submit_observation is src_lifecycle.submit_observation
    assert facade.promote_to_recommendation is src_lifecycle.promote_to_recommendation
    assert facade.promote_to_proposal is src_lifecycle.promote_to_proposal
    assert facade.approve_proposal is src_lifecycle.approve_proposal
    assert facade.apply_approved is src_lifecycle.apply_approved
    assert facade.withdraw is src_lifecycle.withdraw
    assert facade.reject is src_lifecycle.reject
    assert facade.export_ledger is src_lifecycle.export_ledger
    assert facade.LearningReceiptLedger is src_lifecycle.LearningReceiptLedger


def test_receipt_exports_object_identity():
    assert facade.LearningProposal is src_receipt.LearningProposal
    assert facade.LearningReceipt is src_receipt.LearningReceipt
    assert facade.LearningState is src_receipt.LearningState


def test_no_speculative_names_exported():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(facade, name), f"facade unexpectedly exposes {name}"
        assert name not in facade.__all__


def test_no_runtime_memory_path_used():
    src_file = (facade.__file__ or "").replace("\\", "/")
    assert "runtime/memory/" not in src_file
    for name in LIFECYCLE_EXPORTS + RECEIPT_EXPORTS:
        obj = getattr(facade, name)
        mod = getattr(obj, "__module__", "")
        assert not mod.startswith("runtime.memory"), f"{name} sourced from src.protocols.runtime.memory"
