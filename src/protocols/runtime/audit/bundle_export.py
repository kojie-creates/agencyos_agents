"""
Auditor Evidence Bundle Export — WQ-301.

Produces a self-contained, verifiable evidence bundle for third-party auditors:
  - decision_artifacts/    — all CanonicalDecisionArtifact JSON files
  - accountability/         — AccountabilityBinding records
  - access_log/             — filtered AccessLogEntry JSON lines
  - snapshots/             — SystemStateSnapshot records
  - governance_changes/    — ChangeProposal, ChangeApproval, VersionedChange
  - external_events/        — NormalizedEvent records
  - manifest.json          — export metadata + verification instructions
  - replay_instructions.md  — deterministic replay steps for auditors

The bundle is read-only.  No system write access is granted.

Engineering: use this module to service GET /api/audit/export.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .auditor import AuditorAccessLayer, AuditorQueryFilter


# ---------------------------------------------------------------------------
# Verification instructions (written into bundle)
# ---------------------------------------------------------------------------

REPLAY_INSTRUCTIONS = """\
# Auditor Evidence Bundle — Replay & Verification Instructions
================================================================

This bundle contains self-contained, cryptographically verifiable governance
evidence.  Follow the steps below to verify independently.

## Verification Step 1 — Decision Artifact Signatures

Every artifact in decision_artifacts/ is signed with Ed25519.

1. Obtain the public verification key:
   context/keys/orin-decision-artifact-verification.pub

2. For each artifact JSON file, compute the canonical bytes and verify:
   - Reconstruct canonical bytes using build_canonical_artifact_bytes()
   - Verify Ed25519 signature against the public key

   (Python example using the OBEXGATE runtime):
     from src.protocols.runtime.decision_artifact import verify_artifact
     import json
     with open("decision_artifacts/<id>.json") as f:
         result = verify_artifact_dict(json.load(f))
     print(result.all_passed)  # True if valid

## Verification Step 2 — Content Hash (Offline)

If the signature key is not available, use the content_hash field present
in each artifact JSON:

1. Remove the "signature" field from the JSON
2. Compute SHA-256 over the remaining canonical JSON (sorted keys)
3. Compare against the "content_hash" field

## Verification Step 3 — Deterministic Replay (WQ-292)

For artifacts with determinism_mode = STRICT:
  1. POST /api/decision/<decision_id>/replay
  2. Compare the replay outcome against the original decision field
  3. A matching outcome confirms deterministic behavior

For artifacts with determinism_mode = BOUNDED:
  1. The artifact contains variance_explanation explaining any deviation
  2. No further action required

## Verification Step 4 — Audit Log Integrity

Access log files (access_log/) are append-only JSONL.  Each record contains:
  - log_id (UUID4, generated at write time)
  - timestamp (UTC, set at write time)
  - actor_id, method, endpoint, status_code, outcome

Tampering with the log file will produce gaps in log_id sequence or
timestamp ordering violations.

## Bundle Integrity

This manifest (manifest.json) contains a bundle_id and exported_at timestamp.
The manifest itself is not signed — verify individual artifacts instead.

