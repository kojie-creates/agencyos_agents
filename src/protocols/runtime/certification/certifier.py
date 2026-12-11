"""
runtime/certification/certifier.py — WQ-274.

EvidenceCertifier is the public façade for the certification layer.

Usage by NormalizedEventStore:

    certifier = EvidenceCertifier()
    certifier.certify(event.to_dict(), event.event_id)

certify() is fire-and-forget: exceptions are caught and logged so that
certification failure never disrupts evidence ingestion.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from src.protocols.runtime.certification.hash_chain import HashChain
from src.protocols.runtime.certification.schema import CertificationError, CertifiedRecord, ChainHead

_log = logging.getLogger(__name__)


class EvidenceCertifier:
    """
    Thin façade over HashChain that enforces the fire-and-forget contract.

    Constructor args:
        chain_store_path: Optional path to the JSONL chain store.  Injected
                          for testing; defaults to runtime_state/.
        head_store_path:  Optional path to the chain head JSON file.
    """

    def __init__(
        self,
        chain_store_path: Optional[Path] = None,
        head_store_path: Optional[Path] = None,
    ) -> None:
        self._chain = HashChain(
            chain_path=chain_store_path,
            head_path=head_store_path,
        )

    def certify(self, record_dict: dict, record_id: str) -> Optional[CertifiedRecord]:
        """
        Certify an evidence record and append it to the hash chain.

        Args:
            record_dict: The to_dict() output of the evidence record.
            record_id:   The evidence_id / event_id of the record.

        Returns:
            The CertifiedRecord on success, None if certification fails.
        """
        try:
            return self._chain.append(record_dict, record_id)
        except CertificationError:
            _log.exception(
                "EvidenceCertifier: certification failed for record_id=%s", record_id
            )
            return None
        except Exception:
            _log.exception(
                "EvidenceCertifier: unexpected error for record_id=%s", record_id
            )
            return None

    def get_head(self) -> Optional[ChainHead]:
        """Return the current chain head, or None if the chain is empty."""
        try:
            return self._chain.get_head()
        except Exception:
            _log.exception("EvidenceCertifier: failed to read chain head")
            return None
