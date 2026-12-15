"""
NIS2 Board Liability Umbrella — WQ-UNI-2964.

Coordinates Art 20 (board oversight) and Art 21 (ICT baseline security)
for a single NIS2 entity.

Pattern mirrors DORAComplianceCoordinator in runtime/compliance/dora/_370_umbrella.py.

EVF Domain: GOVERNANCE / NIS2_BOARD_LIABILITY
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:
    from src.protocols.runtime.compliance.control_violation_writer import ControlViolationWriter
    _CVW_AVAILABLE = True
except ImportError:
    ControlViolationWriter = None  # type: ignore
    _CVW_AVAILABLE = False

from src.protocols.runtime.compliance.nis2.supply_chain.engine import NIS2SupplyChainEngine
from src.protocols.runtime.compliance.nis2.board_liability._411_oversight import BoardOversightEngine
from src.protocols.runtime.compliance.nis2.board_liability._412_art21_security import Art21SecurityExtension


@dataclass(frozen=True)
class BoardLiabilityCoordinationState:
    """Current state of NIS2 board-liability compliance coordination."""
    entity_id: str
    oversight_engine: BoardOversightEngine
    art21_engine: Art21SecurityExtension
    board_attestations_count: int
    art21_compliance_score: int  # 0-100
    open_evidenceable_obligations: int


class BoardLiabilityCoordinator:
    """
    Coordinates Art 20 (board oversight) and Art 21 (security extension)
    for a single NIS2 entity. Provides unified attestation interface.
    """

    def __init__(
        self,
        entity_id: str,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self.entity_id = entity_id
        self._control_writer = control_writer
        self.oversight = BoardOversightEngine(entity_id=entity_id)
        supply_chain = NIS2SupplyChainEngine()
        self.art21 = Art21SecurityExtension(entity_id=entity_id, supply_chain_engine=supply_chain)

    def get_coordination_state(self) -> BoardLiabilityCoordinationState:
        attestations = self.oversight.get_attestations()
        open_count = self.oversight.open_evidenceable_count()
        total = len(self.oversight.get_obligations())
        compliant = total - open_count
        score = int((compliant / total) * 100) if total else 100

        return BoardLiabilityCoordinationState(
            entity_id=self.entity_id,
            oversight_engine=self.oversight,
            art21_engine=self.art21,
            board_attestations_count=len(attestations),
            art21_compliance_score=score,
            open_evidenceable_obligations=open_count,
        )

    def get_nis2_board_attestation_summary(self) -> dict:
        state = self.get_coordination_state()
        return {
            "entity_id": self.entity_id,
            "attestation_type": "NIS2_BOARD_LIABILITY_COORDINATION",
            "board_attestations_count": state.board_attestations_count,
            "art21_compliance_score": state.art21_compliance_score,
            "open_evidenceable_obligations": state.open_evidenceable_obligations,
            "evf_domain": "GOVERNANCE",
            "evf_sub_domain": "NIS2_BOARD_LIABILITY",
        }
