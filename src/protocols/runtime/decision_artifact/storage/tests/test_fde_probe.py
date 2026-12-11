"""Unit tests for runtime.decision_artifact.storage.fde_probe."""
from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace

import pytest

from src.protocols.runtime.decision_artifact.storage import fde_probe


@pytest.fixture(autouse=True)
def _clear_cache():
    fde_probe._reset_cache_for_tests()
    yield
    fde_probe._reset_cache_for_tests()


def test_windows_probe_detected(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stdout="Volume C:\nProtection Status:    Protection On\n",
            returncode=0,
        ),
    )
    assert fde_probe.os_fde_detected() is True


def test_windows_probe_off(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stdout="Volume C:\nProtection Status:    Protection Off\n",
            returncode=0,
        ),
    )
    assert fde_probe.os_fde_detected() is False


def test_probe_missing_binary(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    def _raise(*a, **kw):
        raise FileNotFoundError("manage-bde")
    monkeypatch.setattr(subprocess, "run", _raise)
    assert fde_probe.os_fde_detected() is False


def test_probe_timeout(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    def _raise(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="manage-bde", timeout=5)
    monkeypatch.setattr(subprocess, "run", _raise)
    assert fde_probe.os_fde_detected() is False


def test_cache_prevents_reprobe(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    calls = {"n": 0}

    def _run(*a, **kw):
        calls["n"] += 1
        return SimpleNamespace(stdout="Protection Status:    Protection On", returncode=0)

    monkeypatch.setattr(subprocess, "run", _run)
    assert fde_probe.os_fde_detected() is True
    assert fde_probe.os_fde_detected() is True
    assert fde_probe.os_fde_detected() is True
    assert calls["n"] == 1


def test_probe_windows_internal(monkeypatch) -> None:
    """Directly cover _probe_windows regardless of host platform."""
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stdout="Protection Status:    Protection On", returncode=0
        ),
    )
    assert fde_probe._probe_windows() is True
