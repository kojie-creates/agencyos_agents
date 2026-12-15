from __future__ import annotations

from pathlib import Path

from tools.validate.report_contradictions import validate_report_text


def test_report_requires_machine_readable_bypass_field() -> None:
    result = validate_report_text(
        """
        # Final Report
        No bypass flags used.
        """
    )

    assert not result.ok
    assert any("bypass_used" in issue for issue in result.issues)


def test_no_bypass_claim_fails_when_bypass_token_present() -> None:
    result = validate_report_text(
        """
        # Final Report
        bypass_used: false
        bypass_detail: none
        No bypass flags.
        Used LIFECYCLE_EVIDENCE_GATE_ENFORCE=0 for product_steward -> closed.
        """
    )

    assert not result.ok
    assert any("contradicts bypass token" in issue for issue in result.issues)


def test_bypass_true_requires_detail() -> None:
    result = validate_report_text(
        """
        # Final Report
        bypass_used: true
        bypass_detail: none
        LIFECYCLE_EVIDENCE_GATE_ENFORCE=0
        """
    )

    assert not result.ok
    assert any("bypass_detail" in issue for issue in result.issues)


def test_explicit_bypass_detail_passes() -> None:
    result = validate_report_text(
        """
        # Final Report
        bypass_used: true
        bypass_detail: LIFECYCLE_EVIDENCE_GATE_ENFORCE=0 for a historical closure repair.
        LIFECYCLE_EVIDENCE_GATE_ENFORCE=0
        """
    )

    assert result.ok
    assert result.issues == []


def test_cli_fails_on_contradiction(tmp_path: Path) -> None:
    path = tmp_path / "report.md"
    path.write_text(
        """
        bypass_used: false
        bypass_detail: none
        No lifecycle evidence bypass flag set.
        LIFECYCLE_EVIDENCE_GATE_ENFORCE=0
        """,
        encoding="utf-8",
    )

    result = validate_report_text(path.read_text(encoding="utf-8"))

    assert not result.ok
