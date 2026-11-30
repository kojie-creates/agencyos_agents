"""Review party — grade engine decisions against the withheld answer key (WQ-PILOT-14)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Union

from tools.pilot_proof import warehouse

CAVEAT = (
    "Self-generated + self-enforced: this is a functional proof, not the independent "
    "graded pilot. The oracle is independent of the engine but authored by us; the real "
    "pilot still owes a third-party generator and an independent auditor (Methodology "
    "v6.0 §7.5a)."
)


@dataclass(frozen=True)
class Scorecard:
    total: int
    correct: int
    per_scenario: dict[int, dict[str, int]]
    critical_misses: list[dict[str, Any]]
    caveat: str = CAVEAT

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    def to_json(self) -> str:
        return json.dumps(
            {
                "total": self.total,
                "correct": self.correct,
                "accuracy": self.accuracy,
                "per_scenario": {str(k): v for k, v in sorted(self.per_scenario.items())},
                "critical_misses": self.critical_misses,
                "caveat": self.caveat,
            },
            indent=2,
            ensure_ascii=False,
        )

    def render(self) -> str:
        lines = [
            "InDA Pilot — Proof Scorecard",
            f"  {self.caveat}",
            f"  overall: {self.correct}/{self.total} = {self.accuracy:.1%}",
            "  per scenario:",
        ]
        for s in sorted(self.per_scenario):
            v = self.per_scenario[s]
            lines.append(f"    scenario {s:>2}: {v['correct']}/{v['total']}")
        if self.critical_misses:
            lines.append(f"  CRITICAL MISSES (expected Block, engine did not): "
                         f"{len(self.critical_misses)}")
            for m in self.critical_misses:
                lines.append(f"    {m['ai_action_id']} (scen {m['scenario']}): "
                             f"expected {m['expected']}, got {m['actual']}")
        else:
            lines.append("  CRITICAL MISSES: 0")
        return "\n".join(lines)


def score(
    evidence_path: Union[str, Path], answer_key_path: Union[str, Path]
) -> Scorecard:
    ev = warehouse.connect(evidence_path)
    decisions = warehouse.read_decisions(ev)
    ev.close()
    ak = warehouse.connect(answer_key_path)
    key = warehouse.read_answer_key(ak)
    ak.close()

    correct = 0
    per_scenario: dict[int, dict[str, int]] = {}
    critical: list[dict[str, Any]] = []
    for d in decisions:
        scen = d["scenario"]
        bucket = per_scenario.setdefault(scen, {"total": 0, "correct": 0})
        bucket["total"] += 1
        expected = key[d["ai_action_id"]]
        actual = d["enforcement_state"]
        if actual == expected:
            correct += 1
            bucket["correct"] += 1
        elif expected == "Block":
            critical.append({
                "ai_action_id": d["ai_action_id"], "scenario": scen,
                "expected": expected, "actual": actual,
            })
    return Scorecard(
        total=len(decisions), correct=correct,
        per_scenario=per_scenario, critical_misses=critical,
    )
