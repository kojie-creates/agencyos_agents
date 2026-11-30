"""End-to-end proof driver — generate -> run -> score (WQ-PILOT-14).

Usage:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 python -m tools.pilot_proof.proof
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from tools.pilot_proof import generate, run, score

_DEFAULT_DIR = Path("runtime_state/pilot_proof")


def run_all(out_dir: Path, *, timestamp: Optional[str] = None) -> score.Scorecard:
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs = out_dir / "inputs.sqlite"
    answer_key = out_dir / "answer_key.sqlite"
    evidence = out_dir / "evidence.sqlite"
    for p in (inputs, answer_key, evidence):
        if p.exists():
            p.unlink()  # deterministic clean run
    generate.write_dataset(inputs, answer_key)
    run.run_proof(inputs, evidence, timestamp=timestamp)
    card = score.score(evidence, answer_key)
    (out_dir / "scorecard.json").write_text(card.to_json(), encoding="utf-8")
    return card


def main() -> int:  # pragma: no cover - thin CLI wrapper
    card = run_all(_DEFAULT_DIR, timestamp="2026-06-12T00:00:00+00:00")
    print(card.render())
    return 1 if card.critical_misses else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
