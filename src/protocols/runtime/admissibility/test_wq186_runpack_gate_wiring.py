"""WQ-186 — Verify both runpacks have execution boundary gate wiring."""

from __future__ import annotations

import unittest
from pathlib import Path

# Project root: two parents up from this file (runtime/admissibility/ -> project root)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUNPACKS = PROJECT_ROOT / "distributions" / "runpacks"

CLAUDE = RUNPACKS / "v1_claude_runpack"
GPT = RUNPACKS / "v1_gpt_runpack"

SOURCE_GATE = PROJECT_ROOT / "runtime" / "admissibility" / "execution_boundary_gate.py"


class TestGateFileExists(unittest.TestCase):
    """Gate file must be present in both runpacks."""

    def test_claude_runpack_has_gate(self):
        path = CLAUDE / "runtime" / "admissibility" / "execution_boundary_gate.py"
        self.assertTrue(path.exists(), f"Missing: {path}")

    def test_gpt_runpack_has_gate(self):
        path = GPT / "runtime" / "admissibility" / "execution_boundary_gate.py"
        self.assertTrue(path.exists(), f"Missing: {path}")


class TestGateByteIdentical(unittest.TestCase):
    """Runpack gate files must be byte-identical to the source copy."""

    def test_claude_gate_matches_source(self):
        runpack_gate = CLAUDE / "runtime" / "admissibility" / "execution_boundary_gate.py"
        self.assertEqual(
            SOURCE_GATE.read_bytes(),
            runpack_gate.read_bytes(),
            "Claude runpack gate diverges from source",
        )

    def test_gpt_gate_matches_source(self):
        runpack_gate = GPT / "runtime" / "admissibility" / "execution_boundary_gate.py"
        self.assertEqual(
            SOURCE_GATE.read_bytes(),
            runpack_gate.read_bytes(),
            "GPT runpack gate diverges from source",
        )


class TestEntrypointWiring(unittest.TestCase):
    """Both entrypoints must reference install_execution_boundary."""

    def _entrypoint(self, runpack: Path) -> Path:
        return runpack / "runtime" / "entry" / "runtime_entrypoint_wired.py"

    def test_claude_entrypoint_has_install_call(self):
        text = self._entrypoint(CLAUDE).read_text(encoding="utf-8")
        self.assertIn("install_execution_boundary", text)

    def test_gpt_entrypoint_has_install_call(self):
        text = self._entrypoint(GPT).read_text(encoding="utf-8")
        self.assertIn("install_execution_boundary", text)


class TestGateDependencies(unittest.TestCase):
    """Dependencies required by the gate must exist in both runpacks."""

    def test_claude_has_execution_proof(self):
        path = CLAUDE / "runtime" / "entry" / "execution_proof.py"
        self.assertTrue(path.exists(), f"Missing: {path}")

    def test_gpt_has_execution_proof(self):
        path = GPT / "runtime" / "entry" / "execution_proof.py"
        self.assertTrue(path.exists(), f"Missing: {path}")

    def test_claude_has_app_state(self):
        path = CLAUDE / "runtime" / "router" / "app_state.py"
        self.assertTrue(path.exists(), f"Missing: {path}")

    def test_gpt_has_app_state(self):
        path = GPT / "runtime" / "router" / "app_state.py"
        self.assertTrue(path.exists(), f"Missing: {path}")


if __name__ == "__main__":
    unittest.main()
