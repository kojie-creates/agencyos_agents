from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)

import monitor.org as _org_module
_MODULE = "monitor.onboard"
_PYTHON = sys.executable


def _run(*args: str) -> subprocess.CompletedProcess:
    # WQ-UNI-2993 Layer 3: pass OBEXGATE_ORGS_PATH so the subprocess
    # inherits the isolated tmp path set by the autouse monkeypatch on
    # ``monitor.org._ORGS_PATH`` in tests/conftest.py.
    env = dict(os.environ)
    env["OBEXGATE_ORGS_PATH"] = _org_module._ORGS_PATH
    return subprocess.run(
        [_PYTHON, "-m", _MODULE] + list(args),
        capture_output=True,
        text=True,
        cwd=_PROJECT_ROOT,
        env=env,
    )


class TestOnboard(unittest.TestCase):

    def setUp(self) -> None:
        path = _org_module._ORGS_PATH
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump({}, f)

    def test_create_org_prints_key(self) -> None:
        result = _run("--name", "Test Org")
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("API Key:", result.stdout)
        self.assertIn("Org ID:", result.stdout)

    def test_duplicate_name_rejected(self) -> None:
        first = _run("--name", "Duplicate Corp")
        self.assertEqual(first.returncode, 0, msg=first.stderr)

        second = _run("--name", "duplicate corp")
        self.assertEqual(second.returncode, 1)
        combined = second.stdout + second.stderr
        self.assertIn("already exists", combined)

    def test_empty_name_rejected(self) -> None:
        result = _run("--name", "")
        self.assertNotEqual(result.returncode, 0)

    def test_missing_name_rejected(self) -> None:
        result = _run()
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
