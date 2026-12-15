"""
Deep Input Validation & Semantic Guardrails — WQ-333.

SemanticValidator applies pluggable semantic rules to an input payload after
schema validation has already passed.  Inputs that are structurally valid but
semantically unsafe are rejected via SemanticRejection.  Every rejection is
forwarded to the supplied SemanticRejectionLog so that misuse attempts are
detectable after the fact.

Usage
-----
    log = SemanticRejectionLog()
    validator = SemanticValidator(actor_id="svc-ingestion", rejection_log=log)
    validator.validate(payload)   # raises SemanticRejection on violation

Built-in rules
--------------
- empty_payload      : payload dict is None or empty
- oversized_string   : any string field exceeds MAX_STRING_LENGTH
- disallowed_keys    : payload contains keys in the block-list
- null_bytes         : any string value contains NUL (\\x00)
- unicode_surrogates : any string value contains lone UTF-16 surrogates
- excessive_nesting  : dict/list nesting exceeds MAX_NESTING_DEPTH

Custom rules can be registered via register_rule().
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

MAX_STRING_LENGTH: int = 8192
MAX_NESTING_DEPTH: int = 10

# Keys that must not appear in any validated payload.
_DEFAULT_BLOCKED_KEYS: frozenset = frozenset(
    {
        "__proto__",
        "constructor",
        "prototype",
        "__class__",
        "__import__",
    }
)

_SURROGATE_RE = re.compile(r"[\uD800-\uDFFF]")


# ---------------------------------------------------------------------------
# Rejection exception
# ---------------------------------------------------------------------------


class SemanticRejection(Exception):
    """Raised when a payload fails semantic validation.

    Attributes
    ----------
    rule:     The name of the rule that triggered the rejection.
    detail:   Human-readable description of what was wrong.
    payload:  The original payload (for logging; may be None if not safe to keep).
    """

    def __init__(self, rule: str, detail: str, payload: Any = None) -> None:
        super().__init__(f"[{rule}] {detail}")
        self.rule = rule
        self.detail = detail
        self.payload = payload


# ---------------------------------------------------------------------------
# Rule type
# ---------------------------------------------------------------------------

RuleFunc = Callable[[Any], Optional[str]]
"""A rule function receives the full payload and returns either:
   - None       : payload passes this rule
   - str        : a non-empty reason string if the payload should be rejected
"""


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------


@dataclass
class SemanticValidator:
    """Apply semantic guardrails to an input payload.

    Parameters
    ----------
    actor_id:
        Identifies the calling actor — recorded in every rejection log entry.
    rejection_log:
        Optional SemanticRejectionLog instance.  When supplied, every
        rejection is appended before the exception is raised.
    blocked_keys:
        Override the default set of disallowed payload keys.
    max_string_length:
        Override the per-field string length limit.
    max_nesting_depth:
        Override the nesting depth limit.
    """

    actor_id: str
    rejection_log: Any = None  # SemanticRejectionLog or None
    blocked_keys: frozenset = field(default_factory=lambda: _DEFAULT_BLOCKED_KEYS)
    max_string_length: int = MAX_STRING_LENGTH
    max_nesting_depth: int = MAX_NESTING_DEPTH

    def __post_init__(self) -> None:
        self._custom_rules: List[tuple] = []  # list of (name, func)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def register_rule(self, name: str, func: RuleFunc) -> None:
        """Register a custom semantic rule.

        The rule function receives the full payload dict and must return
        None (pass) or a non-empty string reason (reject).
        """
        if not name or not callable(func):
            raise ValueError("rule must have a non-empty name and be callable")
        self._custom_rules.append((name, func))

    def validate(self, payload: Any) -> None:
        """Validate *payload* against all semantic rules.

        Raises
        ------
        SemanticRejection
            On the first rule that fires.  The rejection is also appended to
            the rejection_log (if one was supplied) before the exception
            propagates.
        """
        self._run_builtin_rules(payload)
        self._run_custom_rules(payload)

    # ------------------------------------------------------------------
    # Built-in rule implementations
    # ------------------------------------------------------------------

    def _run_builtin_rules(self, payload: Any) -> None:
        # 1. Empty payload
        if payload is None or (isinstance(payload, dict) and len(payload) == 0):
            self._reject("empty_payload", "payload is None or empty", payload)

        if not isinstance(payload, dict):
            # Non-dict payloads pass the built-in structural checks (custom
            # rules may still apply).
            return

        for key, value in payload.items():
            key_str = str(key)

            # 2. Disallowed keys
            if key_str in self.blocked_keys:
                self._reject(
                    "disallowed_keys",
                    f"key {key_str!r} is not permitted",
                    payload,
                )

            # 3. String-level checks
            if isinstance(value, str):
                if len(value) > self.max_string_length:
                    self._reject(
                        "oversized_string",
                        f"field {key_str!r} exceeds maximum length "
                        f"({len(value)} > {self.max_string_length})",
                        payload,
                    )
                if "\x00" in value:
                    self._reject(
                        "null_bytes",
                        f"field {key_str!r} contains NUL byte",
                        payload,
                    )
                if _SURROGATE_RE.search(value):
                    self._reject(
                        "unicode_surrogates",
                        f"field {key_str!r} contains lone UTF-16 surrogates",
                        payload,
                    )

        # 4. Nesting depth
        depth = _nesting_depth(payload)
        if depth > self.max_nesting_depth:
            self._reject(
                "excessive_nesting",
                f"nesting depth {depth} exceeds limit {self.max_nesting_depth}",
                payload,
            )

    def _run_custom_rules(self, payload: Any) -> None:
        for name, func in self._custom_rules:
            reason = func(payload)
            if reason:
                self._reject(name, reason, payload)

    # ------------------------------------------------------------------
    # Rejection helper
    # ------------------------------------------------------------------

    def _reject(self, rule: str, detail: str, payload: Any) -> None:
        """Log and raise a SemanticRejection."""
        if self.rejection_log is not None:
            try:
                self.rejection_log.append(
                    actor_id=self.actor_id,
                    rule=rule,
                    detail=detail,
                    timestamp=time.time(),
                )
            except Exception:  # noqa: BLE001 — log failure must never swallow the rejection
                pass
        raise SemanticRejection(rule=rule, detail=detail, payload=payload)


# ---------------------------------------------------------------------------
# validate_semantic_types convenience (used by L2 Semantic Binding Gate)
# ---------------------------------------------------------------------------


def validate_semantic_types(
    data: dict,
    mapping: dict[str, str],
    registry: Any,  # SemanticTypeRegistry
) -> list[str]:
    """Validate *data* fields against semantic types declared in *registry*.

    *mapping* maps field names in *data* to semantic type names known to
    the registry.  Returns a list of violation messages (empty = all valid).
    """
    violations: list[str] = []
    for field_name, type_name in mapping.items():
        st = registry.get(type_name)
        if st is None:
            violations.append(f"unknown semantic type {type_name!r} for field {field_name!r}")
            continue
        value = data.get(field_name)
        err = st.validate(value)
        if err is not None:
            violations.append(f"{field_name}: {err}")
    return violations


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _nesting_depth(obj: Any, _depth: int = 0) -> int:
    if isinstance(obj, dict):
        if not obj:
            return _depth
        return max(_nesting_depth(v, _depth + 1) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return _depth
        return max(_nesting_depth(v, _depth + 1) for v in obj)
    return _depth
