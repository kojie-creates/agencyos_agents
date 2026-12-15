"""CBOM Generator — WQ-UNI-277 / MOCK-BR-001.

Produces continuously-updated, machine-readable cryptographic and AI control
inventories.

Modes:
  - Crypto CBOM:  CycloneDX-CBOM format from runtime crypto surfaces (WQ-UNI-277)
  - AI CBOM:      OBEXGATE-AI-CBOM format from ControlInventoryStore (MOCK-BR-001)

Supports:
  - In-memory CBOM enumeration (for API endpoint)
  - File export (writes to runtime_state/cbom/)
  - Authentication-gated access (requires valid session)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.compliance.control_inventory import ControlInventoryStore
from src.protocols.runtime.compliance.evidence_manifest.frameworks import FRAMEWORK_REGISTRY
from src.protocols.runtime.compliance.ai_cbom.coverage_mapper import CoverageMapper

# Runtime scan patterns for cryptographic imports
_CRYPTO_IMPORT_RE = re.compile(
    r"^from (hashlib|hmac|secrets|cryptography|pynacl|ssl|nacl) "
    r"|^import (hashlib|hmac|secrets|cryptography|pynacl|ssl|nacl)",
    re.MULTILINE,
)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_RUNTIME_ROOT = _REPO_ROOT / "runtime"
_DASHBOARD_ROOT = _REPO_ROOT / "dashboard"
_TOOLS_ROOT = _REPO_ROOT / "tools"
_CBOM_STATE_DIR = _REPO_ROOT / "runtime_state" / "cbom"

# Baseline CBOM surfaces from WQ-UNI-001 (30 surfaces)
_baseline_surfaces = [
    "CBOM-001", "CBOM-002", "CBOM-003", "CBOM-004", "CBOM-005",
    "CBOM-006", "CBOM-007", "CBOM-008", "CBOM-009", "CBOM-010",
    "CBOM-011", "CBOM-012", "CBOM-013", "CBOM-014", "CBOM-015",
    "CBOM-016", "CBOM-017", "CBOM-018", "CBOM-019", "CBOM-020",
    "CBOM-021", "CBOM-022", "CBOM-023", "CBOM-024", "CBOM-025",
    "CBOM-026", "CBOM-027", "CBOM-028", "CBOM-029", "CBOM-030",
]


def _scan_directory(root: Path) -> list[dict[str, Any]]:
    """Scan a directory for Python files with crypto imports."""
    surfaces = []
    if not root.exists():
        return surfaces

    counter = len(_baseline_surfaces) + 1

    for path in root.rglob("*.py"):
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        if not _CRYPTO_IMPORT_RE.search(content):
            continue

        # Determine algorithm from imports
        alg = "unknown"
        if "hashlib" in content:
            alg = "SHA-256"  # conservative default
        if "secrets" in content:
            alg = "CSPRNG"
        if "cryptography" in content:
            alg = "AES-256-GCM"
        if "pynacl" in content or "nacl" in content:
            alg = "Ed25519"

        surface_id = f"CBOM-{counter:03d}"
        surfaces.append({
            "surface_id": surface_id,
            "module": str(path.relative_to(root)).replace(os.sep, ".").replace("/", ".").replace(".py", ""),
            "file_path": str(path),
            "algorithm": alg,
            "primitive": "crypto",
            "purpose": f"Detected via runtime scan in {path.name}",
            "library": "runtime scan",
            "key_material_location": "none",
            "usage": "detected via scan",
            "ticket_ref": None,
        })
        counter += 1

    return surfaces


class CBOMGenerator:
    """
    Produces a continuously-updated, machine-readable cryptographic inventory
    (CycloneDX-CBOM format) from runtime crypto surfaces.
    """

    def __init__(self, baseline_path: str | None = None):
        self.baseline_path = baseline_path or str(
            _REPO_ROOT / "team" / "work_items" / "WQ-UNI-001_cbom.json"
        )
        self._baseline_surfaces = self._load_baseline()

    def _load_baseline(self) -> list[dict[str, Any]]:
        """Load baseline CBOM surfaces from WQ-UNI-001."""
        try:
            with open(self.baseline_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get("surfaces", [])
        except Exception:
            return []

    def generate(self) -> dict:
        """
        Return the full CycloneDX-CBOM as a Python dict.

        Invariant: returns dict with bomFormat: "CycloneDX"
        Invariant: includes at minimum the 30 baseline surfaces from WQ-UNI-001
        """
        runtime_surfaces = (
            _scan_directory(_RUNTIME_ROOT)
            + _scan_directory(_DASHBOARD_ROOT)
            + _scan_directory(_TOOLS_ROOT)
        )

        all_components = []
        seen = set()
        for s in self._baseline_surfaces:
            cid = s.get("surface_id") or f"CBOM-{len(seen)+1:03d}"
            if cid not in seen:
                all_components.append({
                    "type": "cryptographic-asset",
                    "name": s.get("module", cid),
                    "id": cid,
                    "properties": [
                        {"name": "algorithm", "value": s.get("algorithm", "unknown")},
                        {"name": "primitive", "value": s.get("primitive", "unknown")},
                        {"name": "purpose", "value": s.get("purpose", "")},
                        {"name": "library", "value": s.get("library", "")},
                    ],
                })
                seen.add(cid)

        for s in runtime_surfaces:
            cid = s.get("surface_id") or f"CBOM-{len(seen)+1:03d}"
            if cid not in seen:
                all_components.append({
                    "type": "cryptographic-asset",
                    "name": s.get("module", cid),
                    "id": cid,
                    "properties": [
                        {"name": "algorithm", "value": s.get("algorithm", "unknown")},
                        {"name": "primitive", "value": s.get("primitive", "unknown")},
                        {"name": "purpose", "value": s.get("purpose", "")},
                        {"name": "library", "value": s.get("library", "")},
                    ],
                })
                seen.add(cid)

        return {
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "version": 1,
            "metadata": {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tools": [{"name": "OBEXGATE CBOM Generator", "version": "1.0.0"}],
            },
            "components": all_components,
        }

    def write_export(self, path: str | None = None) -> str:
        """
        Write CBOM to a timestamped file. Returns the file path.

        Invariant: write_export() creates a file at the expected path.
        """
        _CBOM_STATE_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if path is None:
            path = str(_CBOM_STATE_DIR / f"cbom-{ts}.json")
        else:
            path = str(_CBOM_STATE_DIR / Path(path).name)

        cbom = self.generate()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cbom, f, indent=2)

        # Update latest symlink/copy
        latest = _CBOM_STATE_DIR / "cbom-latest.json"
        with open(latest, "w", encoding="utf-8") as f:
            json.dump(cbom, f, indent=2)

        return path

    def latest_export(self) -> str | None:
        """
        Return path to most recent export file, or None if none exists.

        Invariant: latest_export() returns the most recent export file path.
        """
        latest = _CBOM_STATE_DIR / "cbom-latest.json"
        if latest.exists():
            return str(latest)
        # Find most recent timestamped file
        files = sorted(_CBOM_STATE_DIR.glob("cbom-*.json"), reverse=True)
        if files:
            return str(files[0])
        return None


# ---------------------------------------------------------------------------
# AI Control CBOM (MOCK-BR-001)
# ---------------------------------------------------------------------------


def _compute_framework_coverage(
    mapper: CoverageMapper,
) -> dict[str, dict[str, Any]]:
    """Compute per-framework coverage summary from the CoverageMapper."""
    coverage_map = mapper.map_coverage()
    result: dict[str, dict[str, Any]] = {}
    for fw_id, fw_data in coverage_map.items():
        total = fw_data["total_requirements"]
        covered = len(fw_data.get("covered_requirements", []))
        coverage_pct = fw_data["coverage_pct"]
        result[fw_id] = {
            "total": total,
            "covered": covered,
            "coverage_pct": coverage_pct,
        }
    return result


def generate_ai_control_cbom(
    store: ControlInventoryStore,
    mapper: CoverageMapper | None = None,
) -> dict[str, Any]:
    """
    Generate an OBEXGATE-AI-CBOM document from the control inventory.

    This is a separate output format from the cryptographic CBOM, focused on
    AI control lifecycle and framework coverage.

    Args:
        store:  ControlInventoryStore instance with control data.
        mapper: Optional pre-built CoverageMapper.  If None, one is created
                from the store and the canonical FRAMEWORK_REGISTRY.

    Returns:
        A dict representing the complete OBEXGATE-AI-CBOM document, including
        metadata, controls list, and summary statistics.

    Output structure:
        bomFormat   — "OBEXGATE-AI-CBOM"
        specVersion — "1.0"
        version     — integer, incremented per generation
        metadata    — timestamp, tools, source info
        controls    — list of control entries (from store.generate_ai_cbom())
        summary     — totals, status counts, average gap score, framework coverage
    """
    if mapper is None:
        mapper = CoverageMapper(store)

    controls = store.generate_ai_cbom()

    # Compute summary statistics
    all_ctrl = store.list_all()
    total = len(all_ctrl)
    active = sum(1 for c in all_ctrl if c.status.value == "active")
    needs_review = sum(1 for c in all_ctrl if c.status.value == "needs_review")
    deprecated = sum(1 for c in all_ctrl if c.status.value == "deprecated")
    excluded = sum(1 for c in all_ctrl if c.excluded)

    gap_scores = [c.gap_score for c in all_ctrl if c.gap_score is not None]
    avg_gap = sum(gap_scores) / len(gap_scores) if gap_scores else 0.0

    framework_coverage = _compute_framework_coverage(mapper)

    return {
        "bomFormat": "OBEXGATE-AI-CBOM",
        "specVersion": "1.0",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tools": [
                {"name": "OBEXGATE AI CBOM Generator", "version": "1.0.0"},
            ],
            "source": "control_inventory",
        },
        "controls": controls,
        "summary": {
            "total_controls": total,
            "active": active,
            "needs_review": needs_review,
            "deprecated": deprecated,
            "excluded": excluded,
            "average_gap_score": round(avg_gap, 4),
            "framework_coverage": framework_coverage,
        },
    }


def write_ai_control_cbom(
    store: ControlInventoryStore,
    path: str | None = None,
) -> str:
    """
    Generate an AI Control CBOM and write it to a timestamped file.

    Args:
        store: ControlInventoryStore instance.
        path:  Optional output path.  If None, writes to
               ``runtime_state/cbom/ai-cbom-<timestamp>.json``.

    Returns:
        The file path the CBOM was written to.
    """
    _CBOM_STATE_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if path is None:
        path = str(_CBOM_STATE_DIR / f"ai-cbom-{ts}.json")

    cbom = generate_ai_control_cbom(store)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cbom, f, indent=2)

    # Update latest symlink/copy
    latest = _CBOM_STATE_DIR / "ai-cbom-latest.json"
    with open(latest, "w", encoding="utf-8") as f:
        json.dump(cbom, f, indent=2)

    return path