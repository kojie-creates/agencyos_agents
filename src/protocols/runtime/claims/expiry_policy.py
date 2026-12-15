"""WQ-UNI-3358 — Expiry policy loader and store.

Loads ``context/governance/expiry_policy.yaml`` and exposes per-claim-kind
window / severity / grace / escalation lookups. Validation is strict: negative
windows, negative grace, unknown severity, or unknown claim kinds raise.

The schema mirrors §4.3 of the cluster_4b architect design:

    ExpiryPolicy
      version: str
      rules: dict[ClaimKind, ExpiryRule]

    ExpiryRule
      window_days: int                # > 0
      severity_on_expiry: Severity    # low|medium|high|critical
      grace_period_days: int          # >= 0
      escalation_step: int            # 0..3 notches
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Mapping

import yaml


# ---------------------------------------------------------------------------
# Severity ordering (low -> critical). Used by the sweeper for escalation.
# ---------------------------------------------------------------------------

SEVERITY_ORDER = ("low", "medium", "high", "critical")
_VALID_SEVERITIES = frozenset(SEVERITY_ORDER)


class ValidationError(ValueError):
    """Raised when ``expiry_policy.yaml`` fails schema validation."""


class UnknownClaimKindError(KeyError):
    """Raised when a lookup is attempted for a claim_kind absent from policy."""

    def __init__(self, claim_kind: str) -> None:
        super().__init__(claim_kind)
        self.claim_kind = claim_kind

    def __str__(self) -> str:  # pragma: no cover - trivial formatting
        return f"unknown claim_kind: {self.claim_kind!r}"


# ---------------------------------------------------------------------------
# Schema records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExpiryRule:
    window_days: int
    severity_on_expiry: str
    grace_period_days: int
    escalation_step: int


@dataclass(frozen=True)
class ExpiryPolicy:
    version: str
    rules: Mapping[str, ExpiryRule]


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------


def _default_policy_path() -> str:
    # runtime/claims/expiry_policy.py -> repo root / context / governance / ...
    runtime_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_root = os.path.dirname(runtime_dir)
    return os.path.join(repo_root, "context", "governance", "expiry_policy.yaml")


def _validate_rule(claim_kind: str, raw: object) -> ExpiryRule:
    if not isinstance(raw, dict):
        raise ValidationError(
            f"rule for claim_kind {claim_kind!r} must be a mapping, got {type(raw).__name__}"
        )
    required = ("window_days", "severity_on_expiry", "grace_period_days", "escalation_step")
    missing = [k for k in required if k not in raw]
    if missing:
        raise ValidationError(
            f"rule for claim_kind {claim_kind!r} missing keys: {missing}"
        )

    window = raw["window_days"]
    grace = raw["grace_period_days"]
    step = raw["escalation_step"]
    severity = raw["severity_on_expiry"]

    if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
        raise ValidationError(
            f"window_days for {claim_kind!r} must be positive int, got {window!r}"
        )
    if not isinstance(grace, int) or isinstance(grace, bool) or grace < 0:
        raise ValidationError(
            f"grace_period_days for {claim_kind!r} must be non-negative int, got {grace!r}"
        )
    if not isinstance(step, int) or isinstance(step, bool) or not (0 <= step <= 3):
        raise ValidationError(
            f"escalation_step for {claim_kind!r} must be int in 0..3, got {step!r}"
        )
    if severity not in _VALID_SEVERITIES:
        raise ValidationError(
            f"severity_on_expiry for {claim_kind!r} must be one of {sorted(_VALID_SEVERITIES)}, "
            f"got {severity!r}"
        )

    return ExpiryRule(
        window_days=window,
        severity_on_expiry=severity,
        grace_period_days=grace,
        escalation_step=step,
    )


def load_policy(path: str | None = None) -> ExpiryPolicy:
    """Load and validate the policy file. Raises ValidationError on bad shape."""
    resolved = path or _default_policy_path()
    with open(resolved, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ValidationError("policy file root must be a mapping")
    version = raw.get("version")
    if not isinstance(version, str) or not version:
        raise ValidationError("policy.version must be a non-empty string")
    rules_raw = raw.get("rules")
    if not isinstance(rules_raw, dict) or not rules_raw:
        raise ValidationError("policy.rules must be a non-empty mapping")

    rules: Dict[str, ExpiryRule] = {}
    for claim_kind, rule_raw in rules_raw.items():
        if not isinstance(claim_kind, str) or not claim_kind:
            raise ValidationError(f"claim_kind keys must be non-empty strings, got {claim_kind!r}")
        rules[claim_kind] = _validate_rule(claim_kind, rule_raw)

    return ExpiryPolicy(version=version, rules=rules)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class ExpiryPolicyStore:
    """Lookup facade. Unknown claim_kind raises ``UnknownClaimKindError``."""

    def __init__(self, policy: ExpiryPolicy) -> None:
        self._policy = policy

    @classmethod
    def from_file(cls, path: str | None = None) -> "ExpiryPolicyStore":
        return cls(load_policy(path))

    @property
    def version(self) -> str:
        return self._policy.version

    def _rule(self, claim_kind: str) -> ExpiryRule:
        try:
            return self._policy.rules[claim_kind]
        except KeyError as exc:
            raise UnknownClaimKindError(claim_kind) from exc

    def window_for(self, claim_kind: str) -> int:
        return self._rule(claim_kind).window_days

    def severity_for(self, claim_kind: str) -> str:
        return self._rule(claim_kind).severity_on_expiry

    def grace_for(self, claim_kind: str) -> int:
        return self._rule(claim_kind).grace_period_days

    def escalation_step_for(self, claim_kind: str) -> int:
        return self._rule(claim_kind).escalation_step

    def known_kinds(self) -> tuple[str, ...]:
        return tuple(self._policy.rules.keys())
