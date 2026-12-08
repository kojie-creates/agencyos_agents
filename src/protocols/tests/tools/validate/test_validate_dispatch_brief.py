from __future__ import annotations

from pathlib import Path

from tools.validate.validate_dispatch_brief import read_brief_text, validate_text


GOOD = """
ticket: WQ-UNI-3278
execution_mode: full
current_ticket_only: true
no_child_tickets_without_ps_approval: true
split_allowed: false
stop_condition: closure_or_blocker_only
required_path: Product Steward -> Architect -> Engineering -> QA Tester -> Runtime Truth Keeper -> Product Steward -> closed
Engineering must implement feasible in-scope work under this WQ ticket.
QA Tester is required before closure.
Runtime Truth Keeper is required before closure.
Known limitations are recorded in the current ticket closure.
"""


def test_validate_dispatch_brief_accepts_full_lifecycle_current_ticket() -> None:
    result = validate_text(GOOD, expected_ticket="WQ-UNI-3278")

    assert result.ok
    assert result.issues == []


def test_validate_dispatch_brief_rejects_sprawl_language_without_approval() -> None:
    result = validate_text(GOOD + "\nOpen three follow-up tickets for deferred work.\n")

    assert not result.ok
    assert any("ticket sprawl" in issue for issue in result.issues)


def test_validate_dispatch_brief_allows_sprawl_only_with_split_approval() -> None:
    text = GOOD + """
split_approval: team/handoffs/WQ-UNI-3278_split_approval.md
Open one follow-up ticket because Product Steward approved the split.
"""
    result = validate_text(text)

    assert result.ok


def test_validate_dispatch_brief_rejects_review_only_engineering() -> None:
    result = validate_text(GOOD + "\nEngineering review only; do not implement.\n")

    assert not result.ok
    assert any("Engineering review-only" in issue for issue in result.issues)


def test_validate_dispatch_brief_rejects_missing_rtk() -> None:
    text = GOOD.replace("Runtime Truth Keeper is required before closure.", "")
    result = validate_text(text)

    assert not result.ok
    assert any("Runtime Truth Keeper" in issue for issue in result.issues)


def test_read_brief_text_handles_powershell_utf16_redirection(tmp_path: Path) -> None:
    path = tmp_path / "brief.md"
    path.write_bytes(GOOD.encode("utf-16"))

    assert "execution_mode: full" in read_brief_text(path)
