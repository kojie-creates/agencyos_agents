"""
T/C/A companion-to-trust-receipt mapper.

Builds or enriches a TrustReceipt from decision artifact hashes and available
truth, consent, and accountability companion records. Missing records remain
explicit as None (not silently passed). CanonicalDecisionArtifact unchanged.
"""

from __future__ import annotations

from typing import Optional

from .accountability import AccountabilityBinding
from .consent_record import ConsentRecord
from .trust_receipt import (
    BoundaryState,
    TrustReceipt,
    generate_trust_receipt,
)
from .truth_record import TruthRecord


def _require_matching_decision_id(
    record_name: str, record_decision_id: str, decision_id: str
) -> None:
    if record_decision_id != decision_id:
        raise ValueError(
            f"{record_name}.decision_id must match receipt decision_id"
        )


def build_tca_receipt(
    receipt_id: str,
    decision_id: str,
    action_id: str,
    trace_id: str,
    boundary_state: BoundaryState,
    production_event: bool,
    simulated: bool,
    action_type: str,
    reason_code: str,
    decision_outcome: str,
    artifact_content_hash: str,
    truth_record: Optional[TruthRecord] = None,
    consent_record: Optional[ConsentRecord] = None,
    accountability_binding: Optional[AccountabilityBinding] = None,
    *,
    # -- WQ-UNI-3406: optional local persistence hook (single integration point) --
    local_store: "object | None" = None,
    jsonl_bridge: "object | None" = None,
    local_layer_id: Optional[str] = None,
    local_evaluator_id: Optional[str] = None,
    local_device_site_id: Optional[str] = None,
    local_policy_hash: Optional[str] = None,
    # -- WQ-SEC-016: optional reasoning-seal enforcement (default-off) --
    artifact: "object | None" = None,
    **receipt_kwargs: str | bool | None,
) -> TrustReceipt:
    """
    Build TrustReceipt from decision identifiers, boundary state, artifact hash,
    and optional T/C/A companion records.

    When a companion record is provided, its content hash is extracted via
    ``for_export()``. Missing records leave the corresponding hash field as None
    (explicitly unknown / not applicable).

    Args:
        receipt_id:         Unique receipt identifier.
        decision_id:        UUID4 string linking to the canonical artifact.
        action_id:          Action identifier this receipt summarises.
        trace_id:           Trace / correlation identifier.
        boundary_state:     BoundaryState at decision time.
        production_event:   True if this records a production action.
        simulated:          True if this is a simulation / dry-run.
        action_type:        Machine-readable action category.
        reason_code:        Machine-readable reason / result code.
        decision_outcome:   Human-readable decision outcome summary.
        artifact_content_hash: SHA-256 of the canonical decision artifact.
        truth_record:       Optional TruthRecord to source truth_record_hash.
        consent_record:     Optional ConsentRecord to source consent_record_hash.
        accountability_binding: Optional AccountabilityBinding to source
                                accountability_hash.
        **receipt_kwargs:   Additional keyword arguments forwarded to
                            generate_trust_receipt (e.g. sovereignty_status,
                            policy_pack_id).

    Returns:
        TrustReceipt with T/C/A hashes populated when records provided.

    Raises:
        ValueError: If required fields are empty or both production_event and
                    simulated are True (delegated to TrustReceipt validation).
    """
    if not decision_id:
        raise ValueError("decision_id must be non-empty")

    truth_hash: Optional[str] = None
    if truth_record is not None:
        _require_matching_decision_id(
            "truth_record", truth_record.decision_id, decision_id
        )
        truth_hash = truth_record.for_export().get("truth_content_hash")

    consent_hash: Optional[str] = None
    if consent_record is not None:
        _require_matching_decision_id(
            "consent_record", consent_record.decision_id, decision_id
        )
        consent_hash = consent_record.for_export().get("consent_content_hash")

    acct_hash: Optional[str] = None
    if accountability_binding is not None:
        _require_matching_decision_id(
            "accountability_binding",
            accountability_binding.decision_id,
            decision_id,
        )
        acct_hash = accountability_binding.for_export().get(
            "accountability_content_hash"
        )

    receipt = generate_trust_receipt(
        receipt_id=receipt_id,
        decision_id=decision_id,
        action_id=action_id,
        trace_id=trace_id,
        boundary_state=boundary_state,
        production_event=production_event,
        simulated=simulated,
        action_type=action_type,
        reason_code=reason_code,
        decision_outcome=decision_outcome,
        artifact_content_hash=artifact_content_hash,
        truth_record_hash=truth_hash,
        consent_record_hash=consent_hash,
        accountability_hash=acct_hash,
        **receipt_kwargs,
    )

    # -- WQ-SEC-016: optional reasoning-seal enforcement --
    # When the canonical artifact is provided, (a) the supplied hash must
    # derive from it (runtime linkage check, synergy with WQ-SEC-015) and
    # (b) a high-risk receipt may not seal without the artifact's granular
    # evaluation chain. artifact=None preserves legacy behavior exactly.
    if artifact is not None:
        from src.protocols.runtime.decision_artifact.schema import compute_artifact_content_hash
        from src.protocols.runtime.decision_artifact.seal_gate import enforce_reasoning_seal

        _require_matching_decision_id(
            "artifact", artifact.decision_id, decision_id
        )
        derived_hash = compute_artifact_content_hash(artifact.to_dict())
        if derived_hash != artifact_content_hash:
            raise ValueError(
                "artifact_content_hash does not match the provided artifact "
                f"(expected {derived_hash}, got {artifact_content_hash})"
            )
        enforce_reasoning_seal(artifact, receipt)

    # -- WQ-UNI-3406: optional local persistence hook --
    # Single integration point. When local_store is None, behaviour is
    # identical to today (backward compat). When provided, persist the
    # TrustReceipt via the adapter; failures raise LocalPersistenceError.
    if local_store is not None:
        from src.protocols.runtime.decision_artifact.local_receipt_adapter import (
            persist_trust_receipt_local,
        )

        if not (local_layer_id and local_evaluator_id and local_device_site_id):
            raise ValueError(
                "local_store provided but local_layer_id, local_evaluator_id, "
                "and local_device_site_id are all required"
            )
        persist_trust_receipt_local(
            receipt,
            local_store=local_store,
            jsonl_bridge=jsonl_bridge,
            layer_id=local_layer_id,
            evaluator_id=local_evaluator_id,
            device_site_id=local_device_site_id,
            policy_hash=local_policy_hash,
        )

    return receipt
