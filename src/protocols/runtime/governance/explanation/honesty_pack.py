"""Baseline honesty pack — orchestration surface (WQ-UNI-3303).

REQ 3303-R9:  OutboundChannel + OutboundPayload.
REQ 3303-R10: SendGateDecision three-branch evaluator.
REQ 3303-R13: propose_hygiene_rule_change -> 5b learning_lifecycle.
REQ 3303-R14: HonestyPack default-off + disabled no-op behavior.
REQ 3303-R15: Local-floor disclaimer required when enabled.
REQ 3303-R16: HygieneApplicationResult append-only via ExplanationStore.
REQ 3303-R17: Deterministic audit exports.
REQ 3303-R18: HonestyPackError hierarchy (re-exported from claim_tag).
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable, Literal, Mapping

from .claim_tag import (
    ClaimTag,
    ClaimTagSet,
    ClaimType,
    HonestyPackError,
    HygieneConfigError,
    MixedHonestyError,
    PackRoutingError,
)
from .hygiene_rule import HygieneRulePolicy, HygieneRule
from .source_tier import SourceTier
from .store import ExplanationStore, get_default_store


# ----------------------------------------------------------------- enums + dcs
class OutboundChannel(str, Enum):
    """REQ 3303-R9 — 5 channels."""

    email = "email"
    slack = "slack"
    post = "post"
    webhook = "webhook"
    other = "other"


@dataclass(frozen=True)
class OutboundPayload:
    """REQ 3303-R9 — outbound message envelope."""

    channel: OutboundChannel
    body: str
    recipients: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel": self.channel.value,
            "body": self.body,
            "recipients": list(self.recipients),
        }


SendGateOutcome = Literal["affirm_required", "blocked", "auto_pass"]


@dataclass(frozen=True)
class SendGateDecision:
    """REQ 3303-R10 — outcome of evaluate_send_gate."""

    decision: SendGateOutcome
    reasons: tuple[str, ...]
    evaluated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reasons": list(self.reasons),
            "evaluated_at": self.evaluated_at,
        }


@dataclass(frozen=True)
class HygieneApplicationResult:
    """REQ 3303-R16 — append-only receipt for hygiene application."""

    application_id: str
    rules_applied: tuple[str, ...]
    modified: bool
    output: str
    recorded_at: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "application_id": self.application_id,
            "rules_applied": list(self.rules_applied),
            "modified": self.modified,
            "output": self.output,
            "recorded_at": self.recorded_at,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class HonestyPack:
    """REQ 3303-R14 — pluggable opt-in honesty pack.

    REQ 3303-R15: when `enabled=True`, `local_floor_disclaimer` MUST be
    a non-empty string. Construction raises HygieneConfigError otherwise.
    """

    pack_id: str
    enabled: bool = False
    source_tier_enforced: bool = False
    claim_tagging_enabled: bool = False
    idk_required: bool = False
    send_gate_enabled: bool = False
    hygiene_policy: HygieneRulePolicy = None  # type: ignore[assignment]
    local_floor_disclaimer: str = ""

    def __post_init__(self) -> None:
        # Provide a default policy if none supplied.
        if self.hygiene_policy is None:
            object.__setattr__(self, "hygiene_policy", HygieneRulePolicy())
        if self.enabled and not self.local_floor_disclaimer.strip():
            raise HygieneConfigError(
                "local_floor_disclaimer must be non-empty when pack is enabled"
            )


# ----------------------------------------------------------------- helpers
def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _disabled_send_gate() -> SendGateDecision:
    return SendGateDecision(
        decision="auto_pass",
        reasons=("pack_disabled",),
        evaluated_at=_utc_now_iso(),
    )


def _disabled_hygiene_result() -> HygieneApplicationResult:
    return HygieneApplicationResult(
        application_id=str(uuid.uuid4()),
        rules_applied=(),
        modified=False,
        output="",
        recorded_at=_utc_now_iso(),
        reasons=("pack_disabled",),
    )


def _body_has_primary_regulatory_citation(body: str) -> bool:
    """Heuristic primary-regulatory citation detector for send-gate.

    Looks for the literal tier name `primary_regulatory` in the body OR an
    explicit `[primary_regulatory]` citation tag. This is intentionally
    simple — the honesty pack is a local floor, not a citation parser.
    """
    needle = SourceTier.primary_regulatory.value
    return needle in body


# ----------------------------------------------------------------- send gate
def evaluate_send_gate(
    payload: OutboundPayload,
    *,
    pack: HonestyPack,
    claim_tags: Iterable[ClaimTag] = (),
    store: ExplanationStore | None = None,
) -> SendGateDecision:
    """REQ 3303-R10 — three branches: blocked | affirm_required | auto_pass.

    - `blocked`: any legal-claim tag present AND body lacks a
      primary_regulatory citation.
    - `affirm_required`: pack.send_gate_enabled AND payload.channel != other.
    - `auto_pass`: otherwise.

    Disabled pack returns auto_pass with `reasons=("pack_disabled",)` and
    appends a receipt for audit.
    """
    target = store if store is not None else get_default_store()

    if not pack.enabled:
        decision = _disabled_send_gate()
        target.append_send_gate_decision(decision.to_dict())
        return decision

    legal_present = any(t.claim_type is ClaimType.legal for t in claim_tags)
    if legal_present and not _body_has_primary_regulatory_citation(payload.body):
        decision = SendGateDecision(
            decision="blocked",
            reasons=("legal_claim_without_primary_regulatory_citation",),
            evaluated_at=_utc_now_iso(),
        )
        target.append_send_gate_decision(decision.to_dict())
        return decision

    if pack.send_gate_enabled and payload.channel is not OutboundChannel.other:
        decision = SendGateDecision(
            decision="affirm_required",
            reasons=("send_gate_enabled",),
            evaluated_at=_utc_now_iso(),
        )
        target.append_send_gate_decision(decision.to_dict())
        return decision

    decision = SendGateDecision(
        decision="auto_pass",
        reasons=("no_gate_trigger",),
        evaluated_at=_utc_now_iso(),
    )
    target.append_send_gate_decision(decision.to_dict())
    return decision


# ----------------------------------------------------------------- hygiene apply
def apply_hygiene(
    text: str,
    *,
    pack: HonestyPack,
    applier_id: str,
    store: ExplanationStore | None = None,
) -> HygieneApplicationResult:
    """REQ 3303-R16 — append-only receipt for hygiene application.

    Disabled pack returns a no-op receipt with `reasons=("pack_disabled",)`.
    Enabled pack records which rules were considered. The default hygiene
    rules are advisory/structural-only; this function therefore does not
    mutate the text — `modified=False` is the documented baseline.
    """
    target = store if store is not None else get_default_store()

    if not pack.enabled:
        result = _disabled_hygiene_result()
        target.append_hygiene_application(result.to_dict())
        return result

    rule_ids = pack.hygiene_policy.rule_ids()
    result = HygieneApplicationResult(
        application_id=str(uuid.uuid4()),
        rules_applied=rule_ids,
        modified=False,
        output=text,
        recorded_at=_utc_now_iso(),
        reasons=(f"applier_id={applier_id}",),
    )
    target.append_hygiene_application(result.to_dict())
    return result


# ----------------------------------------------------------------- rule routing
def propose_hygiene_rule_change(
    rule: HygieneRule,
    *,
    observer_id: str,
    reason: str,
    proposal_id: str | None = None,
) -> str:
    """REQ 3303-R13 — route a hygiene-rule change through 5b lifecycle.

    Calls `runtime.governance.resilience.learning_lifecycle.submit_observation`
    with an opaque payload describing the proposed rule change. Returns the
    `proposal_id`. The honesty pack has NO direct rule-mutation API.
    """
    try:
        from src.protocols.runtime.governance.resilience import learning_lifecycle
    except ImportError as exc:  # pragma: no cover  (defensive only)
        raise PackRoutingError(f"learning_lifecycle import failed: {exc}") from exc

    pid = proposal_id if proposal_id is not None else str(uuid.uuid4())
    payload = {
        "rule_id": rule.rule_id,
        "description": rule.description,
        "applies_to": rule.applies_to,
        "source": "honesty_pack",
    }
    try:
        learning_lifecycle.submit_observation(
            proposal_id=pid,
            observation_author=observer_id,
            pattern_source="honesty_pack.propose_hygiene_rule_change",
            proposed_policy_delta=payload,
            reason=reason,
        )
    except Exception as exc:
        raise PackRoutingError(f"submit_observation failed: {exc}") from exc
    return pid


# ----------------------------------------------------------------- audit export
def _dump_deterministic(records: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """Sort records by (timestamp, secondary id) and round-trip through
    json.dumps(sort_keys=True) so output is bit-stable."""
    records = sorted(records, key=lambda d: (d.get(key, ""), d.get("application_id", d.get("evaluated_at", ""))))
    return [json.loads(json.dumps(r, sort_keys=True)) for r in records]


def export_applications(
    *,
    since: str | None = None,
    store: ExplanationStore | None = None,
) -> dict[str, Any]:
    """REQ 3303-R17 — deterministic audit export of hygiene applications."""
    target = store if store is not None else get_default_store()
    records = list(target.iter_hygiene_applications())
    if since is not None:
        records = [r for r in records if r.get("recorded_at", "") >= since]
    sorted_records = _dump_deterministic(records, "recorded_at")
    return {
        "schema_version": "1",
        "generated_at": _utc_now_iso(),
        "applications": sorted_records,
    }


def export_send_gate(
    *,
    since: str | None = None,
    store: ExplanationStore | None = None,
) -> dict[str, Any]:
    """REQ 3303-R17 — deterministic audit export of send-gate decisions."""
    target = store if store is not None else get_default_store()
    records = list(target.iter_send_gate_decisions())
    if since is not None:
        records = [r for r in records if r.get("evaluated_at", "") >= since]
    sorted_records = _dump_deterministic(records, "evaluated_at")
    return {
        "schema_version": "1",
        "generated_at": _utc_now_iso(),
        "decisions": sorted_records,
    }


__all__ = [
    "OutboundChannel",
    "OutboundPayload",
    "SendGateDecision",
    "HygieneApplicationResult",
    "HonestyPack",
    "evaluate_send_gate",
    "apply_hygiene",
    "propose_hygiene_rule_change",
    "export_applications",
    "export_send_gate",
    "HonestyPackError",
    "MixedHonestyError",
    "HygieneConfigError",
    "PackRoutingError",
]