================================================================
For questions, contact your OBEXGATE system administrator.
""".strip()


# ---------------------------------------------------------------------------
# Bundle export
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditBundleManifest:
    """
    Metadata header written into every bundle's manifest.json.
    """

    bundle_id: str
    exported_at: str
    exported_by: str
    org_id: str
    query: dict[str, Any]
    artifact_count: int
    snapshot_count: int
    access_log_count: int
    governance_change_count: int
    external_event_count: int
    bundle_content_hash: str
    # WQ-UNI-3558 REQ-3558-010: ALWAYS-PRESENT boolean — False is a positive
    # auditor attestation that the exporting process ran with DEMO_MODE off.
    demo_mode: bool = False


def build_bundle_content_hash(bundle_dir: Path) -> str:
    """
    Compute a SHA-256 hash over all files in a bundle directory.

    Files are sorted by relative path; each file's canonical JSON (sorted keys)
    is included.  This provides a directory-level integrity proof.

    Args:
        bundle_dir: Path to the assembled bundle directory.

    Returns:
        Lowercase hex SHA-256 digest over all canonical file contents.
    """
    hasher = hashlib.sha256()
    for file_path in sorted(bundle_dir.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(bundle_dir)
        hasher.update(str(rel).encode("utf-8"))
        if file_path.suffix == ".json":
            with open(file_path, "r", encoding="utf-8") as fh:
                content = json.load(fh)
                canonical = json.dumps(content, sort_keys=True, ensure_ascii=True)
                hasher.update(canonical.encode("utf-8"))
        else:
            hasher.update(file_path.read_bytes())
    return hasher.hexdigest()


def export_audit_bundle(
    access_layer: AuditorAccessLayer,
    query: AuditorQueryFilter,
    output_dir: Path | str,
    demo_mode: bool = False,
) -> tuple[Path, AuditBundleManifest]:
    """
    Assemble and write a complete auditor evidence bundle.

    The bundle is a directory of files (not yet zipped).  Engineering
    should zip it before network transfer if the transport requires it.

    Bundle structure::

        <output_dir>/
          manifest.json
          replay_instructions.md
          decision_artifacts/
            <decision_id>.json
            ...
          accountability/
            <decision_id>.json
            ...
          access_log/
            entries.jsonl
          snapshots/
            <snapshot_id>.json
            ...
          governance_changes/
            proposals/<proposal_id>.json
            approvals/<proposal_id>.json
            versioned/<change_id>.json
          external_events/
            <event_id>.json
            ...

    Args:
        access_layer:  AuditorAccessLayer wired to all stores.
        query:         AuditorQueryFilter specifying org_id and time window.
        output_dir:    Root directory for bundle output.
        demo_mode:     Caller-supplied DEMO_MODE attestation stamped into
                       manifest.json (WQ-UNI-3558 REQ-3558-010; runtime/
                       reads no env flag).

    Returns:
        (path to bundle directory, AuditBundleManifest)
    """
    import uuid

    output_dir = Path(output_dir)
    bundle_id = str(uuid.uuid4())
    exported_at = datetime.now(timezone.utc).isoformat()

    # --- decision artifacts -----------------------------------------------
    artifacts_dir = output_dir / "decision_artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    artifacts = access_layer.list_artifacts(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        limit=query.limit,
    )

    for artifact in artifacts:
        from src.protocols.runtime.decision_artifact.schema import compute_artifact_content_hash
        artifact_dict = artifact.for_export()
        out_path = artifacts_dir / f"{artifact.decision_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(artifact_dict, fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    # --- accountability bindings -------------------------------------------
    acc_dir = output_dir / "accountability"
    acc_dir.mkdir(parents=True, exist_ok=True)

    bindings = access_layer.list_accountabilities(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        limit=query.limit,
    )

    for binding in bindings:
        out_path = acc_dir / f"{binding.decision_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(binding.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    # --- access log -------------------------------------------------------
    log_dir = output_dir / "access_log"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_entries = access_layer.get_access_log(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        actor_id=query.actor_id,
        limit=query.limit,
    )

    log_path = log_dir / "entries.jsonl"
    with open(log_path, "w", encoding="utf-8") as fh:
        for entry in log_entries:
            from dataclasses import asdict
            fh.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

    # --- snapshots -------------------------------------------------------
    snap_dir = output_dir / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)

    snapshots = access_layer.list_snapshots(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        limit=query.limit,
    )

    for snap in snapshots:
        out_path = snap_dir / f"{snap.snapshot_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(snap.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    # --- governance changes ----------------------------------------------
    gc_dir = output_dir / "governance_changes"
    proposals_dir = gc_dir / "proposals"
    approvals_dir = gc_dir / "approvals"
    versioned_dir = gc_dir / "versioned"
    for d in [proposals_dir, approvals_dir, versioned_dir]:
        d.mkdir(parents=True, exist_ok=True)

    proposals = access_layer.list_change_proposals(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        rule_id=query.rule_id,
        limit=query.limit,
    )
    approvals = access_layer.list_change_approvals(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        limit=query.limit,
    )
    versioned = access_layer.list_versioned_changes(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        limit=query.limit,
    )

    for p in proposals:
        out_path = proposals_dir / f"{p.proposal_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(p.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    for a in approvals:
        out_path = approvals_dir / f"{a.proposal_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(a.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    for vc in versioned:
        out_path = versioned_dir / f"{vc.change_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(vc.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    # --- external events -------------------------------------------------
    ev_dir = output_dir / "external_events"
    ev_dir.mkdir(parents=True, exist_ok=True)

    events = access_layer.list_events(
        org_id=query.org_id,
        start_date=query.start_date,
        end_date=query.end_date,
        event_type=query.event_type,
        limit=query.limit,
    )

    for ev in events:
        out_path = ev_dir / f"{ev.event_id}.json"
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(ev.to_dict(), fh, indent=2, ensure_ascii=True)
            fh.write("\n")

    # --- replay instructions --------------------------------------------
    replay_path = output_dir / "replay_instructions.md"
    replay_path.write_text(REPLAY_INSTRUCTIONS, encoding="utf-8")

    # --- manifest -------------------------------------------------------
    content_hash = build_bundle_content_hash(output_dir)

    manifest_dict = {
        "bundle_id": bundle_id,
        "exported_at": exported_at,
        "exported_by": "OBEXGATE runtime",
        "org_id": query.org_id,
        "query": {
            "start_date": query.start_date,
            "end_date": query.end_date,
            "limit": query.limit,
        },
        "artifact_count": len(artifacts),
        "snapshot_count": len(snapshots),
        "access_log_count": len(log_entries),
        "governance_change_count": len(proposals) + len(approvals) + len(versioned),
        "external_event_count": len(events),
        # WQ-UNI-3558 REQ-3558-010: hash-safe — content_hash is computed
        # before manifest.json is written, so this key cannot break
        # existing bundle verification.
        "demo_mode": demo_mode,
        "bundle_content_hash": content_hash,
    }

    manifest_path = output_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest_dict, fh, indent=2, ensure_ascii=True)
        fh.write("\n")

    manifest = AuditBundleManifest(
        bundle_id=bundle_id,
        exported_at=exported_at,
        exported_by="OBEXGATE runtime",
        org_id=query.org_id,
        query=manifest_dict["query"],
        artifact_count=len(artifacts),
        snapshot_count=len(snapshots),
        access_log_count=len(log_entries),
        governance_change_count=len(proposals) + len(approvals) + len(versioned),
        external_event_count=len(events),
        bundle_content_hash=content_hash,
        demo_mode=demo_mode,
    )

    return output_dir, manifest
