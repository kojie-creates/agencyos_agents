"""Unit tests for runtime/discovery/scanners/host_process.py (WQ-UNI-3209)."""

from __future__ import annotations

import hashlib
from unittest.mock import patch

import pytest
import psutil

from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner


class _FakeProc:
    def __init__(self, info, raise_on_info: Exception | None = None):
        self._info = info
        self._raise = raise_on_info

    @property
    def info(self):
        if self._raise:
            raise self._raise
        return self._info


def _patch_process_iter(processes):
    return patch.object(psutil, "process_iter", return_value=processes)


class TestHostProcessScanner:
    def test_provider_name(self):
        assert HostProcessScanner().provider_name == "host_process"

    def test_skips_when_no_cmdline(self):
        scanner = HostProcessScanner(host_id="h1")
        with _patch_process_iter([_FakeProc({
            "pid": 1, "name": "x", "cmdline": [], "username": "u",
        })]):
            assert scanner.scan("env") == []

    def test_skips_when_no_sdk_token(self):
        scanner = HostProcessScanner(host_id="h1")
        with _patch_process_iter([_FakeProc({
            "pid": 1, "name": "x",
            "cmdline": ["/usr/bin/python", "harmless.py"],
            "username": "u",
        })]):
            assert scanner.scan("env") == []

    def test_emits_agent_for_openai_cmdline(self):
        scanner = HostProcessScanner(host_id="h1")
        argv = ["/usr/bin/python", "-c", "import openai; print('hi')"]
        with _patch_process_iter([_FakeProc({
            "pid": 42, "name": "python", "cmdline": argv, "username": "alice",
        })]):
            results = scanner.scan("env")
        assert len(results) == 1
        agent = results[0]
        assert agent.source_provider == "host_process"
        assert agent.agent_type == "host_process"
        assert agent.metadata["host_id"] == "h1"
        assert agent.metadata["user"] == "alice"
        assert agent.metadata["detected_sdks"] == ["openai"]
        # argv hash present, raw argv NOT present
        argv_hash = agent.metadata["observation"]["argv_hash"]
        expected = hashlib.sha256("\x00".join(argv).encode()).hexdigest()
        assert argv_hash == expected
        assert "harmless.py" not in str(agent.metadata)
        # No raw argv string anywhere in the emitted agent
        assert "import openai" not in str(agent.to_dict())

    def test_node_anthropic_sdk_match(self):
        scanner = HostProcessScanner(host_id="h2")
        argv = ["/usr/bin/node", "/app/index.js"]
        # Mix "@anthropic-ai/sdk" into the joined argv via separate token
        argv = ["node", "@anthropic-ai/sdk-loader.js"]
        with _patch_process_iter([_FakeProc({
            "pid": 99, "name": "node", "cmdline": argv, "username": "bob",
        })]):
            results = scanner.scan("env")
        assert len(results) == 1
        assert "anthropic" in results[0].metadata["detected_sdks"]

    def test_swallows_no_such_process(self):
        scanner = HostProcessScanner(host_id="h1")
        proc = _FakeProc({}, raise_on_info=psutil.NoSuchProcess(1))
        with _patch_process_iter([proc]):
            assert scanner.scan("env") == []

    def test_swallows_access_denied(self):
        scanner = HostProcessScanner(host_id="h1")
        proc = _FakeProc({}, raise_on_info=psutil.AccessDenied())
        with _patch_process_iter([proc]):
            assert scanner.scan("env") == []

    def test_default_host_id_uses_socket(self):
        with patch(
            "runtime.discovery.scanners.host_process.socket.gethostname",
            return_value="autohost",
        ):
            scanner = HostProcessScanner()
        assert scanner._host_id == "autohost"

    def test_dedupes_sdks_and_orders(self):
        scanner = HostProcessScanner(host_id="h1")
        argv = ["python", "-c", "import openai; import openai; import anthropic"]
        with _patch_process_iter([_FakeProc({
            "pid": 1, "name": "python", "cmdline": argv, "username": "u",
        })]):
            results = scanner.scan("env")
        assert results[0].metadata["detected_sdks"] == ["anthropic", "openai"]

    def test_handles_missing_pid_and_name(self):
        scanner = HostProcessScanner(host_id="h1")
        argv = ["python", "-c", "import openai"]
        with _patch_process_iter([_FakeProc({
            "cmdline": argv,
        })]):
            results = scanner.scan("env")
        assert results[0].metadata["observation"]["pid"] == 0
        assert results[0].metadata["observation"]["process_name"] == "unknown"
        assert results[0].metadata["observation"]["user"] == "unknown"
