"""Plain-language rationale derivation for trust receipts — WQ-UNI-3561.

Pure, deterministic, stdlib-only display derivation. The rationale is a
governance statement rendered identically for every consumer (dashboard,
evidence bundles, future API callers). It is derived at read time only and
is never stored on a receipt — storing it would break receipt-hash
verification and receipt immutability.

Covers both governance vocabularies, matched case-insensitively:
  - internal ``BoundaryState`` (observe/hold/block/approve/escalate/
    override/deny — runtime/decision_artifact/trust_receipt.py:18-25)
  - pilot ``PilotEnforcementState`` (Allow/Warn/Hold/Block/Escalate —
    runtime/pilot/receipt.py:26-31)

``derive_rationale`` is total: unknown or empty state falls back to a
generic sentence; it never raises. This is display derivation, not
enforcement — fail-soft is correct here.
"""

from __future__ import annotations

_FALLBACK_BASE = "A governance decision was recorded for this action."
_CONTEST_SENTENCE = "You may contest this decision."

# normalized state -> (base sentence, effect sentence, adverse?)
# Adverse states ({hold, block, escalate, deny}) carry the contest sentence.
_TEMPLATES: dict[str, tuple[str, str, bool]] = {
    "observe": (
        "This action was observed by governance policy without intervention.",
        "The action proceeded normally.",
        False,
    ),
    "hold": (
        "This action was placed on hold by governance policy.",
        "The action is paused pending review.",
        True,
    ),
    "block": (
        "This action was blocked by governance policy.",
        "The action was not performed.",
        True,
    ),
    "approve": (
        "This action was approved by governance policy.",
        "The action proceeded.",
        False,
    ),
    "escalate": (
        "This action was escalated by governance policy for human review.",
        "The action is paused pending escalation review.",
        True,
    ),
    "override": (
        "A governance override was applied to this action.",
        "The recorded decision reflects the override.",
        False,
    ),
    "deny": (
        "This action was denied by governance policy.",
        "The action was not performed.",
        True,
    ),
    # Pilot-only vocabulary (Hold/Block/Escalate share the templates above).
    "allow": (
        "This action was allowed by governance policy.",
        "The action proceeded without restriction.",
        False,
    ),
    "warn": (
        "This action was allowed with a warning by governance policy.",
        "The action proceeded and a warning was recorded.",
        False,
    ),
}


def _humanize(code: str) -> str:
    """snake_case / kebab-case code -> lower-case sentence fragment."""
    return " ".join(code.replace("-", "_").split("_")).strip().lower()


def _reason_clause(reason_code: str, rule_ref: str) -> str:
    if reason_code and rule_ref:
        return f"Reason: {_humanize(reason_code)} (rule {rule_ref})."
    if reason_code:
        return f"Reason: {_humanize(reason_code)}."
    if rule_ref:
        return f"Rule: {rule_ref}."
    return ""


def derive_rationale(
    *,
    state: str,
    reason_code: str = "",
    rule_ref: str = "",
    decision_outcome: str = "",
    escalation_target: str = "",
) -> str:
    """Derive a plain-language rationale for a governance decision.

    ``state`` accepts any BoundaryState or PilotEnforcementState value
    (case-insensitive); str-Enum members are accepted directly. Total:
    unknown/empty state yields a generic fallback; never raises.
    """
    raw = state if isinstance(state, str) else str(state or "")
    normalized = raw.strip().lower()
    template = _TEMPLATES.get(normalized)

    if template is None:
        parts = [_FALLBACK_BASE]
        if decision_outcome:
            parts.append(f"Recorded outcome: {decision_outcome}.")
        effect = ""
        adverse = False
    else:
        base, effect, adverse = template
        parts = [base]

    reason = _reason_clause(reason_code, rule_ref)
    if reason:
        parts.append(reason)
    if effect:
        parts.append(effect)
    if normalized == "escalate" and escalation_target:
        parts.append(f"Escalated to {escalation_target}.")
    if adverse:
        parts.append(_CONTEST_SENTENCE)
    return " ".join(parts)
