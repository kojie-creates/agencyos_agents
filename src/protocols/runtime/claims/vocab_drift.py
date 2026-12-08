"""WQ-UNI-3351: Vocabulary Drift Detector.

Detects when Product-Steward-curated project vocabulary drifts on any
surface (markdown docs, Python identifiers, marketing copy) without an
explicit ``VocabAcceptance`` row.

Design references:
    team/handoffs/cluster_4b_claim_honesty_unified_architect_design.md
    §3 WQ-UNI-3351 REQ-1..REQ-5.

The detector is deliberately lexical (no NLP libraries): it loads the
curated YAML, walks the requested surfaces, and emits drift events when
a banned alias appears or an uncatalogued token shares a stem with a
canonical term.
"""

from __future__ import annotations

import ast
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Optional

import yaml


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class ValidationError(ValueError):
    """Raised when the controlled vocabulary file fails validation."""


class MissingAcceptanceError(RuntimeError):
    """Raised when a drift event is closed without an acceptance row."""


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VocabTerm:
    term: str
    canonical_form: str
    allowed_aliases: tuple[str, ...]
    banned_aliases: tuple[str, ...]
    owner: str


@dataclass(frozen=True)
class ScanHit:
    surface: str  # "markdown" | "python" | "marketing"
    term_found: str
    location: str  # relative path
    line: int


@dataclass(frozen=True)
class VocabDriftEvent:
    term: str
    surface: str
    location: str
    suggested_canonical: str
    severity: str  # "banned" | "uncatalogued"


@dataclass(frozen=True)
class VocabAcceptance:
    term: str
    canonical_form_new: str
    accepted_by: str
    accepted_at: datetime


# ---------------------------------------------------------------------------
# Vocabulary loader (REQ-1)
# ---------------------------------------------------------------------------


