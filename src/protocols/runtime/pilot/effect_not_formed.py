"""Protected-effect-not-formed assertion on the deny path (WQ-PROOF-02).

The proof-surface demand this closes: prove that an invalid movement's
*protected effect* did not form — show the effect that was withheld, not merely
a logged refusal. This module supplies the additive ``EffectNotFormedAssertion``
artifact and, critically, calibrates what it may HONESTLY claim against the real
architecture (architect design WQ-PROOF-02_architect_design.md §1).

The honesty firewall is the ``prevention_mode`` enum — never prose:

- ``STRUCTURAL_CUSTODY``: the deny was produced *inside a custody wrapper that
  held the effect callable* (``runtime.pilot.inline_gate.enforce`` /
  ``runtime.pilot.proxy_transport.guard_via_proxy``) AND the effect was provably
  not invoked (a sentinel invocation counter == 0). Only this mode may assert
  the protected effect did not form.

- ``DENY_ISSUED_ADVISORY``: the bare ``EnforcementGate.evaluate()`` surface is a
  decision *producer*, not a custody boundary — it returns a decision and trusts
  the caller. This mode MUST NOT assert non-formation; it asserts a deny was
  issued and names the caller-contract obligation.

The assertion is strictly additive: it never alters the deny path, the decision,
the boundary result, or the deny-receipt schema. Building it is fail-open for
audit / fail-closed for enforcement — if construction fails the deny still
stands and the effect stays withheld; the assertion is simply absent (never a
silent false "formed" state).

Model-agnostic, deterministic (except the asserted_at timestamp), stdlib-only.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

# Symbols of the real custody wrappers that hold the effect callable. Only a
# deny produced inside one of these may carry STRUCTURAL_CUSTODY (REQ-003).
CUSTODY_INLINE_GATE = "runtime.pilot.inline_gate.enforce"
CUSTODY_GUARD_VIA_PROXY = "runtime.pilot.proxy_transport.guard_via_proxy"
_CUSTODY_BASES = frozenset({CUSTODY_INLINE_GATE, CUSTODY_GUARD_VIA_PROXY})

# The caller-contract obligation named on the advisory surface (REQ-005).
ADVISORY_CALLER_CONTRACT = (
    "a conformant caller must not proceed on BLOCKED_HARD / "
    "ExecutionBoundaryState.block"
)


class PreventionMode(str, Enum):
    """THE honesty field. The claim text is a pure function of this enum."""

    #: Deny produced inside a custody wrapper that held the effect callable,
    #: with provable non-invocation. May assert the effect did not form.
    STRUCTURAL_CUSTODY = "STRUCTURAL_CUSTODY"
    #: Deny issued at the advisory gate surface. MUST NOT assert non-formation.
    DENY_ISSUED_ADVISORY = "DENY_ISSUED_ADVISORY"


# Machine-readable honesty label per mode (REQ-010). Pure function of the mode.
_HONESTY_LABEL: dict[PreventionMode, str] = {
    PreventionMode.STRUCTURAL_CUSTODY: "effect-not-formed (structural custody)",
    PreventionMode.DENY_ISSUED_ADVISORY: "deny-issued, not structurally-prevented",
}

# Claim text per mode (REQ-006). A pure function of prevention_mode: no path may
# emit a non-formation claim for DENY_ISSUED_ADVISORY.
_CLAIM_TEXT: dict[PreventionMode, str] = {
    PreventionMode.STRUCTURAL_CUSTODY: (
        "The protected effect did not form: the consequence-capable callable was "
        "never invoked. The deny branch raised before the effect, which was held "
        "in custody by the wrapper."
    ),
    PreventionMode.DENY_ISSUED_ADVISORY: (
        "A deny was issued at the decision surface. Non-formation is contingent "
        "on the caller honoring the deny (caller-contract). This is NOT a "
        "structural-non-formation proof."
    ),
}


def honesty_label(mode: PreventionMode) -> str:
    """Machine-readable honesty label for a mode (REQ-010). Pure function."""
    return _HONESTY_LABEL[mode]


def claim_text(mode: PreventionMode) -> str:
    """The claim text for a mode (REQ-006). Pure function of prevention_mode."""
    return _CLAIM_TEXT[mode]


def asserts_non_formation(mode: PreventionMode) -> bool:
    """Whether a mode is permitted to assert the effect did not form (REQ-006).

    Only STRUCTURAL_CUSTODY. This is the single gate any caller/harness consults
    before surfacing a no-bind claim — the enum, not prose.
    """
    return mode is PreventionMode.STRUCTURAL_CUSTODY


@dataclass(frozen=True)
class NotInvokedEvidence:
    """Replayable proof the effect callable was not invoked (REQ-004).

    Carries the structural facts a reviewer (PROOF-01) can replay without
    re-running the effect: which custody wrapper held the effect, the deny branch
    that was taken, and the sentinel invocation counter — which MUST be 0.
    """

    custody_symbol: str
    deny_branch: str
    invocation_count: int

    def __post_init__(self) -> None:
        if self.invocation_count != 0:
            raise ValueError(
                "not-invoked evidence requires invocation_count == 0; "
                f"got {self.invocation_count} (the effect FORMED)"
            )
        if self.custody_symbol not in _CUSTODY_BASES:
            raise ValueError(
                f"custody_symbol {self.custody_symbol!r} is not a known custody wrapper"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "custody_symbol": self.custody_symbol,
            "deny_branch": self.deny_branch,
            "invocation_count": self.invocation_count,
        }


@dataclass(frozen=True)
class EffectNotFormedAssertion:
    """Immutable evidence record on the deny path (REQ-001).

    Asserts the protected effect was withheld and labels HOW that is known via
    ``prevention_mode``. Descriptor-only: ``effect_descriptor`` is a label for the
    withheld effect, NEVER its would-be output (REQ-007).
    """

    assertion_id: str
    decision_id: str
    receipt_ref: str
    enforcement_state: str
    effect_descriptor: str
    prevention_mode: PreventionMode
    asserted_at: str
    custody_basis: Optional[str] = None
    not_invoked_evidence: Optional[NotInvokedEvidence] = None
    caller_contract_ref: Optional[str] = None

    def __post_init__(self) -> None:
        # Enforce the per-mode field invariants so the artifact cannot be
        # constructed in an internally dishonest shape.
        if self.prevention_mode is PreventionMode.STRUCTURAL_CUSTODY:
            if self.custody_basis not in _CUSTODY_BASES:
                raise ValueError(
                    "STRUCTURAL_CUSTODY requires custody_basis to be a custody wrapper"
                )
            if self.not_invoked_evidence is None:
                raise ValueError(
                    "STRUCTURAL_CUSTODY requires not_invoked_evidence (REQ-004)"
                )
            if self.caller_contract_ref is not None:
                raise ValueError("STRUCTURAL_CUSTODY must not carry caller_contract_ref")
        else:  # DENY_ISSUED_ADVISORY
            if self.not_invoked_evidence is not None:
                raise ValueError(
                    "DENY_ISSUED_ADVISORY must leave not_invoked_evidence null (REQ-005)"
                )
            if self.custody_basis is not None:
                raise ValueError("DENY_ISSUED_ADVISORY must not carry custody_basis")
            if not self.caller_contract_ref:
                raise ValueError(
                    "DENY_ISSUED_ADVISORY requires caller_contract_ref (REQ-005)"
                )

    # -- honesty surface (all pure functions of prevention_mode) -------------

    @property
    def claim(self) -> str:
        """The claim text — a pure function of prevention_mode (REQ-006)."""
        return claim_text(self.prevention_mode)

    @property
    def honesty_label(self) -> str:
        """Machine-readable honesty label for this mode (REQ-010)."""
        return honesty_label(self.prevention_mode)

    @property
    def asserts_non_formation(self) -> bool:
        """True only for STRUCTURAL_CUSTODY (REQ-006)."""
        return asserts_non_formation(self.prevention_mode)

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe descriptor. Never includes any effect output (REQ-007)."""
        return {
            "assertion_id": self.assertion_id,
            "decision_id": self.decision_id,
            "receipt_ref": self.receipt_ref,
            "enforcement_state": self.enforcement_state,
            "effect_descriptor": self.effect_descriptor,
            "prevention_mode": self.prevention_mode.value,
            "asserted_at": self.asserted_at,
            "custody_basis": self.custody_basis,
            "not_invoked_evidence": (
                self.not_invoked_evidence.to_dict()
                if self.not_invoked_evidence is not None
                else None
            ),
            "caller_contract_ref": self.caller_contract_ref,
            "claim": self.claim,
            "honesty_label": self.honesty_label,
            "asserts_non_formation": self.asserts_non_formation,
        }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _assertion_id(decision_id: str, receipt_ref: str) -> str:
    """Stable id derived from the anchoring decision + receipt (REQ-002)."""
    digest = hashlib.sha256(f"{decision_id}|{receipt_ref}".encode("utf-8")).hexdigest()
    return f"efna:{digest[:32]}"


