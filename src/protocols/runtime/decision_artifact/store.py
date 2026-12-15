"""
Decision Artifact Store — WQ-291.

In-memory store for CanonicalDecisionArtifact records and AccountabilityBinding
records (WQ-295). Thread-unsafe (matches server model). Replace with persistent
backend by implementing the same interface.

Design: index by decision_id for O(1) lookup, preserve insertion order.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.retention.schema import DataCategory
from src.protocols.runtime.retention.hold_registry import LegalHoldRegistry

from .accountability import AccountabilityBinding
from .consent_record import ConsentRecord
from .schema import CanonicalDecisionArtifact
from .trust_receipt import TrustReceipt
from .truth_record import TruthRecord


class DecisionArtifactStore:
    """
    Abstract store interface for CanonicalDecisionArtifact.

    Interface contract:
        put(artifact: CanonicalDecisionArtifact) -> None
        get(decision_id: str) -> Optional[CanonicalDecisionArtifact]
        list_all() -> list[CanonicalDecisionArtifact]
        put_accountability(binding: AccountabilityBinding) -> None
        get_accountability(decision_id: str) -> Optional[AccountabilityBinding]
        list_accountabilities() -> list[AccountabilityBinding]
        put_truth(record: TruthRecord) -> None
        get_truth(decision_id: str) -> Optional[TruthRecord]
        list_truth_records() -> list[TruthRecord]
        put_consent(record: ConsentRecord) -> None
        get_consent(decision_id: str) -> Optional[ConsentRecord]
        list_consent_records() -> list[ConsentRecord]
        put_trust_receipt(receipt: TrustReceipt) -> None
        get_trust_receipt(receipt_id: str) -> Optional[TrustReceipt]
        list_trust_receipts() -> list[TrustReceipt]
    """

    def put(self, artifact: CanonicalDecisionArtifact) -> None:
        raise NotImplementedError

    def get(self, decision_id: str) -> Optional[CanonicalDecisionArtifact]:
        raise NotImplementedError

    def list_all(self) -> list[CanonicalDecisionArtifact]:
        raise NotImplementedError

    def put_accountability(self, binding: AccountabilityBinding) -> None:
        raise NotImplementedError

    def get_accountability(self, decision_id: str) -> Optional[AccountabilityBinding]:
        raise NotImplementedError

    def list_accountabilities(self) -> list[AccountabilityBinding]:
        raise NotImplementedError

    def put_truth(self, record: TruthRecord) -> None:
        raise NotImplementedError

    def get_truth(self, decision_id: str) -> Optional[TruthRecord]:
        raise NotImplementedError

    def list_truth_records(self) -> list[TruthRecord]:
        raise NotImplementedError

    def put_consent(self, record: ConsentRecord) -> None:
        raise NotImplementedError

    def get_consent(self, decision_id: str) -> Optional[ConsentRecord]:
        raise NotImplementedError

    def list_consent_records(self) -> list[ConsentRecord]:
        raise NotImplementedError

    def put_trust_receipt(self, receipt: TrustReceipt) -> None:
        raise NotImplementedError

    def get_trust_receipt(self, receipt_id: str) -> Optional[TrustReceipt]:
        raise NotImplementedError

    def list_trust_receipts(self) -> list[TrustReceipt]:
        raise NotImplementedError


class InMemoryDecisionArtifactStore(DecisionArtifactStore):
    """
    In-process store for CanonicalDecisionArtifact records and
    AccountabilityBinding records (WQ-295).

    Indexed by decision_id for O(1) lookups. Insertion order preserved.

    Usage::

        store = InMemoryDecisionArtifactStore()
        store.put(artifact)
        retrieved = store.get(artifact.decision_id)
        store.put_accountability(binding)
        binding_retrieved = store.get_accountability(binding.decision_id)
    """

    def __init__(
        self,
        hold_registry: Optional[LegalHoldRegistry] = None,
    ) -> None:
        self._by_id: dict[str, CanonicalDecisionArtifact] = {}
        self._insertion_order: list[str] = []
        self._accountabilities: dict[str, AccountabilityBinding] = {}
        self._accountability_order: list[str] = []
        self._truth_records: dict[str, TruthRecord] = {}
        self._truth_order: list[str] = []
        self._consent_records: dict[str, ConsentRecord] = {}
        self._consent_order: list[str] = []
        self._trust_receipts: dict[str, TrustReceipt] = {}
        self._trust_receipt_order: list[str] = []
        self._hold_registry: LegalHoldRegistry | None = hold_registry

    def put(self, artifact: CanonicalDecisionArtifact) -> None:
        """
        Store an artifact, indexing by decision_id.

        Raises:
            LegalHoldActiveError: if the artifact's decision_id is under a
                legal hold (DataCategory.decision_chain).
            ValueError: if artifact.decision_id is empty.
        """
        if not artifact.decision_id:
            raise ValueError("artifact.decision_id must not be empty")
        # WQ-303: guard against held decision_ids
        if self._hold_registry is not None and self._hold_registry.is_on_hold(
            DataCategory.decision_chain, artifact.decision_id
        ):
            from src.protocols.runtime.retention.schema import LegalHoldActiveError

            hold_id = self._hold_registry.find_hold_id(
                DataCategory.decision_chain, artifact.decision_id
            ) or "unknown"
            raise LegalHoldActiveError(
                hold_id=hold_id,
                object_id=artifact.decision_id,
            )
        if artifact.decision_id not in self._by_id:
            self._insertion_order.append(artifact.decision_id)
        self._by_id[artifact.decision_id] = artifact

    def get(self, decision_id: str) -> Optional[CanonicalDecisionArtifact]:
        """
        Retrieve an artifact by its decision_id.

        Args:
            decision_id: UUID4 string assigned at generation time.

        Returns:
            The matching CanonicalDecisionArtifact, or None if not found.
        """
        return self._by_id.get(decision_id)

    def list_all(self) -> list[CanonicalDecisionArtifact]:
        """
        Return all stored artifacts in insertion order.

        Returns:
            List of CanonicalDecisionArtifact. Empty list when store is empty.
        """
        return [self._by_id[did] for did in self._insertion_order if did in self._by_id]

    # -------------------------------------------------------------------------
    # AccountabilityBinding storage (WQ-295)
    # -------------------------------------------------------------------------

    def put_accountability(self, binding: AccountabilityBinding) -> None:
        """
        Store an AccountabilityBinding, indexing by decision_id.

        Raises:
            ValueError: if binding.decision_id is empty.
        """
        if not binding.decision_id:
            raise ValueError("binding.decision_id must not be empty")
        if binding.decision_id not in self._accountabilities:
            self._accountability_order.append(binding.decision_id)
        self._accountabilities[binding.decision_id] = binding

    def get_accountability(
        self, decision_id: str
    ) -> Optional[AccountabilityBinding]:
        """
        Retrieve an AccountabilityBinding by decision_id.

        Args:
            decision_id: UUID4 string matching the canonical artifact.

        Returns:
            The matching AccountabilityBinding, or None if not found.
        """
        return self._accountabilities.get(decision_id)

    def list_accountabilities(self) -> list[AccountabilityBinding]:
        """
        Return all stored accountability bindings in insertion order.

        Returns:
            List of AccountabilityBinding. Empty list when no bindings stored.
        """
        return [
            self._accountabilities[did]
            for did in self._accountability_order
            if did in self._accountabilities
        ]

    # -------------------------------------------------------------------------
    # TruthRecord storage
    # -------------------------------------------------------------------------

    def put_truth(self, record: TruthRecord) -> None:
        if not record.decision_id:
            raise ValueError("record.decision_id must not be empty")
        if record.decision_id not in self._truth_records:
            self._truth_order.append(record.decision_id)
        self._truth_records[record.decision_id] = record

    def get_truth(self, decision_id: str) -> Optional[TruthRecord]:
        return self._truth_records.get(decision_id)

    def list_truth_records(self) -> list[TruthRecord]:
        return [
            self._truth_records[did]
            for did in self._truth_order
            if did in self._truth_records
        ]

    # -------------------------------------------------------------------------
    # ConsentRecord storage
    # -------------------------------------------------------------------------

    def put_consent(self, record: ConsentRecord) -> None:
        if not record.decision_id:
            raise ValueError("record.decision_id must not be empty")
        if record.decision_id not in self._consent_records:
            self._consent_order.append(record.decision_id)
        self._consent_records[record.decision_id] = record

    def get_consent(self, decision_id: str) -> Optional[ConsentRecord]:
        return self._consent_records.get(decision_id)

    def list_consent_records(self) -> list[ConsentRecord]:
        return [
            self._consent_records[did]
            for did in self._consent_order
            if did in self._consent_records
        ]

    # -------------------------------------------------------------------------
    # TrustReceipt storage
    # -------------------------------------------------------------------------

    def put_trust_receipt(self, receipt: TrustReceipt) -> None:
        if not receipt.receipt_id:
            raise ValueError("receipt.receipt_id must not be empty")
        if receipt.receipt_id not in self._trust_receipts:
            self._trust_receipt_order.append(receipt.receipt_id)
        self._trust_receipts[receipt.receipt_id] = receipt

    def get_trust_receipt(self, receipt_id: str) -> Optional[TrustReceipt]:
        return self._trust_receipts.get(receipt_id)

    def list_trust_receipts(self) -> list[TrustReceipt]:
        return [
            self._trust_receipts[rid]
            for rid in self._trust_receipt_order
            if rid in self._trust_receipts
        ]
