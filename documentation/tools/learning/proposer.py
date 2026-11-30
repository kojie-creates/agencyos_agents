"""WQ-INTEL-A2 proposer + review queue.

Reads a mined-pattern JSON (the A1 telemetry-miner output) and turns each pattern
into a DRAFT proposal in a durable, versioned review queue. Propose-only: this module
writes ONLY under the proposals output dir. It NEVER writes to memory/, .claude/hooks/,
skills/, or CLAUDE.md — auto-rule-writing is the ultimate fabrication risk. A3 (separate
ticket, human/gate ratifies) is what codifies an accepted proposal into a real layer.

Invariants (interface properties, enforced by test — not guidelines):
  - every Proposal carries its source pattern's evidence verbatim (>=1 quote);
  - run() mutates the filesystem only under out_dir;
  - re-run is idempotent: existing proposals keep their human-set status, deduped by
    proposal_id = sha1(source_pattern_id|target_layer).

A1->A2 contract: patterns JSON shape per tools/learning/miner.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

# proposed_layer_hint -> (target_layer, status). "none" cannot be auto-placed:
# queue it for a human to pick the layer rather than dropping it.
_HINT_MAP = {
    "memory": ("memory", "pending_review"),
    "hook": ("hook", "pending_review"),
    "skill": ("skill", "pending_review"),
    "claude_md": ("claude_md", "pending_review"),
    "none": ("triage", "needs_human_layer"),
}

# Concrete draft destination per target layer. The proposer only *proposes* this
# path; it never writes to it.
_LAYER_PATH = {
    "memory": "memory/feedback_{slug}.md",
    "hook": ".claude/hooks/stop.ps1",
    "skill": ".claude/skills/{slug}/SKILL.md",
    "claude_md": "CLAUDE.md",
    "triage": "",
}


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return (s or "pattern")[:48]


@dataclass(frozen=True)
class Evidence:
    source: str
    ref: str
    quote: str

    def to_dict(self) -> dict:
        return {"source": self.source, "ref": self.ref, "quote": self.quote}


@dataclass
class Proposal:
    source_pattern_id: str
    kind: str
    target_layer: str
    status: str
    rationale: str
    draft_path: str
    draft_body: str
    evidence: list[Evidence] = field(default_factory=list)
    occurrences: int = 0
    confidence: str = "unknown"
    created_at: str | None = None

    @property
    def proposal_id(self) -> str:
        key = f"{self.source_pattern_id}|{self.target_layer}"
        return hashlib.sha1(key.encode()).hexdigest()[:12]

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "source_pattern_id": self.source_pattern_id,
            "kind": self.kind,
            "target_layer": self.target_layer,
            "status": self.status,
            "rationale": self.rationale,
            "draft_artifact": {"path": self.draft_path, "body": self.draft_body},
            "evidence": [e.to_dict() for e in self.evidence],
            "occurrences": self.occurrences,
            "confidence": self.confidence,
            "created_at": self.created_at,
        }


def _draft_body(kind: str, signature: str, target_layer: str, evidence: Sequence[Evidence]) -> str:
    """Build a DRAFT candidate artifact body. Clearly marked draft; A3/human refines.
    For memory layer this is a feedback_* candidate (frontmatter + body)."""
    quotes = "\n".join(f"  - {e.source} ({e.ref}): {e.quote}" for e in evidence)
    if target_layer == "memory":
        slug = _slug(signature)
        return (
            "---\n"
            f"name: feedback-{slug.replace('_','-')}\n"
            f"description: DRAFT (A2 proposal, unreviewed) — {signature}\n"
            "metadata:\n  type: feedback\n"
            "---\n\n"
            f"DRAFT proposal from mined pattern [{kind}]. Recurring signal: {signature}.\n"
            "**Why:** surfaced by telemetry mining (evidence below).\n"
            "**How to apply:** <human to refine on ratification>.\n\n"
            f"Evidence:\n{quotes}\n"
        )
    # non-memory layers: describe the proposed change; do not synthesise code.
    return (
        f"DRAFT proposal [{kind}] targeting layer '{target_layer}'.\n"
        f"Signal: {signature}.\n"
        "Proposed action: <human/A3 to specify concrete change on ratification>.\n\n"
        f"Evidence:\n{quotes}\n"
    )


def build_proposal(pattern: dict, *, created_at: str) -> Proposal:
    """Turn one mined pattern dict into a DRAFT Proposal."""
    hint = pattern.get("proposed_layer_hint", "none")
    target_layer, status = _HINT_MAP.get(hint, ("triage", "needs_human_layer"))
    signature = pattern.get("signature", "")
    evidence = [Evidence(e.get("source", ""), e.get("ref", ""), e.get("quote", ""))
                for e in pattern.get("evidence", [])]
    slug = _slug(signature)
    path_tmpl = _LAYER_PATH.get(target_layer, "")
    draft_path = path_tmpl.format(slug=slug) if path_tmpl else ""
    rationale = (
        f"Pattern '{signature}' ({pattern.get('kind','?')}) seen "
        f"{pattern.get('occurrences','?')}x, confidence={pattern.get('confidence','?')}. "
        f"Layer hint='{hint}'."
    )
    return Proposal(
        source_pattern_id=pattern.get("pattern_id", ""),
        kind=pattern.get("kind", "unknown"),
        target_layer=target_layer,
        status=status,
        rationale=rationale,
        draft_path=draft_path,
        draft_body=_draft_body(pattern.get("kind", "unknown"), signature, target_layer, evidence),
        evidence=evidence,
        occurrences=int(pattern.get("occurrences", 0) or 0),
        confidence=pattern.get("confidence", "unknown"),
        created_at=created_at,
    )


def propose(patterns: Sequence[dict], *, created_at: str) -> list[Proposal]:
    """Evidence-or-drop: a pattern without evidence yields no proposal."""
    out = []
    for p in patterns:
        if not p.get("evidence"):
            continue
        out.append(build_proposal(p, created_at=created_at))
    return out


def merge_queue(existing: Sequence[dict], new: Sequence[Proposal]) -> list[dict]:
    """Idempotent merge keyed by proposal_id. Existing entries keep their (possibly
    human-edited) status + body; genuinely-new proposals are appended."""
    by_id: dict[str, dict] = {e["proposal_id"]: e for e in existing}
    for prop in new:
        if prop.proposal_id not in by_id:
            by_id[prop.proposal_id] = prop.to_dict()
        # else: preserve existing (status/body may have been reviewed) — do nothing.
    return list(by_id.values())


def render_markdown(proposals: Sequence[dict]) -> str:
    out = ["# Learning review queue", "",
           f"Proposals: {len(proposals)} (status: review before any codify)", ""]
    for p in proposals:
        out.append(f"## [{p['status']}] {p['kind']} -> {p['target_layer']}")
        out.append(f"- id={p['proposal_id']} src_pattern={p['source_pattern_id']} "
                   f"occurrences={p['occurrences']} confidence={p['confidence']}")
        if p["draft_artifact"]["path"]:
            out.append(f"- draft target: `{p['draft_artifact']['path']}`")
        out.append(f"- rationale: {p['rationale']}")
        out.append("")
    return "\n".join(out)


def load_patterns(json_path: Path) -> list[dict]:
    if not json_path.exists():
        return []
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data.get("patterns", []) if isinstance(data, dict) else []


def load_queue(json_path: Path) -> list[dict]:
    if not json_path.exists():
        return []
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data.get("proposals", []) if isinstance(data, dict) else []


def emit(proposals: Sequence[dict], out_dir: Path) -> tuple[Path, Path]:
    """Write ONLY under out_dir. This is the sole filesystem mutation in this module."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "queue.json"
    md_path = out_dir / "queue.md"
    json_path.write_text(json.dumps({"proposals": list(proposals)}, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(proposals), encoding="utf-8")
    return json_path, md_path


def run(patterns_path: Path, out_dir: Path, *, created_at: str) -> dict:
    """Core orchestration. Read-only except writes under out_dir (queue.json/queue.md)."""
    patterns = load_patterns(Path(patterns_path))
    new = propose(patterns, created_at=created_at)
    existing = load_queue(Path(out_dir) / "queue.json")
    merged = merge_queue(existing, new)
    json_path, md_path = emit(merged, Path(out_dir))
    added = len(merged) - len(existing)
    return {"proposals": len(merged), "added": max(0, added),
            "json": str(json_path), "md": str(md_path)}


def _latest_patterns(patterns_dir: Path) -> Path:
    """Pick the newest dated patterns JSON, falling back to latest.json."""
    cands = sorted(patterns_dir.glob("*.json"))
    return cands[-1] if cands else patterns_dir / "latest.json"


def main(argv: Sequence[str] | None = None) -> int:
    repo = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description="WQ-INTEL-A2 proposer + review queue (propose-only)")
    ap.add_argument("--patterns", default=None,
                    help="patterns JSON (default: newest in team/learning/patterns/)")
    ap.add_argument("--out-dir", default=str(repo / "team" / "learning" / "proposals"))
    args = ap.parse_args(argv)
    patterns_path = Path(args.patterns) if args.patterns else _latest_patterns(
        repo / "team" / "learning" / "patterns")
    created_at = datetime.now(timezone.utc).isoformat()
    result = run(patterns_path, Path(args.out_dir), created_at=created_at)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
