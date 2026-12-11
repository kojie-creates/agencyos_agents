"""WQ-UNI-3351 REQ-5: CLI runner for the vocabulary drift detector.

Exit codes:
    0 — no open drift events
    2 — one or more open drift events (CI gate failure)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from src.protocols.runtime.claims.vocab_drift import (
    derive_drift_events,
    load_vocabulary,
    scan_markdown,
    scan_marketing,
    scan_python,
)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Vocabulary drift detector")
    parser.add_argument("--vocab", required=True, type=Path)
    parser.add_argument("--md-root", action="append", type=Path, default=[])
    parser.add_argument("--py-root", action="append", type=Path, default=[])
    parser.add_argument("--marketing-root", action="append", type=Path, default=[])
    args = parser.parse_args(argv)

    terms = load_vocabulary(args.vocab)
    hits = (
        scan_markdown(args.md_root, terms)
        + scan_python(args.py_root, terms)
        + scan_marketing(args.marketing_root, terms)
    )
    events = derive_drift_events(hits, terms)

    if not events:
        print("vocab_drift: no open events")
        return 0

    for ev in events:
        print(
            f"DRIFT [{ev.severity}] term={ev.term} "
            f"surface={ev.surface} at={ev.location} "
            f"suggested={ev.suggested_canonical}"
        )
    return 2


if __name__ == "__main__":  # pragma: no cover - CLI entrypoint
    sys.exit(main())
