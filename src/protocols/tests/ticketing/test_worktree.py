"""Tests for tools.ticketing.worktree — acquire/release with temp git repo."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tools.ticketing.worktree import _wq_branch, acquire, release


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a temp git repo with one commit and chdir into it."""
    monkeypatch.chdir(tmp_path)

    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=tmp_path, check=True, capture_output=True,
    )

    (tmp_path / "README.md").write_text("# test repo")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial commit"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    return tmp_path


# ---------------------------------------------------------------------------
# acquire()
# ---------------------------------------------------------------------------


class TestAcquire:
    def test_creates_worktree_at_expected_path(self, git_repo: Path) -> None:
        """acquire() creates .claude/worktrees/wq-<id> and returns resolved Path."""
        wq_id = "WQ-PIPE-004"
        expected = git_repo / ".claude" / "worktrees" / "wq-pipe-004"

        result = acquire(wq_id)

        assert result == expected.resolve()
        assert expected.is_dir()

        # Verify worktree registered
        wt_list = subprocess.run(
            ["git", "worktree", "list"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "wq-pipe-004" in wt_list

        # Verify branch created
        branches = subprocess.run(
            ["git", "branch", "--list"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "wq-pipe-004" in branches

    def test_duplicate_wq_id_raises_file_exists(self, git_repo: Path) -> None:
        """acquire() same wq_id twice raises FileExistsError."""
        acquire("WQ-PIPE-004")
        with pytest.raises(FileExistsError):
            acquire("WQ-PIPE-004")

    def test_acquire_fails_outside_git_repo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """acquire() raises RuntimeError when cwd is not a git repo."""
        monkeypatch.chdir(tmp_path)
        with pytest.raises(RuntimeError):
            acquire("WQ-NO-GIT")


# ---------------------------------------------------------------------------
# release()
# ---------------------------------------------------------------------------


class TestReleaseTruthCleared:
    def test_merges_branch_and_removes_worktree(self, git_repo: Path) -> None:
        """truth_cleared: merge worktree branch into current, remove worktree."""
        wp = acquire("WQ-PIPE-005")
        # Make a change inside the worktree
        (wp / "feature.txt").write_text("new content")
        subprocess.run(
            ["git", "add", "-A"], cwd=wp, check=True, capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "add feature"], cwd=wp, check=True, capture_output=True,
        )

        release("WQ-PIPE-005", "truth_cleared")

        # Worktree directory removed
        assert not wp.exists()

        # Commit visible from main repo (branch merged)
        log = subprocess.run(
            ["git", "log", "--oneline"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "feature" in log

        # Worktree no longer registered
        wt_list = subprocess.run(
            ["git", "worktree", "list"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "wq-pipe-005" not in wt_list


class TestReleaseFail:
    def test_preserves_branch_removes_worktree(self, git_repo: Path) -> None:
        """fail: preserve branch for inspection, remove worktree path."""
        wp = acquire("WQ-PIPE-006")
        branch = _wq_branch("WQ-PIPE-006")
        (wp / "wip.txt").write_text("work in progress")
        subprocess.run(
            ["git", "add", "-A"], cwd=wp, check=True, capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "wip"], cwd=wp, check=True, capture_output=True,
        )

        release("WQ-PIPE-006", "fail")

        # Worktree directory removed
        assert not wp.exists()

        # Branch preserved
        branches = subprocess.run(
            ["git", "branch", "--list"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert branch in branches

        # Commit NOT in main (not merged)
        log = subprocess.run(
            ["git", "log", "--oneline"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "wip" not in log


class TestReleaseBlocked:
    def test_preserves_branch_removes_worktree(self, git_repo: Path) -> None:
        """blocked: same behaviour as fail — preserve branch, remove worktree."""
        wp = acquire("WQ-PIPE-007")
        branch = "wq-pipe-007"

        release("WQ-PIPE-007", "blocked")

        assert not wp.exists()

        branches = subprocess.run(
            ["git", "branch", "--list"],
            cwd=git_repo, check=True, capture_output=True, text=True,
        ).stdout
        assert branch in branches


class TestReleaseNeverAcquired:
    def test_noop_on_nonexistent_worktree(self, git_repo: Path) -> None:
        """release() on never-acquired wq_id is a no-op (no raise)."""
        release("WQ-NEVER-ACQUIRED", "truth_cleared")
        release("WQ-NEVER-ACQUIRED", "fail")
        release("WQ-NEVER-ACQUIRED", "blocked")
        # No assertion needed — must not raise
