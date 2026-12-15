"""
NIS2 Board Oversight Engine — WQ-UNI-2964.

Implements Art 20 (board-liability) evidenceable obligations.
All Art 20 obligations are evidenceable via audit trail only — no runtime gates.

EVF Domain: GOVERNANCE / NIS2_BOARD_LIABILITY
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional


@dataclass(frozen=True)
class BoardMemberAttestation:
    """Attestation that a board member acknowledged an ICT risk obligation."""
    attestation_id: str
    board_member_id: str
    governing_body_id: str
    obligation: str
    attested_at: str
    acknowledgment_text: str
    consequence_acknowledged: bool


@dataclass(frozen=True)
class BoardOversightObligation:
    """An Art 20 obligation with its evidence state."""
    obligation_id: str
    article_ref: str
    description: str
    deadline: Optional[str]
    evidence_required: List[str]
    attestation: Optional[BoardMemberAttestation]
    overdue: bool
    compliance_status: str  # COMPLIANT | PENDING | OVERDUE | EVIDENCEABLE


_ART20_OBLIGATIONS = [
    ("art20_1", "ICT risk management framework adoption", ["board_resolution", "attestation_signature"]),
    ("art20_2", "Board-level risk acceptance and oversight", ["board_resolution", "attestation_signature"]),
    ("art20_3", "C-suite individual liability accountability", ["attestation_signature"]),
    ("art20_4", "Oversight committee establishment", ["governance_structure_attestation"]),
]


class BoardOversightEngine:
    """
    Evidenceable Art 20 obligation tracker.

    Records board-member attestations and tracks compliance status for each
    Art 20 obligation. No runtime gates — all obligations are evidenceable only.
    """

    def __init__(self, entity_id: str) -> None:
        self.entity_id = entity_id
        self._lock = threading.Lock()
        self._attestations: List[BoardMemberAttestation] = []

    def record_board_attestation(
        self,
        board_member_id: str,
        governing_body_id: str,
        obligation: str,
        acknowledgment_text: str,
        consequence_acknowledged: bool,
    ) -> BoardMemberAttestation:
        attestation = BoardMemberAttestation(
            attestation_id=str(uuid.uuid4()),
            board_member_id=board_member_id,
            governing_body_id=governing_body_id,
            obligation=obligation,
            attested_at=datetime.now(timezone.utc).isoformat(),
            acknowledgment_text=acknowledgment_text,
            consequence_acknowledged=consequence_acknowledged,
        )
        with self._lock:
            self._attestations.append(attestation)
        return attestation

    def get_attestations(self) -> List[BoardMemberAttestation]:
        with self._lock:
            return list(self._attestations)

    def get_obligations(self) -> List[BoardOversightObligation]:
        with self._lock:
            attestation_map = {a.obligation: a for a in self._attestations}

        obligations = []
        for article_ref, description, evidence_required in _ART20_OBLIGATIONS:
            attestation = attestation_map.get(article_ref)
            status = "COMPLIANT" if attestation else "EVIDENCEABLE"
            obligations.append(
                BoardOversightObligation(
                    obligation_id=f"{self.entity_id}:{article_ref}",
                    article_ref=article_ref,
                    description=description,
                    deadline=None,
                    evidence_required=evidence_required,
                    attestation=attestation,
                    overdue=False,
                    compliance_status=status,
                )
            )
        return obligations

    def open_evidenceable_count(self) -> int:
        return sum(1 for o in self.get_obligations() if o.compliance_status != "COMPLIANT")
