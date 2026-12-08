"""Handoff evidence schema map and validator (WQ-UNI-3443).

Per-transition required-keys + framework-selected regex for
`test_summary_line`. Validated inside `TicketingClient.record_handoff`
before the row is inserted into the `handoffs` table.

See `team/handoffs/WQ-UNI-3443_architect_design.md` for the authoritative
contract. The schemas are intentionally plain dicts (no jsonschema
runtime dependency): the validator walks the map and applies
`re.search` for any pattern-bearing field.
"""
from __future__ import annotations

import re
from typing import Any


# ---------------------------------------------------------------------------
# Framework -> regex pattern map (§4 architect design)
# ---------------------------------------------------------------------------

# `vitest` and `pytest` patterns use `re.search` (not fullmatch) per §4.
# `other` skips regex entirely and only enforces non-empty string >= 8 chars.
TEST_SUMMARY_PATTERNS: dict[str, str | None] = {
    "vitest": r"Test Files\s+\d+\s+passed|Tests\s+\d+\s+passed",
    "pytest": r"=+\s+\d+\s+passed",
    "other": None,
}


# ---------------------------------------------------------------------------
# Per-transition schema map (§3 architect design)
# ---------------------------------------------------------------------------

EVIDENCE_SCHEMAS: dict[tuple[str, str], dict[str, Any]] = {
    ("product_steward", "architect"): {
        "name": "ps_to_architect",
        "required": ["handoff_doc", "routing_summary", "target_files", "tool_uses"],
    },
    ("architect", "engineering"): {
        "name": "architect_to_engineering",
        "required": ["design_doc", "reqs", "parallel_groups", "tool_uses"],
    },
    ("engineering", "qa_tester"): {
        "name": "engineering_to_qa_tester",
        "required": [
            "engineering_report",
            "files_created",
            "files_modified",
            "test_summary_line",
            "tsc_status",
            "req_coverage",
            "tool_uses",
            "test_framework",
            "files_touched",
            "tests_run",
            "qa_gate_result",
            "verify_artifacts_result",
            "worktree_path",
        ],
    },
    ("qa_tester", "runtime_truth_keeper"): {
        "name": "qa_to_truth_keeper",
        "required": ["qa_report", "qa_verdict", "test_replay", "tsc_status", "tool_uses"],
    },
    ("runtime_truth_keeper", "product_steward"): {
        "name": "truth_keeper_to_ps",
        "required": [
            "truth_report",
            "truth_verdict",
            "file_existence_checks",
            "evidence_replay",
            "tool_uses",
        ],
    },
    ("product_steward", "closed"): {
        "name": "product_steward_to_closed",
        "required": [
            "closure_report",
            "closure_verdict",
            "closure_state_target",
            "closure_gate_result",
            "report_contradictions_result",
            "tool_uses",
        ],
    },
}

# per §3 architect design.
class EvidenceValidationError(Exception):
    """Raised when a record_handoff evidence packet fails schema validation.

    Concrete subclass declared in `tools.ticketing.client` (which extends
    `TicketingError`). This base lives here so the schema module remains
    importable without circular import. The client-side subclass shadows
    this for instance-checks against `TicketingError`.
    """

    def __init__(
        self,
        message: str,
        *,
        wq_id: str = "",
        from_stage: str | None = None,
        to_stage: str = "",
        schema_name: str = "<unknown>",
        missing_keys: list[str] | None = None,
        regex_field: str | None = None,
    ):
        super().__init__(message)
        self.wq_id = wq_id
        self.from_stage = from_stage
        self.to_stage = to_stage
        self.schema_name = schema_name
        self.missing_keys = missing_keys or []
        self.regex_field = regex_field