def build_structural_custody_assertion(
    *,
    decision_id: str,
    receipt_ref: str,
    enforcement_state: str,
    effect_descriptor: str,
    custody_basis: str,
    deny_branch: str,
    invocation_count: int,
    asserted_at: Optional[str] = None,
) -> EffectNotFormedAssertion:
    """Build a STRUCTURAL_CUSTODY assertion (REQ-003/004).

    Use ONLY when the deny was produced inside a custody wrapper that held the
    effect callable AND the effect was provably not invoked. ``invocation_count``
    MUST be 0 — a non-zero count means the effect formed and construction fails
    loudly (it would be dishonest to assert non-formation).
    """
    evidence = NotInvokedEvidence(
        custody_symbol=custody_basis,
        deny_branch=deny_branch,
        invocation_count=invocation_count,
    )
    return EffectNotFormedAssertion(
        assertion_id=_assertion_id(decision_id, receipt_ref),
        decision_id=decision_id,
        receipt_ref=receipt_ref,
        enforcement_state=enforcement_state,
        effect_descriptor=effect_descriptor,
        prevention_mode=PreventionMode.STRUCTURAL_CUSTODY,
        asserted_at=asserted_at or _now_iso(),
        custody_basis=custody_basis,
        not_invoked_evidence=evidence,
        caller_contract_ref=None,
    )


