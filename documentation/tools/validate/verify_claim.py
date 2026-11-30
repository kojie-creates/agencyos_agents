"""Fail-loud verification helpers (anti-false-negative).

Motivation (2026-06-03 incident): a verification probe that silently returns a
falsy default — `c.get_notes(...) if hasattr(c, "get_notes") else []`,
`except: return None` — cannot distinguish "the artifact is absent" from "I
failed to look". The empty default reads as a real zero, producing false
confidence. That is worse than no check.

These helpers make the verifier itself verifiable:

- `read_back` / `assert_marker` FAIL LOUD on absence — they raise, never return a
  clean-looking falsy default.
- `assert_marker` checks POSITIVE presence of a unique marker, so a no-op read
  path cannot masquerade as "zero results".
- `confirm` models COULD_NOT_CHECK as a DISTINCT verdict. An exception (wrong
  method name, transport error) becomes COULD_NOT_CHECK — never silently folded
  into CONFIRMED or REFUTED. The caller must re-probe; it can never mistake "I
  couldn't look" for a real answer.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable


class Verdict(str, Enum):
    CONFIRMED = "CONFIRMED"
    REFUTED = "REFUTED"
    COULD_NOT_CHECK = "COULD_NOT_CHECK"


class VerificationError(AssertionError):
    """Raised when a claimed artifact is provably absent — loud REFUTED."""


@dataclass(frozen=True)
class CheckResult:
    verdict: Verdict
    detail: str

    @property
    def ok(self) -> bool:
        return self.verdict is Verdict.CONFIRMED


def read_back(path: str | Path) -> str:
    """Return file content, or RAISE. Never returns "" on a missing/empty file —
    absence must be loud, not a falsy default a caller can misread."""
    p = Path(path)
    if not p.exists():
        raise VerificationError(f"read_back: path does not exist: {p}")
    text = p.read_text(encoding="utf-8", errors="replace")
    if text == "":
        raise VerificationError(f"read_back: path is empty: {p}")
    return text


def assert_marker(needle: str, haystack: str, label: str) -> None:
    """Assert a unique marker is PRESENT. Raises VerificationError if absent.
    An empty needle is rejected — an always-true probe verifies nothing."""
    if not needle:
        raise ValueError("assert_marker: empty needle is never a valid probe")
    if needle not in haystack:
        raise VerificationError(f"{label}: marker {needle!r} absent from target")


def confirm(probe: Callable[[], bool], *, label: str = "probe") -> CheckResult:
    """Run a boolean probe. Map ANY exception to COULD_NOT_CHECK (with detail) —
    never silently into a real verdict. The caller MUST treat COULD_NOT_CHECK as
    're-probe needed', NOT as REFUTED."""
    try:
        ok = probe()
    except Exception as e:  # noqa: BLE001 — the whole point is to not swallow silently
        return CheckResult(Verdict.COULD_NOT_CHECK, f"{label}: probe raised {type(e).__name__}: {e}")
    return CheckResult(Verdict.CONFIRMED if ok else Verdict.REFUTED, label)
