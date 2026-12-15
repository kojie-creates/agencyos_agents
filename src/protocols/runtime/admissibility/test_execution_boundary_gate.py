"""Tests for execution_boundary_gate.py — bind point 1.3 enforcement."""

from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import patch, MagicMock

from ..entry.execution_proof import ProofResult
from .execution_boundary_gate import _wrap_handler, install_execution_boundary


@dataclass
class _MockAppState:
    last_denial_record: Any = None


class TestWrapHandler(unittest.TestCase):
    """Verify _wrap_handler enforces execution proof before dispatch."""

    def _make_handler(self, return_value: str = "handler_output"):
        handler = MagicMock(return_value=return_value)
        return handler

    def _make_proof(self, state: str = "confirmed", detail: str = "") -> ProofResult:
        return ProofResult(
            state=state,
            nonce="abc123",
            proof_path="/tmp/proof.txt",
            sha256="deadbeef",
            detail=detail,
        )

    def test_confirmed_proof_delegates_to_handler(self):
        handler = self._make_handler("ok")
        app_state = _MockAppState()
        proof = self._make_proof("confirmed")

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            return_value=proof,
        ):
            wrapped = _wrap_handler(handler, Path("/tmp"), lambda: app_state)
            result = wrapped({"user_input": "hello"})

        self.assertEqual(result, "ok")
        handler.assert_called_once_with({"user_input": "hello"})
        self.assertIsNone(app_state.last_denial_record)

    def test_mismatch_proof_blocks_and_emits_denial(self):
        handler = self._make_handler("should not reach")
        app_state = _MockAppState()
        proof = self._make_proof("mismatch", "integrity failure")

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            return_value=proof,
        ):
            wrapped = _wrap_handler(handler, Path("/tmp"), lambda: app_state)
            result = wrapped({"user_input": "hello"})

        self.assertEqual(result, "")
        handler.assert_not_called()
        self.assertIsNotNone(app_state.last_denial_record)
        self.assertEqual(app_state.last_denial_record.bind_site, "execution_boundary")
        self.assertEqual(app_state.last_denial_record.admissibility, "inadmissible")
        self.assertIn("mismatch", app_state.last_denial_record.reason)

    def test_failed_proof_blocks_and_emits_denial(self):
        handler = self._make_handler("should not reach")
        app_state = _MockAppState()
        proof = self._make_proof("failed", "execution-class failure")

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            return_value=proof,
        ):
            wrapped = _wrap_handler(handler, Path("/tmp"), lambda: app_state)
            result = wrapped({"user_input": "hello"})

        self.assertEqual(result, "")
        handler.assert_not_called()
        self.assertIsNotNone(app_state.last_denial_record)
        self.assertEqual(app_state.last_denial_record.bind_site, "execution_boundary")
        self.assertIn("failed", app_state.last_denial_record.reason)

    def test_fail_closed_on_exception(self):
        handler = self._make_handler("should not reach")
        app_state = _MockAppState()

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            side_effect=RuntimeError("disk error"),
        ):
            wrapped = _wrap_handler(handler, Path("/tmp"), lambda: app_state)
            # Exception propagates — fail closed means no silent pass
            with self.assertRaises(RuntimeError):
                wrapped({"user_input": "hello"})

        handler.assert_not_called()


class TestInstallExecutionBoundary(unittest.TestCase):
    """Verify install_execution_boundary wraps router handlers."""

    def test_wraps_conversation_handler(self):
        router = MagicMock()
        router.runtime_root = "/tmp/runtime"
        router.conversation_handler = lambda p: "original"
        router.host_registry = {}
        router.app_state = _MockAppState()

        install_execution_boundary(router)

        # conversation_handler should now be wrapped (different function object)
        self.assertNotEqual(
            router.conversation_handler.__name__, "<lambda>"
        )

    def test_wraps_host_registry_entries(self):
        router = MagicMock()
        router.runtime_root = "/tmp/runtime"
        router.conversation_handler = None
        original_handler = lambda p: "gpt_output"
        router.host_registry = {"gpt": original_handler}
        router.app_state = _MockAppState()

        install_execution_boundary(router)

        self.assertNotEqual(router.host_registry["gpt"], original_handler)


if __name__ == "__main__":
    unittest.main()
