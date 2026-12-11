"""ModelRefreshGovernance — governance attestation for model version
transitions.  Lifecycle Step 34 (model refresh governance trigger).

Produces ModelRefreshGovernanceEvent artefacts that record the audit trail
for model refreshes, including prior/new hashes, the refresh reason, and
optional governance evidence.

The ``should_refresh`` heuristic determines whether drift evidence warrants
a model refresh.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

from src.protocols.runtime.model_inventory.store import ModelInventoryStore
from src.protocols.runtime.model_inventory.version_tracker import ModelVersionTracker
from src.protocols.runtime.reflect.models import (
    DriftSignal,
    IncidentRetrospective,
    ModelRefreshGovernanceEvent,
)
from src.protocols.runtime.reflect.witness_bridge import emit_reflect_event

logger = logging.getLogger(__name__)

# Heuristic threshold: any drift signal above this severity triggers refresh.
_REFRESH_SEVERITY_THRESHOLD: float = 0.7


class ModelRefreshGovernance:
    """Governance attestation for model version transitions.

    Parameters
    ----------
    emit:
        Callback for artefact persistence.  Defaults to
        ``emit_reflect_event``.
    """

    def __init__(
        self,
        emit: Callable | None = None,
        inventory_store: Optional[ModelInventoryStore] = None,
        version_tracker: Optional[ModelVersionTracker] = None,
    ):
        self._emit = emit or emit_reflect_event
        # WQ-UNI-3151 — when supplied, attest() also writes inventory state,
        # making it the single source of truth for new model versions.
        self._inventory_store = inventory_store
        self._version_tracker = version_tracker

    # -- public API ----------------------------------------------------------

    def attest(
        self,
        model_id: str,
        prior_hash: str,
        new_hash: str,
        refresh_reason: str,
        performed_by: str,
        governance_evidence: dict | None = None,
    ) -> ModelRefreshGovernanceEvent:
        """Create a governance attestation record for a model refresh.

        Parameters
        ----------
        model_id:
            Identifier of the model being refreshed.
        prior_hash:
            Hash of the pre-refresh model version.
        new_hash:
            Hash of the post-refresh model version.
        refresh_reason:
            Human-readable reason for the refresh.
        performed_by:
            Identity of the entity that performed the refresh.
        governance_evidence:
            Optional structured evidence supporting the refresh decision
            (e.g. drift signal references, approval records).

        Returns
        -------
        ModelRefreshGovernanceEvent
            The persisted governance artefact.
        """
        now = datetime.now(timezone.utc)
        artefact = ModelRefreshGovernanceEvent(
            model_id=model_id,
            prior_hash=prior_hash,
            new_hash=new_hash,
            governance_attestation=governance_evidence or {},
            refresh_reason=refresh_reason,
            performed_by=performed_by,
            performed_at=now,
        )

        self._emit("model_refresh_event", asdict(artefact))
        logger.info(
            "ModelRefreshGovernanceEvent created for model %s (%s -> %s)",
            model_id,
            prior_hash,
            new_hash,
        )

        # WQ-UNI-3151 — single-source-of-truth write into inventory.
        if self._inventory_store is not None:
            existing = self._inventory_store.get(model_id)
            if existing is not None:
                self._inventory_store.update_version_hash(model_id, new_hash)
        if self._version_tracker is not None:
            self._version_tracker.record_version(
                model_id,
                version=new_hash,
                timestamp=now.isoformat(),
                hash=new_hash,
            )

        return artefact

    @staticmethod
    def should_refresh(
        drift_signals: list[DriftSignal],
        incidents: list[IncidentRetrospective],
        active_model_ids: Optional[Iterable[str]] = None,
    ) -> bool:
        """Determine if drift evidence warrants a model refresh.

        Heuristic rule: returns ``True`` if *any* drift signal has severity
        above ``0.7`` or if *any* incidents exist.

        Parameters
        ----------
        active_model_ids:
            WQ-UNI-3151. When provided, drift signals whose ``agent_id``
            is not in this set are filtered out before the threshold check.
            Pass ``ModelInventoryStore.list_active()`` ids to scope drift
            detection to currently-active models only.

        Returns
        -------
        bool
            ``True`` when evidence suggests a refresh is warranted.
        """
        signals = drift_signals
        if active_model_ids is not None:
            active_set = set(active_model_ids)
            signals = [s for s in drift_signals if s.agent_id in active_set]
        if any(s.severity > _REFRESH_SEVERITY_THRESHOLD for s in signals):
            return True
        if incidents:
            return True
        return False
