"""Tests for tools/lifecycle_commit.py — message formatting and dry-run behaviour."""

import subprocess
from unittest.mock import MagicMock, patch

import pytest

from tools.lifecycle_commit import derive_type, format_message, main, run_commit


# ---------------------------------------------------------------------------
# derive_type
# ---------------------------------------------------------------------------

class TestDeriveType:
    def test_bug_maps_to_fix(self):
        assert derive_type("bug") == "fix"

    def test_feature_maps_to_feat(self):
        assert derive_type("feature") == "feat"

    def test_unknown_maps_to_chore(self):
        assert derive_type("process") == "chore"

    def test_empty_maps_to_chore(self):
        assert derive_type("") == "chore"

    def test_none_maps_to_chore(self):
        assert derive_type(None) == "chore"

    def test_case_insensitive_bug(self):
        assert derive_type("BUG") == "fix"

    def test_case_insensitive_feature(self):
        assert derive_type("Feature") == "feat"


# ---------------------------------------------------------------------------
# format_message
# ---------------------------------------------------------------------------

class TestFormatMessage:
    def test_basic_chore(self):
        msg = format_message("WQ-UNI-345", "Lifecycle Commit Discipline", "chore")
        assert msg == "chore(WQ-UNI-345): lifecycle commit discipline"

    def test_bug_ticket(self):
        msg = format_message("WQ-UNI-100", "Fix NPE in egress layer", "fix")
        assert msg == "fix(WQ-UNI-100): fix npe in egress layer"

    def test_feature_ticket(self):
        msg = format_message("WQ-UNI-200", "Add RFC3161 timestamp client", "feat")
        assert msg == "feat(WQ-UNI-200): add rfc3161 timestamp client"

    def test_title_stripped(self):
        msg = format_message("WQ-UNI-1", "  padded title  ", "chore")
        assert msg == "chore(WQ-UNI-1): padded title"

    def test_title_lowercased(self):
        msg = format_message("WQ-UNI-2", "UPPER CASE", "chore")
        assert msg == "chore(WQ-UNI-2): upper case"


# ---------------------------------------------------------------------------
# run_commit — dry-run
# ---------------------------------------------------------------------------

class TestRunCommitDryRun:
    def test_dry_run_prints_message(self, capsys):
        rc = run_commit("chore(WQ-UNI-345): lifecycle commit discipline", dry_run=True)
        captured = capsys.readouterr()
        assert captured.out.strip() == "chore(WQ-UNI-345): lifecycle commit discipline"
        assert rc == 0

    def test_dry_run_does_not_call_subprocess(self):
        with patch("subprocess.run") as mock_run:
            run_commit("chore(WQ-UNI-345): test", dry_run=True)
            mock_run.assert_not_called()


# ---------------------------------------------------------------------------
# run_commit — live (mocked subprocess)
# ---------------------------------------------------------------------------

class TestRunCommitLive:
    def test_calls_git_commit(self):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            rc = run_commit("chore(WQ-UNI-345): lifecycle commit discipline", dry_run=False)
            mock_run.assert_called_once_with(
                ["git", "commit", "-m", "chore(WQ-UNI-345): lifecycle commit discipline"],
                capture_output=False,
            )
            assert rc == 0

    def test_returns_nonzero_on_failure(self):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            rc = run_commit("chore(WQ-UNI-345): lifecycle commit discipline", dry_run=False)
            assert rc == 1


# ---------------------------------------------------------------------------
# main() integration — uses mocked fetch_ticket
# ---------------------------------------------------------------------------

from types import SimpleNamespace as _SimpleNamespace

FAKE_TICKET = _SimpleNamespace(title="Lifecycle Commit Discipline", metadata={"type": "chore"})


class TestMain:
    def _run(self, argv, ticket=FAKE_TICKET):
        with patch("tools.lifecycle_commit.fetch_ticket", return_value=ticket):
            with patch("tools.lifecycle_commit.run_commit", return_value=0) as mock_commit:
                rc = main(argv)
                return rc, mock_commit

    def test_dry_run_flag_passed_through(self):
        rc, mock_commit = self._run(["--wq-id", "WQ-UNI-345", "--dry-run"])
        mock_commit.assert_called_once_with(
            "chore(WQ-UNI-345): lifecycle commit discipline", True
        )
        assert rc == 0

    def test_no_dry_run_flag(self):
        rc, mock_commit = self._run(["--wq-id", "WQ-UNI-345"])
        mock_commit.assert_called_once_with(
            "chore(WQ-UNI-345): lifecycle commit discipline", False
        )
        assert rc == 0

    def test_missing_title_returns_error(self, capsys):
        with patch("tools.lifecycle_commit.fetch_ticket", return_value=_SimpleNamespace(title="", metadata={"type": "chore"})):
            rc = main(["--wq-id", "WQ-UNI-345"])
        assert rc == 1

    def test_message_format_bug_ticket(self):
        rc, mock_commit = self._run(
            ["--wq-id", "WQ-UNI-100"],
            ticket=_SimpleNamespace(title="Fix egress crash", metadata={"type": "bug"}),
        )
        mock_commit.assert_called_once_with("fix(WQ-UNI-100): fix egress crash", False)
