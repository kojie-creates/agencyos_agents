"""
runtime/submission/_composition.py — WQ-326.

Internal section builders.  Each builder is read-only over its upstream
source: it copies / re-serialises material into the bundle directory and
returns a SectionRecord describing what was written.  A builder returns
None when its source is absent or empty — the manifest then omits the
section entirely.

Builders MUST NOT mutate any upstream store.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from src.protocols.runtime.submission.schema import SectionRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def section_content_hash(section_dir: Path) -> str:
    """
    SHA-256 over a section directory.

    Algorithm: sort all files under section_dir by POSIX-style relative path,
    join "<rel>\n<sha256>" lines, hash the result.
    """
    if not section_dir.exists():
        return hashlib.sha256(b"").hexdigest()

    parts: list[str] = []
    for file_path in sorted(section_dir.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(section_dir).as_posix()
        digest = _file_sha256(file_path)
        parts.append(f"{rel}\n{digest}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _count_files(section_dir: Path) -> int:
    if not section_dir.exists():
        return 0
    return sum(1 for p in section_dir.rglob("*") if p.is_file())


# ---------------------------------------------------------------------------
# Section builders
# ---------------------------------------------------------------------------

def build_auditor_bundle(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: dict with keys {"access_layer", "query"}.
      access_layer: runtime.audit.auditor.AuditorAccessLayer
      query:        runtime.audit.auditor.AuditorQueryFilter

    Delegates to runtime.audit.bundle_export.export_audit_bundle which
    writes a self-contained directory tree into `out`.
    """
    if not source:
        return None
    access_layer = source.get("access_layer")
    query = source.get("query")
    if access_layer is None or query is None:
        return None

    from src.protocols.runtime.audit.bundle_export import export_audit_bundle

    out.mkdir(parents=True, exist_ok=True)
    export_audit_bundle(access_layer=access_layer, query=query, output_dir=out)

    return SectionRecord(
        name="auditor_bundle",
        source_module="runtime.audit.bundle_export",
        path_in_archive="auditor_bundle",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )


def build_regulator_proofs(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: iterable of RegulatorProofArtifact.

    Each proof is exported via runtime.regulator_proof.exporter.export_proof
    into a per-proof subdirectory keyed by admissibility_id.
    """
    if not source:
        return None
    proofs = list(source)
    if not proofs:
        return None

    from src.protocols.runtime.regulator_proof.exporter import export_proof

    out.mkdir(parents=True, exist_ok=True)
    for proof in proofs:
        sub = out / proof.admissibility_id
        sub.mkdir(parents=True, exist_ok=True)
        export_proof(proof, output_dir=sub, include_content_hash=True)

    return SectionRecord(
        name="regulator_proofs",
        source_module="runtime.regulator_proof.exporter",
        path_in_archive="regulator_proofs",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )


def build_compliance_reports(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: iterable of runtime.audit.compliance_report.ComplianceReport.
    """
    if not source:
        return None
    reports = list(source)
    if not reports:
        return None

    from src.protocols.runtime.audit.compliance_report import export_report_json

    out.mkdir(parents=True, exist_ok=True)
    for report in reports:
        export_report_json(report, out / f"{report.report_id}.json")

    return SectionRecord(
        name="compliance_reports",
        source_module="runtime.audit.compliance_report",
        path_in_archive="compliance_reports",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )


def build_certification_chain(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: runtime.certification.hash_chain.HashChain instance.

    Copies the chain JSONL and head JSON into the bundle.  The HashChain
    public API does not expose a "list all records" method directly, so we
    read the underlying file paths the chain owns.  We rely only on the
    documented attributes _chain_path / _head_path being readable Paths;
    no upstream mutation occurs.
    """
    if source is None:
        return None
    chain = source
    chain_path = getattr(chain, "_chain_path", None)
    head_path = getattr(chain, "_head_path", None)
    if chain_path is None or head_path is None:
        return None
    if not Path(chain_path).exists() and not Path(head_path).exists():
        # Empty chain: nothing meaningful to certify.
        return None

    out.mkdir(parents=True, exist_ok=True)
    if Path(chain_path).exists():
        (out / "evidence_chain.jsonl").write_bytes(Path(chain_path).read_bytes())
    if Path(head_path).exists():
        (out / "chain_head.json").write_bytes(Path(head_path).read_bytes())

    return SectionRecord(
        name="certification_chain",
        source_module="runtime.certification.hash_chain",
        path_in_archive="certification_chain",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )


def build_rule_versions(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: runtime.rule_engine.version_store.RuleVersionStore.
    """
    if source is None:
        return None
    store = source
    list_ids = getattr(store, "list_rule_ids", None)
    get_history = getattr(store, "get_history", None)
    if list_ids is None or get_history is None:
        return None

    rule_ids = list(list_ids())
    if not rule_ids:
        return None

    out.mkdir(parents=True, exist_ok=True)

    # Aggregate dump — one JSON file per rule_id with full ordered history.
    for rule_id in rule_ids:
        history = get_history(rule_id)
        payload = []
        for entry in history:
            d = asdict(entry)
            # Enums → string for JSON portability.
            ls = d.get("lifecycle_state")
            if hasattr(ls, "value"):
                d["lifecycle_state"] = ls.value
            payload.append(d)
        # Sanitise rule_id for filesystem.
        safe_id = rule_id.replace("/", "_").replace("\\", "_")
        target = out / f"{safe_id}.json"
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True, ensure_ascii=True)
            fh.write("\n")

    return SectionRecord(
        name="rule_versions",
        source_module="runtime.rule_engine.version_store",
        path_in_archive="rule_versions",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )


def build_report_registry_index(out: Path, source: Any) -> Optional[SectionRecord]:
    """
    Source contract: runtime.report_registry.registry.ReportRegistry instance.
    """
    if source is None:
        return None
    registry = source
    all_method = getattr(registry, "all", None)
    if all_method is None:
        return None

    records = list(all_method())
    if not records:
        return None

    out.mkdir(parents=True, exist_ok=True)

    index = []
    for rec in records:
        gen_at = rec.generated_at
        if hasattr(gen_at, "isoformat"):
            gen_at = gen_at.isoformat()
        index.append({
            "report_id": rec.report_id,
            "generated_at": gen_at,
            "query_params": rec.query_params,
            "event_log_snapshot_ref": rec.event_log_snapshot_ref,
            "rule_version_set": list(rec.rule_version_set),
            "report_hash": rec.report_hash,
        })

    with open(out / "index.json", "w", encoding="utf-8") as fh:
        json.dump(
            {"schema_version": "1.0", "records": index},
            fh,
            indent=2,
            sort_keys=True,
            ensure_ascii=True,
        )
        fh.write("\n")

    return SectionRecord(
        name="report_registry_index",
        source_module="runtime.report_registry.registry",
        path_in_archive="report_registry_index",
        content_hash=section_content_hash(out),
        artifact_count=_count_files(out),
    )
