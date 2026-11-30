#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:  # pragma: no cover - script import guard
    sys.path.insert(0, str(REPO_ROOT))

from tools.dispatch.lifecycle_brief import build_lifecycle_brief


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a canonical full-lifecycle WQ brief.")
    parser.add_argument("--ticket", required=True)
    parser.add_argument("--title")
    parser.add_argument("--lifecycle-mode", default="full")
    ns = parser.parse_args(argv)

    sys.stdout.write(
        build_lifecycle_brief(
            ns.ticket,
            title=ns.title,
            lifecycle_mode=ns.lifecycle_mode,
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
