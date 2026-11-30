"""WQ-UNI-3445: Advisory subagent claim verifier.

Reads an Agent-tool result blob (structured JSON or plain text), extracts
claimed file paths, verifies their existence on disk, and emits a JSON
verdict to stdout. Designed to be invoked from the post_tool_use.ps1
hook as a non-blocking advisory layer.

See team/handoffs/WQ-UNI-3445_architect_design.md for the contract.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Optional

COMPLETION_RE = re.compile(
    r"\b(complete|completed|done|implemented|landed|shipped|"
    r"all\s+tests\s+pass(?:ed)?|finished|ready)\b",
    re.IGNORECASE,
)

WIN_PATH_RE = re.compile(
    r"[A-Za-z]:\\(?:[^\s\"'`<>|*?\r\n]+\\)*[^\s\"'`<>|*?\r\n]+\.[A-Za-z0-9_]+"
)
POSIX_PATH_RE = re.compile(
    r"/(?:Users|home|tmp|var|opt|workspaces?)/"
    r"(?:[^\s\"'`<>|*?\r\n]+/)*[^\s\"'`<>|*?\r\n]+\.[A-Za-z0-9_]+"
)
REPO_PATH_RE = re.compile(
    r"\b(?:team|tools|tests|runtime|dashboard|docs|context|"
    r"distributions|skills|knowledge|ui)/"
    r"(?:[^\s\"'`<>|*?\r\n]+/)*[^\s\"'`<>|*?\r\n]+\.[A-Za-z0-9_]+"
)

_TRAILING_PUNCT = ",.):;]"


def _clean(path: str) -> str:
    p = path.strip().strip("`").strip("'").strip('"')
    while p and p[-1] in _TRAILING_PUNCT:
        p = p[:-1]
    return p


def extract_claimed_paths(text: str) -> list[str]:
    """Extract candidate file paths from free text via regex heuristic."""
    if not text:
        return []
    seen: list[str] = []
    seen_set: set[str] = set()
    for regex in (WIN_PATH_RE, POSIX_PATH_RE, REPO_PATH_RE):
        for raw in regex.findall(text):
            p = _clean(raw)
            if not p:
                continue
            if p not in seen_set:
                seen.append(p)
                seen_set.add(p)
    return seen


def detect_completion_language(text: str) -> bool:
    """Return True iff text contains a completion-language token."""
    if not text:
        return False
    return COMPLETION_RE.search(text) is not None


def compute_fabrication_warning(
    text: str, tool_uses: Optional[int]
) -> tuple[bool, Optional[str]]:
    """Fabrication iff tool_uses == 0 AND completion-language match."""
    if tool_uses is None:
        return False, None
    if int(tool_uses) != 0:
        return False, None
    if not detect_completion_language(text):
        return False, None
    return True, "tool_uses=0 paired with completion-language"


def verify_files_exist(paths: list[str], repo_root: str) -> list[str]:
    """Return the subset of paths that do NOT exist on disk."""
    missing: list[str] = []
    for p in paths:
        candidate = p if os.path.isabs(p) else os.path.join(repo_root, p)
        try:
            os.stat(candidate)
        except (FileNotFoundError, OSError):
            missing.append(p)
    return missing


def parse_payload(raw: str) -> tuple[str, Optional[dict]]:
    """Return ('structured', dict) on JSON parse; ('unstructured', None) otherwise."""
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return "structured", obj
        return "unstructured", None
    except (json.JSONDecodeError, ValueError):
        return "unstructured", None


def _collect_text(parsed: dict) -> str:
    parts: list[str] = []
    txt = parsed.get("text")
    if isinstance(txt, str):
        parts.append(txt)
    result = parsed.get("result")
    if isinstance(result, str):
        parts.append(result)
    # Fallback: stringify entire blob so prose paths nested elsewhere still match.
    try:
        parts.append(json.dumps(parsed))
    except (TypeError, ValueError):
        pass
    return "\n".join(parts)


def _normalize_paths(paths: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for p in paths:
        norm = os.path.normpath(p) if os.sep == "\\" else p
        if norm not in seen:
            out.append(norm)
            seen.add(norm)
    return out


def build_verdict(
    shape: str, parsed: Optional[dict], raw: str, repo_root: str
) -> dict:
    tool_uses: Optional[int] = None
    claimed: list[str] = []
    text_blob = raw

    if shape == "structured" and parsed is not None:
        usage = parsed.get("usage")
        if isinstance(usage, dict) and usage.get("tool_uses") is not None:
            try:
                tool_uses = int(usage["tool_uses"])
            except (TypeError, ValueError):
                tool_uses = None
        text_blob = _collect_text(parsed)
        for key in ("files_created", "files_modified"):
            arr = parsed.get(key)
            if isinstance(arr, list):
                for item in arr:
                    if isinstance(item, str) and item:
                        claimed.append(item)
        claimed.extend(extract_claimed_paths(text_blob))
    else:
        claimed.extend(extract_claimed_paths(raw))

    claimed = _normalize_paths(claimed)
    missing = verify_files_exist(claimed, repo_root)
    fab, reason = compute_fabrication_warning(text_blob, tool_uses)
    fail = bool(missing) or fab
    return {
        "verdict": "fail" if fail else "pass",
        "claimed_files_total": len(claimed),
        "claimed_files": claimed,
        "missing_files": missing,
        "tool_uses": tool_uses,
        "fabrication_warning": fab,
        "fabrication_reason": reason,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify subagent completion claims against filesystem state."
    )
    parser.add_argument("--input", default="-", help="Input file or '-' for stdin.")
    parser.add_argument(
        "--repo-root", default=os.getcwd(), help="Base directory for relative paths."
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress stderr summary.")
    args = parser.parse_args(argv)

    if args.input in ("-", "", None):
        raw_bytes = sys.stdin.buffer.read()
    else:
        with open(args.input, "rb") as f:
            raw_bytes = f.read()
    raw = raw_bytes.decode("utf-8", errors="replace")

    shape, parsed = parse_payload(raw)
    verdict = build_verdict(shape, parsed, raw, args.repo_root)

    sys.stdout.write(json.dumps(verdict))
    sys.stdout.write("\n")
    sys.stdout.flush()

    if not args.quiet:
        sys.stderr.write(
            "[CLAIMS-VERIFY] verdict={v} missing={m} fabrication={f}\n".format(
                v=verdict["verdict"],
                m=len(verdict["missing_files"]),
                f=verdict["fabrication_warning"],
            )
        )
        sys.stderr.flush()

    return 0 if verdict["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
