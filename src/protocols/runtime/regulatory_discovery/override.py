"""Append-only override log (design §9).

Invariant: author != verifier. The actor that authored the override
record cannot also sign as witness. Violation raises
OverrideAuthorVerifierError. Stored records are immutable; the log
exposes no mutation API.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, List, Tuple


_VALID_ACTIONS = frozenset({
    "add_regime",
    "remove_regime",
    "pin_pack",
    "unpin_pack",
    "change_precedence",
})


class OverrideAuthorVerifierError(ValueError):
    """Raised when the override actor and witness signer are the same identity.

    The author of a record may not also be its final verifier (Witness
    tetrad — see project_witness_pattern.md).
    """


@dataclass(frozen=True)
class RegulatoryOverrideRecord:
    override_id: str
    intake_id: str
    tenant_id: str
    actor_id: str
    actor_role: str
    occurred_at: str
    classifier_output: Tuple[str, ...]
    override_action: str
    override_payload: Tuple[Tuple[str, str], ...]
    justification: str
    evidence_refs: Tuple[str, ...]
    classifier_version: str
    pack_set_hash: str
    resulting_regime_set: Tuple[str, ...]
    witness_signature: str
    witness_actor_id: str

    def to_dict(self) -> dict:
        return {
            "override_id": self.override_id,
            "intake_id": self.intake_id,
            "tenant_id": self.tenant_id,
            "actor_id": self.actor_id,
            "actor_role": self.actor_role,
            "occurred_at": self.occurred_at,
            "classifier_output": list(self.classifier_output),
            "override_action": self.override_action,
            "override_payload": {k: v for k, v in self.override_payload},
            "justification": self.justification,
            "evidence_refs": list(self.evidence_refs),
            "classifier_version": self.classifier_version,
            "pack_set_hash": self.pack_set_hash,
            "resulting_regime_set": list(self.resulting_regime_set),
            "witness_signature": self.witness_signature,
            "witness_actor_id": self.witness_actor_id,
        }


class OverrideLog:
    """In-memory append-only override log."""

    def __init__(self) -> None:
        self._records: List[RegulatoryOverrideRecord] = []

    def append(
        self,
        *,
        intake_id: str,
        tenant_id: str,
        actor_id: str,
        actor_role: str,
        classifier_output: Iterable[str],
        override_action: str,
        override_payload: dict,
        justification: str,
        evidence_refs: Iterable[str],
        classifier_version: str,
        pack_set_hash: str,
        resulting_regime_set: Iterable[str],
        witness_actor_id: str,
        witness_signature: str,
    ) -> RegulatoryOverrideRecord:
        if override_action not in _VALID_ACTIONS:
            raise ValueError(
                f"override_action {override_action!r} not in {sorted(_VALID_ACTIONS)}"
            )
        if not justification or len(justification.strip()) < 8:
            raise ValueError("justification must be at least 8 non-whitespace chars")
        if actor_id == witness_actor_id:
            raise OverrideAuthorVerifierError(
                "author of override record cannot also be the witness signer "
                "(see design §9 — author != verifier invariant)"
            )
        if not witness_signature:
            raise ValueError("witness_signature is required (placeholder accepted)")
        record = RegulatoryOverrideRecord(
            override_id=str(uuid.uuid4()),
            intake_id=intake_id,
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_role=actor_role,
            occurred_at=datetime.now(timezone.utc).isoformat(),
            classifier_output=tuple(classifier_output),
            override_action=override_action,
            override_payload=tuple(sorted((str(k), str(v)) for k, v in override_payload.items())),
            justification=justification,
            evidence_refs=tuple(evidence_refs),
            classifier_version=classifier_version,
            pack_set_hash=pack_set_hash,
            resulting_regime_set=tuple(resulting_regime_set),
            witness_signature=witness_signature,
            witness_actor_id=witness_actor_id,
        )
        self._records.append(record)
        return record

    def all_records(self) -> List[RegulatoryOverrideRecord]:
        # Return a copy: log is append-only; external callers cannot mutate.
        return list(self._records)

    def __len__(self) -> int:
        return len(self._records)
