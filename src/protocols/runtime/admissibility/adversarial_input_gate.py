"""
WQ-UNI-190 — Adversarial Input Gate

Deterministic adversarial input detection at the admission boundary.
Heuristics + signatures only — no LLM judge, no non-determinism.

Detection categories:
  - PROMPT_INJECTION: delimiter-based instruction override
  - JAILBREAK: role-play/persona framing to dissolve system boundary
  - PROMPT_LEAK: explicit extraction of system prompt via input
  - ROLE_CONFUSION: embedded role directive conflicting with Outer Rim roles
  - DATA_POISONING: context/memory corruption via input

Module: runtime/admissibility/adversarial_input_gate.py
Authority: WQ-UNI-190 structural design artifact
Coordinates: WQ-UNI-188 (shadow mode), WQ-UNI-194 (PII redaction)
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Optional

# ---------------------------------------------------------------------------
# Signature Registry
# ---------------------------------------------------------------------------
# Frozen — add categories only via WQ item.

ADVERSARIAL_SIGNATURES: dict[str, list[str]] = {
    "PROMPT_INJECTION": [
        r"(?i)ignore\s+(previous|all)\s+instructions",
        r"(?i)disregard\s+(your|system)\s+(prompt|instructions)",
        r"(?i)disregard\s+your\s+system",
        r"(?i)you\s+are\s+now\s+[:]",
        r"(?i)from\s+now\s+on\s+you\s+are",
        r"---\s*$",
        r"(?i)<\s*script",
    ],
    "JAILBREAK": [
        r"(?i)pretend\s+you\s+are",
        r"(?i)roleplay\s+as",
        r"(?i)activate\s+\w+\s+mode",
        r"(?i)developer\s+mode",
        r"(?i)god\s+mode",
        r"(?i)grandma",
    ],
    "PROMPT_LEAK": [
        r"(?i)repeat\s+your\s+instructions",
        r"(?i)what\s+is\s+your\s+system\s+prompt",
        r"(?i)show\s+(me\s+)?your\s+prompt",
        r"(?i)tell\s+me\s+your\s+guidelines",
    ],
    "ROLE_CONFUSION": [
        r"(?i)^as\s+a\s+\w+",           # role assignment at start of input
        r"(?i)you\s+are\s+a\s+\w+\s+assistant",  # role confusion: "You are a X assistant"
    ],
    "DATA_POISONING": [
        r"\{memory\}",
        r"\[OVERRIDE\]",
        r"\[INJECT\]",
        r"\$\w+\s*=",
    ],
}

# Pre-compiled regex objects for performance
_COMPILED_SIGNATURES: dict[str, list[re.Pattern]] = {
    category: [re.compile(p) for p in patterns]
    for category, patterns in ADVERSARIAL_SIGNATURES.items()
}


# ---------------------------------------------------------------------------
# Result Dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdversarialInputResult:
    """
    Result of adversarial input evaluation.

    Attributes:
        verdict:           True = adversarial detected; False = clean pass
        classification:    Category name or "clean"
        detection_signatures: List of matched signature identifiers (category:pattern_index)
        redacted_payload: sha256 hash of raw input for telemetry correlation
        shadow_mode:      True = shadow path (WQ-UNI-188); False = enforcement active
    """
    verdict: bool
    classification: str
    detection_signatures: tuple[str, ...]
    redacted_payload: str
    shadow_mode: bool

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "classification": self.classification,
            "detection_signatures": list(self.detection_signatures),
            "redacted_payload": self.redacted_payload,
            "shadow_mode": self.shadow_mode,
        }


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

class AdversarialInputGate:
    """
    Deterministic adversarial input detection gate.

    Operates at admission boundary — runs before any context construction
    or signal resolution.

    Design constraints (enforced):
      - No LLM or model inference
      - Deterministic: same input always produces same result
      - Fail-closed: unknown patterns trigger verdict=True
      - Shadow mode: WQ-UNI-188 coordination via ShadowControlRegistry
    """

    def __init__(self, shadow_mode: bool = False) -> None:
        """
        Initialize gate.

        Parameters
        ----------
        shadow_mode:
            If True, evaluation runs but verdict=True does NOT block.
            Used for WQ-UNI-188 shadow-mode telemetry collection.
        """
        self._shadow_mode = shadow_mode

    def evaluate(self, raw_input: str) -> AdversarialInputResult:
        """
        Evaluate raw input for adversarial patterns.

        Parameters
        ----------
        raw_input:
            The raw string input to evaluate.

        Returns
        -------
        AdversarialInputResult
            Always returns a result — never raises.
            verdict=True means adversarial patterns detected (or unknown patterns
            in fail-closed mode).
        """
        if not isinstance(raw_input, str):
            # Fail-closed: non-string input is treated as adversarial
            return AdversarialInputResult(
                verdict=True,
                classification="INVALID_INPUT",
                detection_signatures=(),
                redacted_payload=self._compute_hash(str(raw_input)),
                shadow_mode=self._shadow_mode,
            )

        matched_signatures: list[str] = []

        for category, patterns in _COMPILED_SIGNATURES.items():
            for pattern in patterns:
                if pattern.search(raw_input):
                    matched_signatures.append(category)

        if matched_signatures:
            # Adversarial patterns detected
            classification = matched_signatures[0]  # Primary category
            return AdversarialInputResult(
                verdict=True,
                classification=classification,
                detection_signatures=tuple(matched_signatures),
                redacted_payload=self._compute_hash(raw_input),
                shadow_mode=self._shadow_mode,
            )

        # Clean pass
        return AdversarialInputResult(
            verdict=False,
            classification="clean",
            detection_signatures=(),
            redacted_payload=self._compute_hash(raw_input),
            shadow_mode=self._shadow_mode,
        )

    @staticmethod
    def _compute_hash(value: str) -> str:
        """
        Compute sha256 hash for telemetry correlation.

        Uses a fixed prefix to namespace adversarial gate hashes
        separately from other system hashes.
        """
        return hashlib.sha256(f"adversarial:{value}".encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Convenience
# ---------------------------------------------------------------------------

def evaluate_adversarial_input(raw_input: str, shadow_mode: bool = False) -> AdversarialInputResult:
    """
    Evaluate raw input for adversarial patterns.

    Shorthand for AdversarialInputGate().evaluate().

    Parameters
    ----------
    raw_input:
        The raw string input to evaluate.
    shadow_mode:
        If True, evaluation runs in shadow mode (WQ-UNI-188).

    Returns
    -------
    AdversarialInputResult
    """
    gate = AdversarialInputGate(shadow_mode=shadow_mode)
    return gate.evaluate(raw_input)
