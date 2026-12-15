"""
Decision Artifact Exporter — WQ-291.

Exports a CanonicalDecisionArtifact to JSON (primary) and PDF (optional) formats.
The JSON export is self-contained and can be stored externally or transmitted
to third parties. Verification can be performed offline using the exported JSON.

Design: JSON-first, PDF-optional (for human-readable audit reports).
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .schema import CanonicalDecisionArtifact


# ---------------------------------------------------------------------------
# JSON Export
# ---------------------------------------------------------------------------

def export_artifact_to_json(
    artifact: CanonicalDecisionArtifact,
    output_path: Path | str,
    include_content_hash: bool = True,
) -> Path:
    """
    Export a CanonicalDecisionArtifact to a JSON file.

    The JSON file is self-contained and can be independently verified.
    Optionally includes a computed content_hash field for verification
    without signature check.

    Args:
        artifact:         CanonicalDecisionArtifact to export.
        output_path:     Destination path for the JSON file.
        include_content_hash: If True, adds a content_hash field computed
                              over the artifact (excluding signature) for
                              signature-optional verification.

    Returns:
        Path to the exported JSON file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    artifact_dict = artifact.to_dict()

    if include_content_hash:
        from .schema import compute_artifact_content_hash
        artifact_dict["content_hash"] = compute_artifact_content_hash(artifact.to_dict())

    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(artifact_dict, fh, indent=2, ensure_ascii=True)
        fh.write("\n")

    return output_path


# ---------------------------------------------------------------------------
# Export Bundle (JSON + metadata)
# ---------------------------------------------------------------------------

def export_artifact(
    artifact: CanonicalDecisionArtifact,
    output_dir: Path | str | None = None,
    include_content_hash: bool = True,
) -> tuple[Path, dict[str, Any]]:
    """
    Export a CanonicalDecisionArtifact as a self-contained bundle.

    Bundle structure:
      decision_artifact.json   — the full artifact as JSON
      manifest.json            — export metadata (timestamp, generator, etc.)

    Args:
        artifact:              CanonicalDecisionArtifact to export.
        output_dir:            Directory for output files. Defaults to runtime_state/.
        include_content_hash: If True, adds content_hash to the artifact JSON.

    Returns:
        (path to the artifact JSON file, manifest dict)
    """
    if output_dir is None:
        output_dir = Path("runtime_state")
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Export artifact JSON
    artifact_path = output_dir / f"decision_artifact_{artifact.decision_id}.json"
    export_artifact_to_json(artifact, artifact_path, include_content_hash=include_content_hash)

    # Build manifest
    manifest = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": "Orin runtime",
        "decision_id": artifact.decision_id,
        "artifact_version": "1.0",
        "signature_algorithm": artifact.algorithm,
        "verification_method": (
            "Ed25519 signature + SHA-256 content hash. "
            "Verification key: context/keys/orin-decision-artifact-verification.pub"
        ),
        "content_hash_included": include_content_hash,
    }

    # Write manifest
    manifest_path = output_dir / f"decision_artifact_{artifact.decision_id}_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=True)
        fh.write("\n")

    return artifact_path, manifest


# ---------------------------------------------------------------------------
# PDF Export (optional human-readable format)
# ---------------------------------------------------------------------------

def export_artifact_to_pdf_text(
    artifact: CanonicalDecisionArtifact,
) -> str:
    """
    Generate a human-readable plain-text representation of an artifact.

    This is a text-only export suitable for PDF conversion by an external tool.
    Does not produce actual PDF bytes.

    Args:
        artifact: CanonicalDecisionArtifact to render.

    Returns:
        Plain-text multi-line string suitable for PDF conversion.
    """
    rule_set_lines = "\n".join(
        f"  - Rule: {r['rule_id']}, Version: {r['version']}"
        for r in artifact.rule_set
    )

    meta_lines = "\n".join(
        f"  - {k}: {v}"
        for k, v in artifact.execution_metadata.items()
    )

    artifact_meta_lines = "\n".join(
        f"  - {k}: {v}"
        for k, v in artifact.artifact_metadata.items()
    )

    return f"""
================================================================================
              CANONICAL DECISION ARTIFACT
================================================================================

Artifact ID:     {artifact.decision_id}
Generated:       {artifact.timestamp}
Decision:        {artifact.decision}

--------------------------------------------------------------------------------
                              INPUT HASH
--------------------------------------------------------------------------------
{artifact.input_hash}

--------------------------------------------------------------------------------
                           RULE SET ({len(artifact.rule_set)} rules)
--------------------------------------------------------------------------------
{rule_set_lines}

--------------------------------------------------------------------------------
                            TRACE HASH
--------------------------------------------------------------------------------
{artifact.trace_hash}

--------------------------------------------------------------------------------
                      EXECUTION METADATA
--------------------------------------------------------------------------------
{meta_lines}

--------------------------------------------------------------------------------
                       ARTIFACT METADATA
--------------------------------------------------------------------------------
{artifact_meta_lines}

--------------------------------------------------------------------------------
                         CRYPTOGRAPHIC PROOF
--------------------------------------------------------------------------------
Algorithm:       {artifact.algorithm}
Signature:       {artifact.signature}

Verification:
  Key:  context/keys/orin-decision-artifact-verification.pub
  Note: Tampering invalidates the Ed25519 signature above.

================================================================================
              [End of Canonical Decision Artifact]
================================================================================
""".strip()


# ---------------------------------------------------------------------------
# Batch export utility
# ---------------------------------------------------------------------------

def export_all_artifacts(
    artifacts: list[CanonicalDecisionArtifact],
    output_dir: Path | str,
) -> list[Path]:
    """
    Export a list of artifacts to individual JSON files.

    Args:
        artifacts: List of CanonicalDecisionArtifact to export.
        output_dir: Directory for output files.

    Returns:
        List of paths to the exported JSON files.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    for artifact in artifacts:
        path, _ = export_artifact(artifact, output_dir=output_dir)
        paths.append(path)

    return paths