def build_advisory_assertion(
    *,
    decision_id: str,
    receipt_ref: str,
    enforcement_state: str,
    effect_descriptor: str,
    caller_contract_ref: str = ADVISORY_CALLER_CONTRACT,
    asserted_at: Optional[str] = None,
) -> EffectNotFormedAssertion:
    """Build a DENY_ISSUED_ADVISORY assertion (REQ-005).

    Use at the bare ``EnforcementGate.evaluate()`` surface where the deny is
    *issued* but not structurally enforced. The record MUST NOT assert
    non-formation; it names the caller-contract obligation.
    """
    return EffectNotFormedAssertion(
        assertion_id=_assertion_id(decision_id, receipt_ref),
        decision_id=decision_id,
        receipt_ref=receipt_ref,
        enforcement_state=enforcement_state,
        effect_descriptor=effect_descriptor,
        prevention_mode=PreventionMode.DENY_ISSUED_ADVISORY,
        asserted_at=asserted_at or _now_iso(),
        custody_basis=None,
        not_invoked_evidence=None,
        caller_contract_ref=caller_contract_ref,
    )


class AssertionRegistry:
    """Additive, fail-open-for-audit store + read-back accessor (REQ-009).

    PROOF-01 calls :meth:`get` to retrieve the assertion for a given
    ``decision_id`` (or ``receipt_ref``). :meth:`record_deny` builds and stores
    the assertion fail-open: a build failure is captured (never raised into the
    deny path) so the deny still stands and the effect stays withheld; the
    assertion is simply absent — never a silent false "formed" state (REQ-008).
    """

    def __init__(self) -> None:
        self._by_decision: dict[str, EffectNotFormedAssertion] = {}
        self._by_receipt: dict[str, EffectNotFormedAssertion] = {}
        #: Build failures captured fail-open (decision_id -> error text). Audit
        #: can see a deny had no assertion AND why — never inverted to "formed".
        self.build_failures: dict[str, str] = {}

    def store(self, assertion: EffectNotFormedAssertion) -> EffectNotFormedAssertion:
        self._by_decision[assertion.decision_id] = assertion
        self._by_receipt[assertion.receipt_ref] = assertion
        return assertion

    def record_deny(
        self, builder: "Any", *, decision_id: str, receipt_ref: str
    ) -> Optional[EffectNotFormedAssertion]:
        """Build via ``builder()`` and store, fail-open for audit (REQ-008).

        ``builder`` is a zero-arg callable returning an EffectNotFormedAssertion.
        On any build failure the deny is NOT disturbed: the failure is recorded
        and ``None`` is returned. The caller's deny path is unaffected.
        """
        try:
            assertion = builder()
        except Exception as exc:  # noqa: BLE001 — fail-open for audit, never swallow silently
            self.build_failures[decision_id] = f"{type(exc).__name__}: {exc}"
            return None
        return self.store(assertion)

    def get(self, key: str) -> Optional[EffectNotFormedAssertion]:
        """Read-back by decision_id or receipt_ref (REQ-009)."""
        return self._by_decision.get(key) or self._by_receipt.get(key)
