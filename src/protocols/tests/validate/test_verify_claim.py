"""Tests for tools/validate/verify_claim.py (fail-loud verification helpers)."""
from __future__ import annotations

import pytest

from tools.validate.verify_claim import (
    CheckResult,
    Verdict,
    VerificationError,
    assert_marker,
    confirm,
    read_back,
)


def test_read_back_returns_content(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello", encoding="utf-8")
    assert read_back(f) == "hello"


def test_read_back_missing_raises_loud(tmp_path):
    with pytest.raises(VerificationError, match="does not exist"):
        read_back(tmp_path / "nope.txt")


def test_read_back_empty_raises_loud(tmp_path):
    f = tmp_path / "empty.txt"
    f.write_text("", encoding="utf-8")
    with pytest.raises(VerificationError, match="is empty"):
        read_back(f)


def test_assert_marker_present_ok():
    assert_marker("dormancy-sweep-prep", "author=dormancy-sweep-prep kind=ops", "note")


def test_assert_marker_absent_raises():
    with pytest.raises(VerificationError, match="absent"):
        assert_marker("missing-token", "nothing here", "note")


def test_assert_marker_empty_needle_rejected():
    with pytest.raises(ValueError, match="empty needle"):
        assert_marker("", "anything", "note")


def test_confirm_true_is_confirmed():
    r = confirm(lambda: True, label="x")
    assert r.verdict is Verdict.CONFIRMED
    assert r.ok is True


def test_confirm_false_is_refuted():
    r = confirm(lambda: False, label="x")
    assert r.verdict is Verdict.REFUTED
    assert r.ok is False


def test_confirm_exception_is_could_not_check_not_refuted():
    def bad():
        raise AttributeError("'Client' object has no attribute 'get_notes'")
    r = confirm(bad, label="notes-probe")
    # The exact failure mode from the incident: wrong method name must NOT
    # masquerade as REFUTED/zero — it is its own distinct verdict.
    assert r.verdict is Verdict.COULD_NOT_CHECK
    assert r.verdict is not Verdict.REFUTED
    assert "AttributeError" in r.detail
    assert "notes-probe" in r.detail
    assert r.ok is False  # COULD_NOT_CHECK is not success either


def test_checkresult_is_frozen():
    r = CheckResult(Verdict.CONFIRMED, "x")
    with pytest.raises(Exception):
        r.detail = "y"  # type: ignore[misc]
