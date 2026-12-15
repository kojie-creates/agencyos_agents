"""
Pre-Dispatch EVF Gate — predicate evaluators (WQ-UNI-295.2 §2).

One pure function per predicate kind. No side effects, no ledger access,
no audit emission. Each evaluator returns ``None`` for pass or a
:class:`Violation` for fail. The :data:`EVALUATORS` dispatch table plus
the module-load assertion at the bottom of this file enforce the closed
enum declared in :data:`runtime.dispatch.ledger.schema.ALLOWED_PREDICATE_KINDS`.

Design references:
  §2.2 per-kind semantics
  §2.3 G7 short-circuit (R9)
  §2.4 G5 firewall-definition exception (R6) and G4 pragma-bridge waiver
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from src.protocols.runtime.dispatch.gate.brief import Brief
from src.protocols.runtime.dispatch.gate.rejection import Violation
from src.protocols.runtime.dispatch.ledger.schema import ALLOWED_PREDICATE_KINDS


_EVIDENCE_MAX = 200


def _excerpt(text: str, start: int, end: int) -> str:
    lo = max(0, start - 40)
    hi = min(len(text), end + 40)
    snippet = text[lo:hi]
    return snippet[:_EVIDENCE_MAX]


def _heading_regex(section: str) -> re.Pattern:
    # Match a markdown heading line whose text (case-insensitive, trimmed)
    # contains the declared section label. Accept ATX headings (#, ##, ...)
    # and optional leading §-prefix / numbering punctuation.
    label = re.escape(section.strip())
    return re.compile(
        rf"(?im)^[ \t]*(?:#+[ \t]*)?(?:§[ \t]*)?[0-9\. \t]*{label}[ \t]*.*$",
        re.MULTILINE,
    )


def _find_section_span(markdown_text: str, section: str):
    """Return ``(heading_start, heading_end, body_end)`` for the first
    occurrence of the section heading, or ``None`` if absent."""
    pattern = _heading_regex(section)
    match = pattern.search(markdown_text)
    if not match:
        return None
    heading_start = match.start()
    heading_end = match.end()
    # Body runs until the next markdown heading or EOF.
    next_heading = re.search(r"(?m)^\s*#+\s", markdown_text[heading_end:])
    if next_heading:
        body_end = heading_end + next_heading.start()
    else:
        body_end = len(markdown_text)
    return heading_start, heading_end, body_end


def evaluate_must_contain_section(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """Assert the markdown body contains the declared section heading(s).

    ``args["sections"]`` (list) — all must be present. ``args["section"]``
    (scalar) — single heading. ``args["non_empty"] = True`` — body between
    heading and next heading must contain at least one non-whitespace line.
    """
    sections = args.get("sections")
    if sections is None:
        scalar = args.get("section")
        sections = [scalar] if scalar is not None else []

    non_empty = bool(args.get("non_empty", False))

    missing: List[str] = []
    empty: List[str] = []
    for section in sections:
        span = _find_section_span(brief.markdown_text, section)
        if span is None:
            missing.append(section)
            continue
        if non_empty:
            _, heading_end, body_end = span
            body = brief.markdown_text[heading_end:body_end]
            has_content = any(line.strip() for line in body.splitlines())
            if not has_content:
                empty.append(section)

    if missing or empty:
        parts = []
        if missing:
            parts.append(f"missing section(s): {missing}")
        if empty:
            parts.append(f"empty section(s): {empty}")
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_contain_section",
            violation_class="section_missing_or_empty",
            violation_detail="; ".join(parts),
            evidence_excerpt=None,
            violation_location="markdown_text",
        )
    return None


def evaluate_must_contain_field(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """Assert ``structured_fields`` contains every declared key with a
    non-empty value. ``None``, ``""``, ``[]``, ``{}`` are rejected."""
    fields = args.get("fields", [])
    missing: List[str] = []
    empty: List[str] = []
    for key in fields:
        if key not in brief.structured_fields:
            missing.append(key)
            continue
        value = brief.structured_fields[key]
        if value is None or value == "" or value == [] or value == {}:
            empty.append(key)
    if missing or empty:
        parts = []
        if missing:
            parts.append(f"missing field(s): {missing}")
        if empty:
            parts.append(f"empty field(s): {empty}")
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_contain_field",
            violation_class="attestation_field_absent",
            violation_detail="; ".join(parts),
            evidence_excerpt=None,
            violation_location="structured_fields",
        )
    return None


def evaluate_must_not_contain_term(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """Case-insensitive substring scan against the brief body.

    Applies the R6 firewall-definition carve-out:
      ``structured_fields["firewall_definition_artifact"] = True`` and
      ``brief.authored_by_role == "product_steward"`` → no enumeration
      rejection. Non-PS authors get no exception even when the flag is
      set (attack-resistance rationale — §2.4).
    """
    terms = args.get("terms_case_insensitive", [])

    # R6 — firewall-definition carve-out; PS-author-only.
    flag = bool(brief.structured_fields.get("firewall_definition_artifact", False))
    if flag and brief.authored_by_role == "product_steward":
        return None

    lowered = brief.markdown_text.lower()
    hits: List[tuple] = []
    for term in terms:
        needle = term.lower()
        idx = lowered.find(needle)
        if idx != -1:
            hits.append((term, idx))

    if hits:
        first_term, first_idx = hits[0]
        excerpt = _excerpt(brief.markdown_text, first_idx, first_idx + len(first_term))
        detail_terms = [t for t, _ in hits]
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_not_contain_term",
            violation_class="firewall_violation",
            violation_detail=f"banned term(s) found in markdown_text: {detail_terms}",
            evidence_excerpt=excerpt,
            violation_location=f"markdown_text:char_offset={first_idx}",
        )
    return None


def evaluate_must_equal_numeric(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """Exact-equality coverage-threshold predicate with pragma-bridge waiver.

    ``args["field"]`` names the structured-fields key. ``args["value"]``
    is the required value. ``structured_fields["pragma_bridge"] = True``
    opens the waiver path and requires non-empty ``pragma_evidence`` —
    a list of ``{path, line, justification}`` dicts.
    """
    field_name = args["field"]
    expected = args["value"]
    actual = brief.structured_fields.get(field_name)

    if actual == expected:
        return None

    # Waiver branch (G4 pragma-bridge).
    pragma_bridge = bool(brief.structured_fields.get("pragma_bridge", False))
    if pragma_bridge:
        evidence = brief.structured_fields.get("pragma_evidence")
        if not isinstance(evidence, list) or len(evidence) == 0:
            return Violation(
                invariant_id=invariant_id,
                predicate_kind="must_equal_numeric",
                violation_class="coverage_below_floor",
                violation_detail=(
                    "pragma_bridge=true but pragma_evidence is empty or "
                    "missing; waiver requires non-empty list of "
                    "{path, line, justification}"
                ),
                evidence_excerpt=None,
                violation_location=f"structured_fields.{field_name}",
            )
        for item in evidence:
            if not isinstance(item, dict):
                return Violation(
                    invariant_id=invariant_id,
                    predicate_kind="must_equal_numeric",
                    violation_class="coverage_below_floor",
                    violation_detail=(
                        f"pragma_evidence entries must be dicts with path, "
                        f"line, justification; got {type(item).__name__}"
                    ),
                    evidence_excerpt=None,
                    violation_location="structured_fields.pragma_evidence",
                )
            for required_key in ("path", "line", "justification"):
                if required_key not in item:
                    return Violation(
                        invariant_id=invariant_id,
                        predicate_kind="must_equal_numeric",
                        violation_class="coverage_below_floor",
                        violation_detail=(
                            f"pragma_evidence entry missing required key "
                            f"{required_key!r}"
                        ),
                        evidence_excerpt=None,
                        violation_location="structured_fields.pragma_evidence",
                    )
        # Waiver accepted.
        return None

    return Violation(
        invariant_id=invariant_id,
        predicate_kind="must_equal_numeric",
        violation_class="coverage_below_floor",
        violation_detail=(
            f"{field_name}={actual!r} does not equal expected {expected!r} "
            f"and no pragma_bridge waiver is present"
        ),
        evidence_excerpt=None,
        violation_location=f"structured_fields.{field_name}",
    )


def evaluate_must_enumerate(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """Assert a structured list is present with minimum length and
    element-shape match. Seeded for closed-enum completeness (not used
    by G1..G7 today)."""
    field_name = args["field"]
    min_count = int(args.get("min_count", 1))
    required_keys = args.get("each_item_requires", [])

    value = brief.structured_fields.get(field_name)
    if not isinstance(value, list):
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_enumerate",
            violation_class="enumeration_absent",
            violation_detail=(
                f"field {field_name!r} must be a list; got "
                f"{type(value).__name__}"
            ),
            evidence_excerpt=None,
            violation_location=f"structured_fields.{field_name}",
        )
    if len(value) < min_count:
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_enumerate",
            violation_class="enumeration_absent",
            violation_detail=(
                f"field {field_name!r} has {len(value)} entries; "
                f"requires at least {min_count}"
            ),
            evidence_excerpt=None,
            violation_location=f"structured_fields.{field_name}",
        )
    for idx, item in enumerate(value):
        if not isinstance(item, dict):
            return Violation(
                invariant_id=invariant_id,
                predicate_kind="must_enumerate",
                violation_class="enumeration_shape_mismatch",
                violation_detail=(
                    f"entry {idx} of {field_name!r} must be a dict; got "
                    f"{type(item).__name__}"
                ),
                evidence_excerpt=None,
                violation_location=f"structured_fields.{field_name}[{idx}]",
            )
        for key in required_keys:
            if key not in item:
                return Violation(
                    invariant_id=invariant_id,
                    predicate_kind="must_enumerate",
                    violation_class="enumeration_shape_mismatch",
                    violation_detail=(
                        f"entry {idx} of {field_name!r} missing required "
                        f"key {key!r}"
                    ),
                    evidence_excerpt=None,
                    violation_location=f"structured_fields.{field_name}[{idx}]",
                )
    return None


# -- G7 extension: anchor / single-block / item-shape / blacklist ----------


def evaluate_g7(
    brief: Brief, args: Dict[str, Any], invariant_id: str
) -> Optional[Violation]:
    """G7 composite evaluator (§2.3) with R9 check-1 short-circuit.

    Routed through the ``must_contain_section`` kind at the evaluator
    table so closed-enum invariants are preserved; extra arms below.
    """
    section = args["section"]
    span = _find_section_span(brief.markdown_text, section)
    if span is None:
        # R9 — vacuous short-circuit.
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_contain_section",
            violation_class="dispatch_incompleteness",
            violation_detail=(
                f"authoritative-inputs section {section!r} not found; "
                f"short-circuit — downstream checks skipped"
            ),
            evidence_excerpt=None,
            violation_location="markdown_text",
        )

    heading_start, heading_end, body_end = span
    block_text = brief.markdown_text[heading_end:body_end]

    details: List[str] = []

    # Check 2 — anchor-label case-fold match.
    anchor_label = args.get("anchor_label")
    if anchor_label is not None:
        heading_line = brief.markdown_text[heading_start:heading_end].strip()
        normalized = re.sub(r"^[#\s§0-9\.]+", "", heading_line).strip().lower()
        if anchor_label.lower() not in normalized:
            details.append(
                f"anchor-label mismatch: heading normalized to "
                f"{normalized!r}, expected to contain {anchor_label.lower()!r}"
            )

    # Check 3 — single delimited block (one heading with this label only).
    single_block = bool(args.get("single_delimited_block", False))
    if single_block:
        all_spans = list(_heading_regex(section).finditer(brief.markdown_text))
        if len(all_spans) > 1:
            details.append(
                f"single_delimited_block violated: {len(all_spans)} "
                f"headings match {section!r}"
            )

    # Check 4 — each item requires path + purpose.
    required_keys = args.get("each_item_requires")
    if required_keys:
        shape_ok = _g7_check_item_shape(block_text, required_keys)
        if not shape_ok:
            details.append(
                f"items in block do not all carry required keys "
                f"{list(required_keys)} — expected pipe-table row or "
                f"labeled list form"
            )

    # Check 5 — blacklist terms within block.
    blacklist = args.get("blacklist_terms_case_insensitive", [])
    hits: List[str] = []
    lowered_block = block_text.lower()
    for term in blacklist:
        if term.lower() in lowered_block:
            hits.append(term)
    if hits:
        details.append(f"blacklist term(s) found in block: {hits}")

    if details:
        return Violation(
            invariant_id=invariant_id,
            predicate_kind="must_contain_section",
            violation_class="dispatch_incompleteness",
            violation_detail="; ".join(details),
            evidence_excerpt=block_text[:_EVIDENCE_MAX] if block_text else None,
            violation_location="markdown_text",
        )
    return None


def _g7_check_item_shape(block_text: str, required_keys) -> bool:
    """Accept pipe-table (``| path | purpose |``) OR labeled-list form.
    Returns True iff at least one item exists and all items carry the
    required keys. ``required_keys`` is a sequence (e.g. ``["path",
    "purpose"]``)."""
    # Pipe-table detection — strip header + separator rows and demand data rows.
    lines = [ln.strip() for ln in block_text.splitlines() if ln.strip()]
    table_rows = [ln for ln in lines if ln.startswith("|") and ln.endswith("|")]
    if table_rows and len(table_rows) >= 3:
        header_cells = [c.strip().lower() for c in table_rows[0].strip("|").split("|")]
        for key in required_keys:
            if key.lower() not in header_cells:
                break
        else:
            data_rows = table_rows[2:]
            for row in data_rows:
                cells = [c.strip() for c in row.strip("|").split("|")]
                if len(cells) < len(header_cells):
                    return False
                for key in required_keys:
                    idx = header_cells.index(key.lower())
                    if not cells[idx]:
                        return False
            return True

    # Labeled-list form — each bullet must name each required key.
    bullets = [ln for ln in lines if ln.startswith(("-", "*", "+"))]
    if not bullets:
        return False
    for bullet in bullets:
        lowered = bullet.lower()
        for key in required_keys:
            if key.lower() not in lowered:
                return False
    return True


# --------------------------------------------------------------------------
# Dispatch table and closed-enum assertion
# --------------------------------------------------------------------------

EVALUATORS: Dict[
    str, Callable[[Brief, Dict[str, Any], str], Optional[Violation]]
] = {
    "must_contain_section": evaluate_must_contain_section,
    "must_contain_field": evaluate_must_contain_field,
    "must_not_contain_term": evaluate_must_not_contain_term,
    "must_equal_numeric": evaluate_must_equal_numeric,
    "must_enumerate": evaluate_must_enumerate,
}


# Module-load closed-enum assertion (§2.5). Extension requires a separate
# ticket + schema bump.
assert set(EVALUATORS.keys()) == set(ALLOWED_PREDICATE_KINDS), (
    f"EVALUATORS dispatch table {sorted(EVALUATORS.keys())!r} does not "
    f"match schema.ALLOWED_PREDICATE_KINDS "
    f"{sorted(ALLOWED_PREDICATE_KINDS)!r}; closed-enum invariant violated"
)
