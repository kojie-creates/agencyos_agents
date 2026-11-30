"""WQ-INTEL-A3 codifier (ratify -> codify).

Reads A2's review queue and acts on human-set statuses:
  - accepted + concrete  -> write the draft body to its target strong layer; status=codified
  - accepted + placeholder/empty-path -> blocked (no write); refine before codify
  - rejected -> moved to the archive with its reason; removed from the active queue
  - pending_review / needs_human_layer / blocked -> untouched

A3 is the ONLY tool permitted to write strong layers (memory/, .claude/hooks/, skills/,
CLAUDE.md). It writes a layer ONLY for status=accepted with a concrete artifact. The human
sets acceptance (the ratification gate); the codifier never decides it. This is the
controlled inverse of A2's propose-only invariant.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

# A placeholder body is one A2 emitted for a layer it could not auto-fill (hook/triage).
# Codifying it would write garbage into a strong layer, so it is blocked.
PLACEHOLDER_MARKERS = ("<human", "<fill")


def is_concrete(proposal: dict) -> bool:
    """True iff the proposal has a non-empty target path and a body free of placeholders."""
    art = proposal.get("draft_artifact") or {}
    path = (art.get("path") or "").strip()
    body = (art.get("body") or "").lower()
    if not path:
        return False
    return not any(m in body for m in PLACEHOLDER_MARKERS)


def codify_one(proposal: dict, layer_root: Path) -> Path:
    """Write the proposal's draft body to its target path under *layer_root*.
    This is the sole strong-layer write in the learning loop."""
    art = proposal["draft_artifact"]
    dest = Path(layer_root) / art["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(art["body"], encoding="utf-8")
    return dest


def archive_one(proposal: dict, archive_dir: Path, *, archived_at: str) -> Path:
    """Move a rejected proposal into the archive, preserving its rejection_reason."""
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    rec = dict(proposal)
    rec["archived_at"] = archived_at
    dest = archive_dir / f"{proposal['proposal_id']}.json"
    dest.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return dest


def run(queue_path: Path, layer_root: Path, archive_dir: Path, *, now: str) -> dict:
    """Act on human-set statuses. Returns a summary of actions taken."""
    queue_path = Path(queue_path)
    data = (json.loads(queue_path.read_text(encoding="utf-8"))
            if queue_path.exists() else {"proposals": []})
    codified: list[str] = []
    blocked: list[str] = []
    archived: list[str] = []
    kept: list[str] = []
    active: list[dict] = []

    for p in data.get("proposals", []):
        status = p.get("status")
        pid = p.get("proposal_id")
        if status == "accepted":
            if is_concrete(p):
                codify_one(p, layer_root)
                p["status"] = "codified"
                p["codified_at"] = now
                p["codified_path"] = (p.get("draft_artifact") or {}).get("path")
                codified.append(pid)
            else:
                p["status"] = "blocked"
                p["blocked_reason"] = (
                    "accepted but draft artifact is a placeholder or has no target "
                    "path; refine the body/path before codify"
                )
                blocked.append(pid)
            active.append(p)
        elif status == "rejected":
            archive_one(p, archive_dir, archived_at=now)
            archived.append(pid)  # dropped from the active queue
        else:
            # codified (idempotent: do not re-write) / pending / needs_human_layer / blocked
            active.append(p)
            kept.append(pid)

    data["proposals"] = active
    queue_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"codified": codified, "blocked": blocked, "archived": archived, "kept": kept}


def main(argv: Sequence[str] | None = None) -> int:
    repo = Path(__file__).resolve().parents[2]
    proposals_dir = repo / "team" / "learning" / "proposals"
    ap = argparse.ArgumentParser(description="WQ-INTEL-A3 codifier (ratify -> codify)")
    ap.add_argument("--queue", default=str(proposals_dir / "queue.json"))
    ap.add_argument("--layer-root", default=str(repo),
                    help="root under which strong-layer paths resolve (default: repo root)")
    ap.add_argument("--archive-dir", default=str(proposals_dir / "archive"))
    args = ap.parse_args(argv)
    now = datetime.now(timezone.utc).isoformat()
    result = run(Path(args.queue), Path(args.layer_root), Path(args.archive_dir), now=now)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
