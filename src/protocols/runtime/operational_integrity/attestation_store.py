"""
Attestation store - WQ-329.

Append-only JSONL persistence for IntegrityAttestation records.
Deliberately exposes no update or delete methods: attestations are
immutable once written.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from src.protocols.runtime.operational_integrity.schema import (
    IntegrityAttestation,
    IntegrityBand,
    IntegritySubScores,
)


class AttestationStore:
    """
    Append-only store of IntegrityAttestation records, persisted as JSONL.

    Methods:
        append(attestation)  - durably append a record (fsync).
        get_latest()         - return the most recently appended record,
                               or None when the store is empty.

    Explicitly absent: update, delete, replace. Attestations are immutable.
    """

    def __init__(self, path: str | os.PathLike) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._path.touch()

    @property
    def path(self) -> Path:
        return self._path

    def append(self, attestation: IntegrityAttestation) -> None:
        """Append one attestation to the JSONL file, durably."""
        line = json.dumps(attestation.to_dict(), sort_keys=True)
        with open(self._path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())

    def get_latest(self) -> Optional[IntegrityAttestation]:
        """Return the most recent attestation, or None when the file is empty."""
        if not self._path.exists():
            return None
        last: Optional[str] = None
        with open(self._path, "r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    last = s
        if last is None:
            return None
        data = json.loads(last)
        sub = data.get("sub_scores") or {}
        sub_scores = IntegritySubScores(
            failure_rate_score=float(sub.get("failure_rate_score", 0.0)),
            missing_log_rate_score=float(sub.get("missing_log_rate_score", 0.0)),
            config_validity_score=float(sub.get("config_validity_score", 0.0)),
        )
        return IntegrityAttestation(
            attestation_id=str(data["attestation_id"]),
            environment_id=str(data["environment_id"]),
            org_id=data.get("org_id"),
            deployment_mode=str(data["deployment_mode"]),
            score=float(data["score"]),
            band=IntegrityBand(data["band"]),
            sub_scores=sub_scores,
            sampled_at=str(data["sampled_at"]),
            detail=data.get("detail"),
        )
