"""
GDPR Art 17 Erasure Request — WQ-UNI-366.

Handles erasure request creation and identity verification.

Regulatory basis: GDPR Art 17 — right to erasure
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureRequest,
    ErasureRequestTrigger,
    ErasurePhase,
)


# ---------------------------------------------------------------------------
# Identity verification
# ---------------------------------------------------------------------------

class IdentityVerificationError(Exception):
    """Raised when data subject identity cannot be verified."""
    pass


class ActorNotFoundError(IdentityVerificationError):
    """Raised when the actor_id does not exist in the actor store."""
    pass


class ActorDeactivatedError(IdentityVerificationError):
    """Raised when the actor has been deactivated."""
    pass


class MissingAuthorizationError(IdentityVerificationError):
    """Raised when a legal representative lacks required authorization."""
    pass


# ---------------------------------------------------------------------------
# Actor store interface (stub — delegated to actor_store service)
# ---------------------------------------------------------------------------

def _default_actor_store_lookup(actor_id: str) -> dict:
    """
    Default actor store lookup — returns actor record dict.

    In production this would call the actor_store service.
    Stub returns a synthetic record for testing.
    """
    # Stub: treat any actor_id starting with "actor_" as valid and active
    if actor_id.startswith("actor_") or actor_id.startswith("actor_breach_"):
        return {
            "actor_id": actor_id,
            "status": "active",
            "authorization_documents": [],
        }
    # For other IDs, simulate not found
    raise ActorNotFoundError(f"Actor '{actor_id}' not found in actor store")


def verify_data_subject_identity(
    actor_id: str,
    actor_store_lookup=None,
    authorization_document: Optional[str] = None,
) -> dict:
    """
    Verify that the given actor_id corresponds to an active data subject.

    Parameters
    ----------
    actor_id:
        The data subject's actor identifier.
    actor_store_lookup:
        Callable that takes actor_id and returns actor record dict.
        Defaults to internal stub.
    authorization_document:
        Required when actor_id is a legal representative.

    Returns
    -------
    actor_record: dict

    Raises
    ------
    ActorNotFoundError:       actor_id not found in actor store.
    ActorDeactivatedError:     actor has been deactivated.
    MissingAuthorizationError: Legal representative without authorization.
    """
    if actor_store_lookup is None:
        actor_store_lookup = _default_actor_store_lookup

    record = actor_store_lookup(actor_id)

    if record.get("status") == "deactivated":
        raise ActorDeactivatedError(f"Actor '{actor_id}' is deactivated")

    is_representative = record.get("is_legal_representative", False)
    if is_representative and not authorization_document:
        raise MissingAuthorizationError(
            f"Legal representative '{actor_id}' requires authorization document"
        )

    return record


# ---------------------------------------------------------------------------
# Erasure request factory
# ---------------------------------------------------------------------------

def create_erasure_request(
    data_subject_id: str,
    trigger: ErasureRequestTrigger,
    processing_activity_id: Optional[str] = None,
    data_categories: Optional[tuple[str, ...]] = None,
    request_id: Optional[str] = None,
    actor_store_lookup=None,
    authorization_document: Optional[str] = None,
) -> ErasureRequest:
    """
    Create a new ErasureRequest record.

    Parameters
    ----------
    data_subject_id:
        Actor ID of the data subject (or their legal representative).
    trigger:
        What initiated the request.
    processing_activity_id:
        Which processing activity is in scope (required for ART5_STORAGE_BREACH).
    data_categories:
        Which data categories are in scope (all if None).
    request_id:
        Optional stable ID; generated if not provided.
    actor_store_lookup:
        Callable for identity verification.
    authorization_document:
        Required when data_subject_id is a legal representative.

    Returns
    -------
    ErasureRequest

    Raises
    ------
    IdentityVerificationError: If identity verification fails.
    """
    if trigger == ErasureRequestTrigger.DATA_SUBJECT_REQUEST:
        verify_data_subject_identity(
            actor_id=data_subject_id,
            actor_store_lookup=actor_store_lookup,
            authorization_document=authorization_document,
        )

    if request_id is None:
        request_id = f"art17_req_{uuid.uuid4().hex[:12]}"

    if data_categories is None:
        data_categories = tuple()

    now = datetime.now(timezone.utc).isoformat()

    return ErasureRequest(
        request_id=request_id,
        data_subject_id=data_subject_id,
        triggered_by=trigger,
        processing_activity_id=processing_activity_id,
        data_categories=data_categories,
        phase=ErasurePhase.REQUEST_RECEIVED,
        refusal_ground_results={},
        per_store_status={},
        request_received_at=now,
    )
