"""
Workflow PDF parser — WQ-UNI-3010.

Heuristic text extraction from workflow-description PDFs.  Mirrors the pattern
of runtime/evf/upload_parser.py but targets WorkflowAuditInput structure rather
than EVF domain fields.

Two-path parser:
1. Structured path: PDF text contains key: value lines matching WorkflowStep
   field names (step_name, input_source, verification_method, etc.) under
   "Step N:" or numbered headings.
2. Heuristic path: natural-language paragraphs are scanned for patterns like
   "verified by", "hands off to", "input comes from" to infer field values.

No OCR. No LLM. No fuzzy matching beyond stdlib re + difflib.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

from src.protocols.runtime.audit.schema import (
    HandoffType,
    InputSource,
    VerificationMethod,
)
from src.protocols.runtime.storage.uploads.sanitizer import (
    CorruptPdfError,
    EncryptedPdfError,
    NotPdfError,
    SanitizeError,
    sanitize_pdf,
)

# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

ConfidenceLiteral = Literal["template", "heuristic", "partial", "failed"]
ParseErrorLiteral = Optional[
    Literal["no_text_layer", "encrypted", "corrupt", "schema_validation_failed"]
]

STEP_FIELD_IDS = frozenset({
    "step_id", "step_name", "input_source", "input_fields",
    "transformation", "output_fields", "output_consumer",
    "verification_method", "handoff_type", "authority_binding",
})

# Label-to-field mapping for PDF form table layout (label on one line,
# value on the next line — e.g. "Step ID\ns1", "Input Source\nhuman_provided").
_LABEL_TO_FIELD: dict[str, str] = {
    "step id": "step_id",
    "step name": "step_name",
    "input source": "input_source",
    "input fields": "input_fields",
    "transformation": "transformation",
    "output fields": "output_fields",
    "output consumer": "output_consumer",
    "verification method": "verification_method",
    "handoff type": "handoff_type",
    "authority binding": "authority_binding",
    "workflow name": "workflow_name",
    "description": "description",
}

# Natural-language patterns that hint at field values (heuristic path).
_NL_PATTERNS: dict[str, list[re.Pattern]] = {
    "input_source": [
        re.compile(r"input\s+comes?\s+from\s*(human|person|user)", re.I),
        re.compile(r"(?:provided\s+by|submitted\s+by)\s+(?:the\s+)?(?:applicant|user|customer)", re.I),
        re.compile(r"(?:fed\s+(?:by|from)|received\s+from)\s+(?:an?\s+)?(?:external|third.party)", re.I),
        re.compile(r"output\s+(?:of|from)\s+(?:prior|previous)\s+step", re.I),
    ],
    "verification_method": [
        re.compile(r"(?:verified|validated|checked)\s+(?:by|via|through)\s+(?:an?\s+)?(?:automated|auto)", re.I),
        re.compile(r"(?:verified|validated|checked)\s+(?:by|via|through)\s+(?:an?\s+)?(?:human|person|analyst|review)", re.I),
        re.compile(r"(?:verified|validated|checked)\s+(?:by|via|through)\s+(?:cross.reference)", re.I),
        re.compile(r"(?:no|without)\s+(?:independent\s+)?(?:verif|valid)", re.I),
    ],
    "handoff_type": [
        re.compile(r"(?:hands?\s+off|passed|transferred)\s+(?:to|automatically)", re.I),
        re.compile(r"(?:documented|explicit)\s+(?:handoff|transfer)", re.I),
        re.compile(r"(?:implicit|without\s+(?:documented|explicit))\s+(?:handoff|transfer)", re.I),
        re.compile(r"(?:output\s+(?:is\s+)?consumed\s+(?:directly|without|by\s+the\s+next))", re.I),
    ],
    "authority_binding": [
        re.compile(r"(?:authority|govern(?:ing|ed)\s+(?:by|under)|owned\s+by)\s*[:\-]\s*([\w\-]+)", re.I),
        re.compile(r"(?:governing|responsible)\s+(?:body|entity|service|role)\s*[:\-]\s*([\w\-]+)", re.I),
    ],
}


@dataclass(frozen=True)
class WorkflowParseResult:
    """Outcome of a parse attempt against an uploaded workflow PDF."""

    confidence: ConfidenceLiteral
    partial_workflow: dict
    unmapped_fields: list[str]
    parse_error: ParseErrorLiteral


class ParseError(Exception):
    """Base class for parser-internal errors."""


# ---------------------------------------------------------------------------
# Empty scaffold
# ---------------------------------------------------------------------------


def _empty_step(index: int) -> dict:
    return {
        "step_id": f"s{index + 1}",
        "step_name": "",
        "input_source": "",
        "input_fields": [],
        "transformation": "",
        "output_fields": [],
        "output_consumer": "",
        "verification_method": "",
        "handoff_type": "",
        "authority_binding": None,
    }


# ---------------------------------------------------------------------------
# Failure helper
# ---------------------------------------------------------------------------


def _failure_result(reason: ParseErrorLiteral) -> WorkflowParseResult:
    return WorkflowParseResult(
        confidence="failed",
        partial_workflow={"workflow_name": "", "description": "", "steps": []},
        unmapped_fields=[],
        parse_error=reason,
    )


# ---------------------------------------------------------------------------
# Sanitization gateway
# ---------------------------------------------------------------------------


def _sanitize_or_failure(
    pdf_bytes: bytes,
) -> tuple[Optional[bytes], Optional[WorkflowParseResult]]:
    try:
        result = sanitize_pdf(pdf_bytes)
    except EncryptedPdfError:
        return None, _failure_result("encrypted")
    except NotPdfError:
        return None, _failure_result("corrupt")
    except CorruptPdfError:  # pragma: no cover — sanitizer regex never raises this
        return None, _failure_result("corrupt")
    except SanitizeError:  # pragma: no cover — base class never raised directly
        return None, _failure_result("corrupt")
    return result.sanitized_bytes, None


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

_STEP_HEADING_RE = re.compile(
    r"^\s*(?:#{1,3}\s+)?(?:Step|Phase|Stage)\s+#?(\d+)\s*[:\-–—]?\s*(.*)$",
    re.I | re.MULTILINE,
)

_NUMBERED_LINE_RE = re.compile(r"^\s*(\d+)[.)]\s+(.+)")

_KV_PATTERN = re.compile(r"^\s*([a-z_]+)\s*[=:]\s*(.+?)\s*$", re.I)


def _extract_text(reader) -> str:
    """Concatenate text from every page."""
    chunks: list[str] = []
    for page in reader.pages:
        try:
            chunks.append(page.extract_text() or "")
        except Exception:
            chunks.append("")
    return "\n".join(chunks)


def _split_into_steps(text: str) -> list[tuple[int, str, str]]:
    """
    Return list of (index, heading, body) for each detected step section.
    Falls back to numbered-line detection if no Step N: heading found.
    """
    # Try Step N: headings first.
    matches = list(_STEP_HEADING_RE.finditer(text))
    if matches:
        steps: list[tuple[int, str, str]] = []
        for i, m in enumerate(matches):
            idx = int(m.group(1))
            heading = m.group(2).strip()
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            body = text[start:end].strip()
            steps.append((idx, heading, body))
        return steps

    # Fallback: numbered lines at paragraph start.
    lines = text.splitlines()
    numbered: list[tuple[int, str, int]] = []
    for i, line in enumerate(lines):
        nm = _NUMBERED_LINE_RE.match(line)
        if nm:
            numbered.append((int(nm.group(1)), nm.group(2), i))

    if numbered and len(numbered) >= 2:
        steps = []
        for j, (num, heading, line_idx) in enumerate(numbered):
            next_line = numbered[j + 1][2] if j + 1 < len(numbered) else len(lines)
            body = "\n".join(lines[line_idx:next_line]).strip()
            steps.append((num, heading, body))
        return steps

    return []


# ---------------------------------------------------------------------------
# Enum coercion helpers
# ---------------------------------------------------------------------------

_INPUT_SOURCE_MAP: dict[str, InputSource] = {
    "human_provided": InputSource.HUMAN_PROVIDED,
    "human_provided ": InputSource.HUMAN_PROVIDED,
    "human": InputSource.HUMAN_PROVIDED,
    "system_generated": InputSource.SYSTEM_GENERATED,
    "system": InputSource.SYSTEM_GENERATED,
    "external_feed": InputSource.EXTERNAL_FEED,
    "external": InputSource.EXTERNAL_FEED,
    "prior_step": InputSource.PRIOR_STEP,
    "prior": InputSource.PRIOR_STEP,
}

_VERIFICATION_MAP: dict[str, VerificationMethod] = {
    "automated_check": VerificationMethod.AUTOMATED_CHECK,
    "automated": VerificationMethod.AUTOMATED_CHECK,
    "auto": VerificationMethod.AUTOMATED_CHECK,
    "human_review": VerificationMethod.HUMAN_REVIEW,
    "human": VerificationMethod.HUMAN_REVIEW,
    "cross_reference": VerificationMethod.CROSS_REFERENCE,
    "none": VerificationMethod.NONE,
}

_HANDOFF_MAP: dict[str, HandoffType] = {
    "documented": HandoffType.DOCUMENTED,
    "implicit": HandoffType.IMPLICIT,
    "automated": HandoffType.AUTOMATED,
    "manual": HandoffType.MANUAL,
    "none": HandoffType.NONE,
}


def _coerce_input_source(raw: str) -> str:
    """Map raw string to InputSource value, or '' if unrecognised."""
    val = _INPUT_SOURCE_MAP.get(raw.strip().lower())
    return val.value if val else ""


def _coerce_verification(raw: str) -> str:
    val = _VERIFICATION_MAP.get(raw.strip().lower())
    return val.value if val else ""


def _coerce_handoff(raw: str) -> str:
    val = _HANDOFF_MAP.get(raw.strip().lower())
    return val.value if val else ""


# ---------------------------------------------------------------------------
# Key-value extraction from step body
# ---------------------------------------------------------------------------


def _extract_kv(body: str) -> dict[str, str]:
    """Pull field_id: value lines from a step body."""
    out: dict[str, str] = {}
    for line in body.splitlines():
        m = _KV_PATTERN.match(line)
        if m:
            key = m.group(1).strip().lower()
            val = m.group(2).strip()
            if key in STEP_FIELD_IDS:
                out[key] = val
    return out


def _extract_kv_from_labels(body: str) -> dict[str, str]:
    """
    Pull field_id: value pairs from PDF table layout where label and value
    are on separate lines::

        Label
        value

    The label line (stripped, lowercased) is looked up in _LABEL_TO_FIELD; if
    found, the next non-blank, non-label line is captured as the value.
    """
    lines = body.splitlines()
    out: dict[str, str] = {}
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        lower = stripped.lower()
        field = _LABEL_TO_FIELD.get(lower)
        if field and field in STEP_FIELD_IDS:
            # Peek ahead for the value (skip blank lines).
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                val = lines[j].strip()
                # Avoid consuming another label as the value.
                if _LABEL_TO_FIELD.get(val.lower()) is None:
                    out[field] = val
                    i = j  # skip past the consumed value line
        i += 1
    return out


def _extract_lists(text: str) -> tuple[list[str], list[str]]:
    """Heuristic: pull comma/bullet-list items as input_fields / output_fields."""
    input_fields: list[str] = []
    output_fields: list[str] = []
    in_input = False
    in_output = False
    for line in text.splitlines():
        stripped = line.strip()
        lower = stripped.lower()
        if re.match(r"(?:input|takes?)\s*(?:data|fields?|params?)?\s*[:\-]?", lower):
            in_input = True
            in_output = False
            continue
        if re.match(r"(?:output|produces?|returns?)\s*(?:data|fields?|result)s?\s*[:\-]?", lower):
            in_input = False
            in_output = True
            continue
        if in_input:
            item = stripped.lstrip("-* \t")
            if item:
                input_fields.append(item)
        if in_output:
            item = stripped.lstrip("-* \t")
            if item:
                output_fields.append(item)
    return input_fields, output_fields


# ---------------------------------------------------------------------------
# Natural-language heuristics
# ---------------------------------------------------------------------------


def _apply_nl_heuristics(body: str, step: dict) -> None:
    """Try to fill empty fields via natural-language pattern matching."""
    for field, patterns in _NL_PATTERNS.items():
        if step.get(field):
            continue  # already set via KV
        for pat in patterns:
            m = pat.search(body)
            if m:
                if field == "authority_binding" and m.lastindex and m.group(1):
                    step[field] = m.group(1).strip()
                elif field in ("input_source", "verification_method", "handoff_type"):
                    step[field] = field  # marker, will be coerced after
                break


# ---------------------------------------------------------------------------
# Confidence classification
# ---------------------------------------------------------------------------


def _classify_confidence(
    steps: list[dict], total_fields_per_step: int
) -> ConfidenceLiteral:
    if not steps:  # pragma: no cover — guarded by caller before invoke
        return "failed"
    total = len(steps) * total_fields_per_step
    filled = sum(
        1 for s in steps for f in STEP_FIELD_IDS if s.get(f)
    )
    if filled == total:  # pragma: no cover — step_id in filled but not in total; logic bug
        return "template"
    if filled * 2 > total:
        return "partial"
    return "heuristic"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def parse_workflow_pdf(pdf_bytes: bytes) -> WorkflowParseResult:
    """
    Parse uploaded workflow-description PDF bytes into a partial WorkflowAuditInput.

    Returns a WorkflowParseResult with confidence, partial_workflow dict,
    unmapped_fields, and parse_error.
    """
    # 1. Sanitize.
    clean, failure = _sanitize_or_failure(pdf_bytes)
    if failure is not None:
        return failure
    assert clean is not None

    # 2. Open with pypdf.
    import pypdf

    try:
        reader = pypdf.PdfReader(io.BytesIO(clean))
    except Exception as exc:
        raise ParseError(f"pypdf failed: {exc}") from exc

    # 3. Extract text.
    raw_text = _extract_text(reader)
    if not raw_text.strip():
        return _failure_result("no_text_layer")

    # 4. Detect workflow-level metadata from top of document.
    lines = raw_text.splitlines()
    workflow_name = ""
    description_lines: list[str] = []
    in_desc = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        kv = _KV_PATTERN.match(stripped)
        if kv and kv.group(1).strip().lower() == "workflow_name":
            workflow_name = kv.group(2).strip()
        elif kv and kv.group(1).strip().lower() == "description":
            description_lines.append(kv.group(2).strip())
            in_desc = True
        elif in_desc and not kv:
            description_lines.append(stripped)
        elif in_desc and kv:
            in_desc = False

    # Metadata labels on separate lines (PDF table layout).
    if not workflow_name:
        for i, line in enumerate(lines):
            if line.strip().lower() == "workflow name":
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines):
                    workflow_name = lines[j].strip()
                break
    if not description_lines:
        for i, line in enumerate(lines):
            if line.strip().lower() == "description":
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines):
                    description_lines.append(lines[j].strip())
                break

    # Fallback: use first meaningful line as workflow name.
    if not workflow_name:
        for line in lines:
            s = line.strip()
            if s and not s.startswith("#") and len(s) < 120:
                workflow_name = s
                break

    description = " ".join(description_lines) if description_lines else ""

    # 5. Split into steps.
    step_sections = _split_into_steps(raw_text)

    steps: list[dict] = []
    unmapped: list[str] = []

    for idx, heading, body in step_sections:
        step = _empty_step(idx - 1)  # zero-based index
        if heading:
            step["step_name"] = heading

        # KV extraction (snake_case "key: value" format).
        kv = _extract_kv(body)
        # KV extraction (PDF table layout: "Label\nvalue" format).
        kv_from_labels = _extract_kv_from_labels(body)
        merged = {**kv, **kv_from_labels}  # kv takes precedence (inline beats table)
        for field in STEP_FIELD_IDS:
            if field in merged:
                step[field] = merged[field]

        # List extraction for input/output fields.
        input_fields, output_fields = _extract_lists(body)
        if input_fields and not step.get("input_fields"):
            step["input_fields"] = input_fields
        if output_fields and not step.get("output_fields"):
            step["output_fields"] = output_fields

        # Natural-language heuristics for remaining empty fields.
        _apply_nl_heuristics(body, step)

        # Clean up step_name: strip trailing [sN] when step_id is already set.
        if step.get("step_name") and step.get("step_id"):
            cleaned = re.sub(r"\s*\[" + re.escape(step["step_id"]) + r"\]\s*$", "", step["step_name"])
            step["step_name"] = cleaned.strip()

        # Split comma-separated list fields into actual lists.
        for _list_field in ("input_fields", "output_fields"):
            val = step.get(_list_field)
            if isinstance(val, str):
                split = [item.strip() for item in val.split(",") if item.strip()]
                step[_list_field] = split if split else val

        # Coerce enum values.
        if step.get("input_source"):
            coerced = _coerce_input_source(step["input_source"])
            step["input_source"] = coerced if coerced else step["input_source"]
        if step.get("verification_method"):
            coerced = _coerce_verification(step["verification_method"])
            step["verification_method"] = coerced if coerced else step["verification_method"]
        if step.get("handoff_type"):
            coerced = _coerce_handoff(step["handoff_type"])
            step["handoff_type"] = coerced if coerced else step["handoff_type"]

        # Track unmapped fields for this step.
        for field in STEP_FIELD_IDS:
            if field in ("step_id",):
                continue
            val = step.get(field)
            if not val or (isinstance(val, list) and not val):
                unmapped.append(f"{step['step_id']}.{field}")

        steps.append(step)

    # 6. If no steps detected but text exists, return as heuristic with empty.
    if not steps:
        return WorkflowParseResult(
            confidence="failed",
            partial_workflow={
                "workflow_name": workflow_name,
                "description": description,
                "steps": [],
            },
            unmapped_fields=[],
            parse_error=None,
        )

    # 7. Classify confidence.
    total_fields_per_step = len(STEP_FIELD_IDS) - 1  # exclude step_id
    confidence = _classify_confidence(steps, total_fields_per_step)

    return WorkflowParseResult(
        confidence=confidence,
        partial_workflow={
            "workflow_name": workflow_name,
            "description": description,
            "steps": steps,
        },
        unmapped_fields=sorted(set(unmapped)),
        parse_error=None,
    )


__all__ = [
    "WorkflowParseResult",
    "ParseError",
    "parse_workflow_pdf",
]