def _format_message(
    wq_id: str,
    from_stage: str | None,
    to_stage: str,
    schema_name: str,
    missing_keys: list[str] | None,
    regex_field: str | None,
    extra: str = "",
) -> str:
    msg = (
        f"{wq_id} evidence rejected for transition {from_stage}->{to_stage} "
        f"(schema={schema_name}): missing_keys={missing_keys or []} "
        f"regex_field={regex_field}"
    )
    if extra:
        msg += f" :: {extra}"
    return msg


def validate_evidence(
    wq_id: str,
    from_stage: str | None,
    to_stage: str,
    packet: dict[str, Any],
    *,
    exc_cls: type[EvidenceValidationError] | None = None,
) -> None:
    """Validate a handoff evidence packet against the schema map.

    Raises `exc_cls` (or `EvidenceValidationError` if None) per §5/§7.
    Default-branch policy: unknown transition raises (strict mode, §7).
    """
    err = exc_cls or EvidenceValidationError

    schema = EVIDENCE_SCHEMAS.get((from_stage or "", to_stage))
    if schema is None:
        raise err(
            _format_message(
                wq_id,
                from_stage,
                to_stage,
                "<unknown>",
                None,
                None,
                extra="no schema defined for transition",
            ),
            wq_id=wq_id,
            from_stage=from_stage,
            to_stage=to_stage,
            schema_name="<unknown>",
        )

    schema_name = schema["name"]
    evidence = packet.get("evidence") if isinstance(packet, dict) else None
    if evidence is None or not isinstance(evidence, dict):
        raise err(
            _format_message(
                wq_id,
                from_stage,
                to_stage,
                schema_name,
                schema["required"],
                None,
                extra="packet missing 'evidence' dict",
            ),
            wq_id=wq_id,
            from_stage=from_stage,
            to_stage=to_stage,
            schema_name=schema_name,
            missing_keys=list(schema["required"]),
        )

    missing: list[str] = [
        k for k in schema["required"]
        if evidence.get(k) is None
    ]
    if missing:
        raise err(
            _format_message(
                wq_id, from_stage, to_stage, schema_name, missing, None
            ),
            wq_id=wq_id,
            from_stage=from_stage,
            to_stage=to_stage,
            schema_name=schema_name,
            missing_keys=missing,
        )

    # Framework-selected regex for `test_summary_line` (only when required).
    if "test_summary_line" in schema["required"]:
        framework = evidence.get("test_framework", "vitest")
        if framework not in TEST_SUMMARY_PATTERNS:
            raise err(
                _format_message(
                    wq_id,
                    from_stage,
                    to_stage,
                    schema_name,
                    None,
                    "test_framework",
                    extra=f"unsupported test_framework={framework!r}",
                ),
                wq_id=wq_id,
                from_stage=from_stage,
                to_stage=to_stage,
                schema_name=schema_name,
                regex_field="test_framework",
            )
        pattern = TEST_SUMMARY_PATTERNS[framework]
        summary = evidence["test_summary_line"]
        if pattern is None:
            # "other" -- non-empty string of length >= 8
            if not isinstance(summary, str) or len(summary) < 8:
                raise err(
                    _format_message(
                        wq_id,
                        from_stage,
                        to_stage,
                        schema_name,
                        None,
                        "test_summary_line",
                        extra="other-framework summary must be >= 8 chars",
                    ),
                    wq_id=wq_id,
                    from_stage=from_stage,
                    to_stage=to_stage,
                    schema_name=schema_name,
                    regex_field="test_summary_line",
                )
        else:
            if not isinstance(summary, str) or not re.search(pattern, summary):
                raise err(
                    _format_message(
                        wq_id,
                        from_stage,
                        to_stage,
                        schema_name,
                        None,
                        "test_summary_line",
                        extra=(
                            f"summary {summary!r} did not match pattern "
                            f"{pattern!r} for framework={framework!r}"
                        ),
                    ),
                    wq_id=wq_id,
                    from_stage=from_stage,
                    to_stage=to_stage,
                    schema_name=schema_name,
                    regex_field="test_summary_line",
                )