def load_vocabulary(path: Path) -> list[VocabTerm]:
    """Load and validate the controlled vocabulary YAML.

    Raises ``ValidationError`` on duplicate canonical_forms or missing
    owners (REQ-1).
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "terms" not in raw:
        raise ValidationError("vocabulary file must contain a 'terms' list")
    seen_canonical: set[str] = set()
    out: list[VocabTerm] = []
    for entry in raw["terms"]:
        if "owner" not in entry or not entry["owner"]:
            raise ValidationError(
                f"missing owner for term {entry.get('term')!r}"
            )
        canonical = entry["canonical_form"]
        if canonical in seen_canonical:
            raise ValidationError(
                f"duplicate canonical_form: {canonical!r}"
            )
        seen_canonical.add(canonical)
        out.append(
            VocabTerm(
                term=entry["term"],
                canonical_form=canonical,
                allowed_aliases=tuple(entry.get("allowed_aliases") or ()),
                banned_aliases=tuple(entry.get("banned_aliases") or ()),
                owner=entry["owner"],
            )
        )
    return out


# ---------------------------------------------------------------------------
# Stem matching (lexical only — REQ-3 / out-of-scope: NLP)
# ---------------------------------------------------------------------------


_STEM_STRIP_SUFFIXES = ("ing", "ed", "es", "s")


def _stem(token: str) -> str:
    t = token.lower()
    for suf in _STEM_STRIP_SUFFIXES:
        if t.endswith(suf) and len(t) > len(suf) + 2:
            return t[: -len(suf)]
    return t


def _all_known_surfaces(term: VocabTerm) -> set[str]:
    return {
        term.canonical_form,
        *term.allowed_aliases,
        *term.banned_aliases,
    }


# ---------------------------------------------------------------------------
# Scanners (REQ-2)
# ---------------------------------------------------------------------------


_MD_GLOBS = ("**/*.md",)


def scan_markdown(roots: Iterable[Path], terms: list[VocabTerm]) -> list[ScanHit]:
    hits: list[ScanHit] = []
    needles = _collect_all_needles(terms)
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.md")):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for lineno, line in enumerate(lines, start=1):
                for needle in needles:
                    if _contains_word(line, needle):
                        hits.append(
                            ScanHit(
                                surface="markdown",
                                term_found=needle,
                                location=str(path),
                                line=lineno,
                            )
                        )
    hits.sort(key=lambda h: (h.location, h.line, h.term_found))
    return hits


def scan_python(roots: Iterable[Path], terms: list[VocabTerm]) -> list[ScanHit]:
    hits: list[ScanHit] = []
    needles = _collect_all_needles(terms)
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source)
            except (OSError, UnicodeDecodeError, SyntaxError):
                continue
            for node in ast.walk(tree):
                name: Optional[str] = None
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = node.name
                elif isinstance(node, ast.Name):
                    name = node.id
                if name is None:
                    continue
                for needle in needles:
                    if needle in name:
                        hits.append(
                            ScanHit(
                                surface="python",
                                term_found=needle,
                                location=str(path),
                                line=getattr(node, "lineno", 0),
                            )
                        )
    hits.sort(key=lambda h: (h.location, h.line, h.term_found))
    return hits


def scan_marketing(roots: Iterable[Path], terms: list[VocabTerm]) -> list[ScanHit]:
    """Scan marketing copy (.md, .txt, .html). Optional surface — missing
    roots return an empty list."""
    hits: list[ScanHit] = []
    needles = _collect_all_needles(terms)
    exts = (".md", ".txt", ".html")
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(p for p in root.rglob("*") if p.suffix in exts):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for lineno, line in enumerate(lines, start=1):
                for needle in needles:
                    if _contains_word(line, needle):
                        hits.append(
                            ScanHit(
                                surface="marketing",
                                term_found=needle,
                                location=str(path),
                                line=lineno,
                            )
                        )
    hits.sort(key=lambda h: (h.location, h.line, h.term_found))
    return hits


def _collect_all_needles(terms: list[VocabTerm]) -> list[str]:
    """All term surface forms we care to detect (canonical + aliases)."""
    seen: set[str] = set()
    for t in terms:
        seen.update(_all_known_surfaces(t))
    # longer needles first so substrings don't shadow longer matches
    return sorted(seen, key=lambda s: (-len(s), s))


def _contains_word(line: str, needle: str) -> bool:
    # Case-sensitive word-ish match: needle bounded by non-word chars.
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])" + re.escape(needle) + r"(?![A-Za-z0-9_])"
    )
    return bool(pattern.search(line))


# ---------------------------------------------------------------------------
# Drift derivation (REQ-3)
# ---------------------------------------------------------------------------


def derive_drift_events(
    hits: list[ScanHit],
    terms: list[VocabTerm],
) -> list[VocabDriftEvent]:
    banned_map: dict[str, VocabTerm] = {}
    canonical_stems: dict[str, VocabTerm] = {}
    known_ok: set[str] = set()
    for t in terms:
        for b in t.banned_aliases:
            banned_map[b] = t
        canonical_stems[_stem(t.canonical_form)] = t
        known_ok.add(t.canonical_form)
        known_ok.update(t.allowed_aliases)

    events: list[VocabDriftEvent] = []
    seen: set[tuple[str, str, str]] = set()
    for hit in hits:
        term_obj: Optional[VocabTerm] = None
        severity: Optional[str] = None
        if hit.term_found in banned_map:
            term_obj = banned_map[hit.term_found]
            severity = "banned"
        elif hit.term_found not in known_ok:
            stem = _stem(hit.term_found)
            if stem in canonical_stems:
                term_obj = canonical_stems[stem]
                severity = "uncatalogued"
        if term_obj is None or severity is None:
            continue
        key = (term_obj.term, hit.surface, hit.location)
        if key in seen:  # first observation only (REQ-3)
            continue
        seen.add(key)
        events.append(
            VocabDriftEvent(
                term=term_obj.term,
                surface=hit.surface,
                location=hit.location,
                suggested_canonical=term_obj.canonical_form,
                severity=severity,
            )
        )
    events.sort(key=lambda e: (e.term, e.surface, e.location))
    return events


# ---------------------------------------------------------------------------
# Acceptance gate (REQ-4)
# ---------------------------------------------------------------------------


class VocabAcceptanceStore:
    """Thread-safe registry of PS acceptances + open drift events.

    Extension of ``runtime/claims/store.py`` per design REQ-4 (the
    acceptance gate is colocated with the rest of the claim-honesty
    cluster's stores).
    """

    def __init__(self) -> None:
        self._open: dict[tuple[str, str, str], VocabDriftEvent] = {}
        self._acceptances: dict[str, VocabAcceptance] = {}
        self._lock = threading.Lock()

    def record_events(self, events: Iterable[VocabDriftEvent]) -> None:
        with self._lock:
            for ev in events:
                key = (ev.term, ev.surface, ev.location)
                self._open.setdefault(key, ev)

    def accept(
        self,
        term: str,
        canonical_form_new: str,
        accepted_by: str,
        accepted_at: Optional[datetime] = None,
    ) -> VocabAcceptance:
        when = accepted_at or datetime.now(timezone.utc)
        row = VocabAcceptance(
            term=term,
            canonical_form_new=canonical_form_new,
            accepted_by=accepted_by,
            accepted_at=when,
        )
        with self._lock:
            self._acceptances[term] = row
        return row

    def close(self, term: str, surface: str, location: str) -> None:
        key = (term, surface, location)
        with self._lock:
            if term not in self._acceptances:
                raise MissingAcceptanceError(
                    f"cannot close drift for {term!r}: no VocabAcceptance row"
                )
            self._open.pop(key, None)

    def list_open_drift(self) -> list[VocabDriftEvent]:
        with self._lock:
            return sorted(
                self._open.values(),
                key=lambda e: (e.term, e.surface, e.location),
            )


# Module-level default store.
acceptance_store = VocabAcceptanceStore()
