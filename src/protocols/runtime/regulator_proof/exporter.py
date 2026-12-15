"""
Regulator Proof Exporter — WQ-290.

Exports a RegulatorProofArtifact to JSON (primary) and PDF formats.
The JSON export is self-contained and can be stored externally or transmitted
to third parties. Verification can be performed offline using the exported JSON.

Design: JSON-first, PDF-optional (for human-readable audit reports).
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .schema import RegulatorProofArtifact


# ---------------------------------------------------------------------------
# JSON Export
# ---------------------------------------------------------------------------

def export_proof_to_json(
    proof: RegulatorProofArtifact,
    output_path: Path | str,
    include_content_hash: bool = True,
) -> Path:
    """
    Export a RegulatorProofArtifact to a JSON file.

    The JSON file is self-contained and can be independently verified.

    Args:
        proof:                 RegulatorProofArtifact to export.
        output_path:           Destination path for the JSON file.
        include_content_hash: If True, adds a content_hash field for
                              signature-optional verification.

    Returns:
        Path to the exported JSON file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    proof_dict = proof.to_dict()

    if include_content_hash:
        from .schema import compute_proof_content_hash
        proof_dict["content_hash"] = compute_proof_content_hash(proof.to_dict())

    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(proof_dict, fh, indent=2, ensure_ascii=True)
        fh.write("\n")

    return output_path


def export_proof(
    proof: RegulatorProofArtifact,
    output_dir: Path | str | None = None,
    include_content_hash: bool = True,
) -> tuple[Path, dict[str, Any]]:
    """
    Export a RegulatorProofArtifact as a self-contained bundle.

    Bundle structure:
      regulator_proof_{admissibility_id}.json  — the full proof as JSON
      manifest.json                              — export metadata

    Args:
        proof:                RegulatorProofArtifact to export.
        output_dir:          Directory for output files. Defaults to runtime_state/.
        include_content_hash: If True, adds content_hash to the proof JSON.

    Returns:
        (path to the proof JSON file, manifest dict)
    """
    if output_dir is None:
        output_dir = Path("runtime_state")
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Export proof JSON
    proof_path = output_dir / f"regulator_proof_{proof.admissibility_id}.json"
    export_proof_to_json(proof, proof_path, include_content_hash=include_content_hash)

    # Build manifest
    manifest: dict[str, Any] = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": "Orin runtime",
        "admissibility_id": proof.admissibility_id,
        "proof_version": "1.0",
        "signature_algorithm": proof.algorithm,
        "decision_count": len(proof.decision_artifacts),
        "custody_chain_length": len(proof.custody_chain),
        "verification_method": (
            "Ed25519 signature + SHA-256 content hash. "
            "Verification key: context/keys/orin-decision-artifact-verification.pub"
        ),
        "content_hash_included": include_content_hash,
    }

    # Write manifest
    manifest_path = output_dir / f"regulator_proof_{proof.admissibility_id}_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=True)
        fh.write("\n")

    return proof_path, manifest


# ---------------------------------------------------------------------------
# PDF Export (optional human-readable format)
# ---------------------------------------------------------------------------

_REPORTLAB_AVAILABLE: bool | None = None


def _reportlab_available() -> bool:
    global _REPORTLAB_AVAILABLE
    if _REPORTLAB_AVAILABLE is None:
        try:
            import reportlab  # noqa: F401
            _REPORTLAB_AVAILABLE = True
        except Exception:
            _REPORTLAB_AVAILABLE = False
    return _REPORTLAB_AVAILABLE


def export_proof_to_pdf(
    proof: RegulatorProofArtifact,
    output_path: Path | str,
) -> Path:
    """
    Export a RegulatorProofArtifact to a PDF file.

    Requires reportlab to be installed. If not available, falls back to
    exporting a plain-text representation.

    Args:
        proof:       RegulatorProofArtifact to export.
        output_path: Destination path for the PDF file.

    Returns:
        Path to the exported PDF file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if _reportlab_available():
        return _export_proof_to_pdf_real(proof, output_path)
    else:
        return _export_proof_fallback(proof, output_path)


def _export_proof_to_pdf_real(
    proof: RegulatorProofArtifact,
    output_path: Path,
) -> Path:
    """Export to PDF using reportlab."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    doc = SimpleDocTemplate(str(output_path), pagesize=letter,
                            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    heading_style = styles["Heading2"]
    body_style = styles["BodyText"]

    story: list = []

    # Title
    story.append(Paragraph(
        "FORMAL ADMISSIBILITY PROOF ARTIFACT",
        title_style,
    ))
    story.append(Spacer(1, 0.2 * inch))

    # Summary block
    story.append(Paragraph(f"<b>Admissibility ID:</b> {proof.admissibility_id}", body_style))
    story.append(Paragraph(f"<b>Generated:</b> {proof.generated_at}", body_style))
    story.append(Paragraph(f"<b>Regulatory Framework:</b> {proof.regulatory_framework}", body_style))
    story.append(Paragraph(f"<b>Proof Version:</b> {proof.proof_version}", body_style))
    story.append(Paragraph(f"<b>Algorithm:</b> {proof.algorithm}", body_style))
    story.append(Spacer(1, 0.15 * inch))

    # Decision artifacts
    story.append(Paragraph("Decision Artifacts", heading_style))
    for did in proof.decision_artifacts:
        story.append(Paragraph(f"  - {did}", body_style))
    story.append(Spacer(1, 0.15 * inch))

    # Submission metadata
    story.append(Paragraph("Submission Metadata", heading_style))
    for k, v in proof.submission_metadata.items():
        story.append(Paragraph(f"  <b>{k}:</b> {v}", body_style))
    story.append(Spacer(1, 0.15 * inch))

    # Replay evidence
    story.append(Paragraph("Replay Evidence", heading_style))
    re = proof.replay_evidence
    if re.replay_available:
        story.append(Paragraph("  <b>Replay Available:</b> Yes", body_style))
        story.append(Paragraph(f"  <b>Matched:</b> {re.matched}", body_style))
        story.append(Paragraph(f"  <b>Hash Verified:</b> {re.hash_verified}", body_style))
        story.append(Paragraph(f"  <b>Original Decision:</b> {re.original_decision}", body_style))
        story.append(Paragraph(f"  <b>Replay Decision:</b> {re.replay_decision}", body_style))
    else:
        story.append(Paragraph("  <b>Replay Available:</b> No (supply packet_hash + decision to enable)", body_style))
    story.append(Spacer(1, 0.15 * inch))

    # Custody chain
    story.append(Paragraph("Chain of Custody", heading_style))
    story.append(Paragraph(f"  <b>Custody Chain Hash:</b> {proof.custody_chain_hash}", body_style))
    for i, event in enumerate(proof.custody_chain):
        story.append(Paragraph(
            f"  [{i}] {event.occurred_at} | {event.actor} | {event.action}",
            body_style,
        ))
    story.append(Spacer(1, 0.15 * inch))

    # Signature
    story.append(Paragraph("Cryptographic Proof", heading_style))
    story.append(Paragraph(f"  <b>Algorithm:</b> {proof.algorithm}", body_style))
    story.append(Paragraph(f"  <b>Signature:</b> {proof.signature[:32]}...", body_style))
    story.append(Paragraph(
        "  <b>Verification:</b> Key: context/keys/orin-decision-artifact-verification.pub",
        body_style,
    ))

    doc.build(story)
    return output_path


def _export_proof_fallback(
    proof: RegulatorProofArtifact,
    output_path: Path,
) -> Path:
    """
    Fallback text export when reportlab is not available.

    Writes a plain-text representation to the output_path (with .txt extension).
    """
    text = export_proof_to_pdf_text(proof)
    txt_path = output_path.with_suffix(".txt")
    txt_path.write_text(text, encoding="utf-8")
    return txt_path


def export_proof_to_pdf_text(proof: RegulatorProofArtifact) -> str:
    """
    Generate a human-readable plain-text representation of a proof artifact.

    This is a text-only export suitable for PDF conversion by an external tool.
    Does not produce actual PDF bytes.

    Args:
        proof: RegulatorProofArtifact to render.

    Returns:
        Plain-text multi-line string.
    """
    rule_set_lines = "\n".join(f"  - {did}" for did in proof.decision_artifacts)

    meta_lines = "\n".join(
        f"  - {k}: {v}" for k, v in proof.submission_metadata.items()
    )

    custody_lines = "\n".join(
        f"  [{i}] {e.occurred_at} | {e.actor} | {e.action} | sig={e.signature[:16]}..."
        for i, e in enumerate(proof.custody_chain)
    )

    re = proof.replay_evidence
    if re.replay_available:
        replay_lines = (
            f"  Replay Available: Yes\n"
            f"  Matched: {re.matched}\n"
            f"  Hash Verified: {re.hash_verified}\n"
            f"  Original Decision: {re.original_decision}\n"
            f"  Replay Decision: {re.replay_decision}\n"
            f"  Mismatch Reason: {re.mismatch_reason or 'N/A'}\n"
            f"  Criteria Versions: {re.criteria_versions}"
        )
    else:
        replay_lines = "  Replay Available: No (supply packet_hash + decision to enable)"

    return f"""
================================================================================
              FORMAL ADMISSIBILITY PROOF ARTIFACT
                     WQ-290 — Regulator Export
================================================================================

Admissibility ID:    {proof.admissibility_id}
Generated:           {proof.generated_at}
Regulatory Framework: {proof.regulatory_framework}
Proof Version:       {proof.proof_version}
Algorithm:           {proof.algorithm}

--------------------------------------------------------------------------------
                        DECISION ARTIFACTS
--------------------------------------------------------------------------------
{rule_set_lines}

--------------------------------------------------------------------------------
                      SUBMISSION METADATA
--------------------------------------------------------------------------------
{meta_lines}

--------------------------------------------------------------------------------
                         REPLAY EVIDENCE
--------------------------------------------------------------------------------
{replay_lines}

--------------------------------------------------------------------------------
                        CHAIN OF CUSTODY
--------------------------------------------------------------------------------
Custody Chain Hash:  {proof.custody_chain_hash}
{custody_lines}

--------------------------------------------------------------------------------
                    CRYPTOGRAPHIC PROOF
--------------------------------------------------------------------------------
Algorithm:           {proof.algorithm}
Signature:           {proof.signature}

Verification:
  Key:  context/keys/orin-decision-artifact-verification.pub
  Note: Tampering invalidates the Ed25519 signature above.

================================================================================
              [End of Formal Admissibility Proof Artifact]
================================================================================
""".strip()


# ---------------------------------------------------------------------------
# Batch export
# ---------------------------------------------------------------------------

def export_all_proofs(
    proofs: list[RegulatorProofArtifact],
    output_dir: Path | str,
) -> list[Path]:
    """
    Export a list of proofs to individual JSON files.

    Args:
        proofs:    List of RegulatorProofArtifact to export.
        output_dir: Directory for output files.

    Returns:
        List of paths to the exported JSON files.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    for proof in proofs:
        path, _ = export_proof(proof, output_dir=output_dir)
        paths.append(path)

    return paths
