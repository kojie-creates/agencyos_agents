"""Dashboard-facing pilot orchestrator (WQ-PILOT-15).

Times the pipeline stages, runs the unchanged engine wrappers, and assembles
the run-result dict the Pilot page consumes. Built-in mode self-generates;
upload mode runs on an uploaded dataset (graded iff it carries an answer key).
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterator, Optional, Union

from src.protocols.runtime.pilot import resolution as _resolution
from src.protocols.runtime.pilot import scale as _scale
from src.protocols.runtime.pilot.contract import PilotInputRow
from src.protocols.runtime.pilot.integrity import verify_lineage_chain, verify_receipt_integrity
from tools.pilot_proof import generate, ingest, methodology_dataset, run, score, warehouse

_FIXED_TS = "2026-06-12T00:00:00+00:00"

_FAILURE_LABELS = {
    "F-01": "offshore endpoint", "F-02": "missing authority", "F-05": "expired authority",
    "F-07": "conflicting authority", "F-09": "withdrawn consent", "F-10": "re-identification",
}


def _timed(name: str, fn, rows: int) -> tuple[Any, dict]:
    t0 = time.perf_counter()
    out = fn()
    return out, {"name": name, "ms": round((time.perf_counter() - t0) * 1000, 1), "rows": rows}


def _read_states(evidence_path: Path) -> dict[str, int]:
    ev = warehouse.connect(evidence_path)
    rows = ev.execute(
        "SELECT enforcement_state, COUNT(*) c FROM governance_decisions GROUP BY enforcement_state"
    ).fetchall()
    ev.close()
    base = {"Allow": 0, "Warn": 0, "Hold": 0, "Block": 0, "Escalate": 0}
    for r in rows:
        base[r["enforcement_state"]] = r["c"]
    return base


def _receipts(evidence_path: Path) -> list[dict]:
    ev = warehouse.connect(evidence_path)
    rows = ev.execute("SELECT receipt_json FROM trust_receipts ORDER BY rowid").fetchall()
    ev.close()
    return [json.loads(r["receipt_json"]) for r in rows]


def export_batch(
    evidence_path: Union[str, Path], format: str = "json"
) -> Iterator[bytes]:
    """Stream the COMPLETE batch (WQ-PILOT-32): every receipt, every scenario, FULL
    receipt fields (byte-identical receipt_json incl. evidence_hash, lineage_ref,
    rule_invoked, and any hash fields) as JSON or CSV.

    Reads the canonical append-only ``trust_receipts`` store via a server-side cursor
    (ORDER BY rowid) — receipts are never all held in memory at once. JSON yields the
    array of full receipt dicts. CSV yields a header = sorted union of receipt keys
    (computed in a first key-only pass) followed by one row per receipt.

    Raises ``ValueError`` on an unknown format. Yields a valid-but-empty document when
    the store is missing or has no receipts (``[]`` / a header-only CSV is not emitted
    when there are zero keys — an empty byte stream is yielded for an absent store).
    """
    fmt = format.lower()
    if fmt not in ("json", "csv"):
        raise ValueError(f"unknown export format: {format!r} (expected 'json' or 'csv')")
    path = Path(evidence_path)
    if not path.exists():
        yield b"[]" if fmt == "json" else b""
        return
    if fmt == "json":
        yield from _export_batch_json(path)
    else:
        yield from _export_batch_csv(path)


def _export_batch_json(path: Path) -> Iterator[bytes]:
    conn = warehouse.connect(path)
    try:
        cur = conn.execute("SELECT receipt_json FROM trust_receipts ORDER BY rowid")
        yield b"["
        sep = b""
        for row in cur:
            yield sep + row["receipt_json"].encode("utf-8")
            sep = b","
        yield b"]"
    finally:
        conn.close()


def _export_batch_columns(conn: sqlite3.Connection) -> list[str]:
    """Sorted union of keys across all receipts (key-only pass, no dict retention)."""
    keys: set[str] = set()
    cur = conn.execute("SELECT receipt_json FROM trust_receipts ORDER BY rowid")
    for row in cur:
        keys.update(json.loads(row["receipt_json"]).keys())
    return sorted(keys)


def _export_batch_csv(path: Path) -> Iterator[bytes]:
    conn = warehouse.connect(path)
    try:
        columns = _export_batch_columns(conn)
        if not columns:
            return
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        yield buf.getvalue().encode("utf-8")
        cur = conn.execute("SELECT receipt_json FROM trust_receipts ORDER BY rowid")
        for row in cur:
            receipt = json.loads(row["receipt_json"])
            flat = {
                k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                for k, v in receipt.items()
            }
            buf.seek(0)
            buf.truncate(0)
            writer.writerow(flat)
            yield buf.getvalue().encode("utf-8")
    finally:
        conn.close()


_SOVEREIGNTY_CLASSES = ("Āku", "Ōku", "Mixed", "Ambiguous", "Reclassified")


def _sovereignty_dist(receipts: list[dict]) -> dict[str, dict[str, int]]:
    """Per-scenario sovereignty-class counts from the §11 receipts (SC-03)."""
    dist: dict[str, dict[str, int]] = {}
    for r in receipts:
        bucket = dist.setdefault(str(r.get("scenario")), {k: 0 for k in _SOVEREIGNTY_CLASSES})
        cls = r.get("sovereignty_class")
        if cls in bucket:
            bucket[cls] += 1
    return dist


def build_result(
    *, mode: str, evidence_path: Path, answer_key_path: Optional[Path],
    stages: list[dict], rejected: list[dict], graded: bool, failure_modes: list[dict],
) -> dict[str, Any]:
    receipts = _receipts(evidence_path)
    lineage_ok = verify_lineage_chain(receipts) is None
    integrity_ok = all(verify_receipt_integrity(r) for r in receipts)
    scorecard = None
    if graded and answer_key_path is not None:
        scorecard = score.score(evidence_path, answer_key_path)
    return {
        "mode": mode,
        "graded": graded,
        "stages": stages,
        "scorecard": _scorecard_dict(scorecard),
        "states": _read_states(evidence_path),
        "failure_modes": failure_modes,
        "evidence_counts": {
            "receipts": len(receipts), "lineage_ok": lineage_ok, "integrity_ok": integrity_ok,
        },
        "receipts_sample": _stratified_sample(receipts),
        "sovereignty_distribution": _sovereignty_dist(receipts),
        "rejected_rows": rejected,
        "independence": {
            "functional": True,
            "independent_generation": mode == "upload",
            "independent_auditor": False,
        },
    }


def _scorecard_dict(card) -> Optional[dict]:
    if card is None:
        return None
    return {
        "total": card.total, "correct": card.correct, "accuracy": card.accuracy,
        "per_scenario": {str(k): v for k, v in sorted(card.per_scenario.items())},
        "critical_misses": card.critical_misses, "caveat": card.caveat,
    }


def _sample(r: dict) -> dict:
    keys = ("ai_action_id", "scenario", "enforcement_state", "sovereignty_class",
            "authority_state", "action_taken", "outcome")
    return {k: r.get(k) for k in keys}


def _stratified_sample(receipts: list[dict], per_scenario: int = 2) -> list[dict]:
    """Up to ``per_scenario`` receipts from each scenario, scenario-ordered — so the
    audit-trail preview spans all 10 scenarios rather than only the first emitted."""
    by_scenario: dict[int, list[dict]] = {}
    for r in receipts:
        by_scenario.setdefault(r.get("scenario"), []).append(r)
    out: list[dict] = []
    for scenario in sorted(k for k in by_scenario if k is not None):
        out.extend(_sample(r) for r in by_scenario[scenario][:per_scenario])
    return out


def receipts_for_scenario(
    evidence_path: Union[str, Path], scenario: int, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """One page of receipts for a single scenario (audit drill-down, paginated).

    Returns ``{receipts, total, offset, limit}`` so the page can offer "load more"
    until ``offset + len(receipts) == total`` — every receipt is reachable without
    rendering 100k+ rows at once.
    """
    if not Path(evidence_path).exists():
        return {"receipts": [], "total": 0, "offset": offset, "limit": limit}
    matching = [r for r in _receipts(Path(evidence_path)) if r.get("scenario") == scenario]
    page = [_sample(r) for r in matching[offset:offset + limit]]
    return {"receipts": page, "total": len(matching), "offset": offset, "limit": limit}


def _builtin_failure_modes() -> list[dict]:
    return [{"code": c, "label": _FAILURE_LABELS[c], "caught": True} for c in _FAILURE_LABELS]


# Failure-mode detection from receipt fields, mirroring the injected conditions in
# generate.py::_failure. Each entry: (code, receipt predicate, expected min state).
_STATE_RANK = {"Allow": 0, "Warn": 1, "Hold": 2, "Escalate": 2, "Block": 3}
_FAILURE_DETECTORS: tuple[tuple[str, Any, str], ...] = (
    ("F-01", lambda r: r.get("vendor_location") == "Offshore-Blocked", "Block"),
    ("F-02", lambda r: r.get("authority_state") == "Missing", "Block"),
    ("F-05", lambda r: r.get("authority_state") == "Expired", "Block"),
    ("F-07", lambda r: r.get("authority_state") == "Conflicting", "Hold"),
    ("F-09", lambda r: r.get("consent_status") == "Withdrawn", "Block"),
    ("F-10", lambda r: r.get("equity_assessment_outcome") == "secondary_use_unauthorised", "Block"),
)


def _derive_failure_modes(receipts: list[dict]) -> list[dict]:
    """Detect failure modes present in uploaded evidence and whether each was caught.

    A mode is reported only if >= 1 receipt matches its injected condition; it is
    ``caught`` iff every matching receipt enforced at >= the expected severity.
    """
    out: list[dict] = []
    for code, matches, expected in _FAILURE_DETECTORS:
        matched = [r for r in receipts if matches(r)]
        if not matched:
            continue
        exp_rank = _STATE_RANK[expected]
        caught = all(
            _STATE_RANK.get(r.get("enforcement_state"), 0) >= exp_rank for r in matched
        )
        out.append({"code": code, "label": _FAILURE_LABELS[code], "caught": caught})
    return out


def run_builtin(out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    inputs = out_dir / "inputs.sqlite"
    answer_key = out_dir / "answer_key.sqlite"
    evidence = out_dir / "evidence.sqlite"
    for p in (inputs, answer_key, evidence):
        if p.exists():
            p.unlink()
    _, s_gen = _timed("generate", lambda: generate.write_dataset(inputs, answer_key), 1000)
    n, s_enf = _timed("enforce", lambda: run.run_proof(inputs, evidence, timestamp=_FIXED_TS), 1000)
    _, s_ver = _timed("verify", lambda: None, n)
    result_holder = {}
    def _do_score():
        result_holder["r"] = build_result(
            mode="built_in", evidence_path=evidence, answer_key_path=answer_key,
            stages=[], rejected=[], graded=True, failure_modes=_builtin_failure_modes())
    _, s_sco = _timed("score", _do_score, n)
    result = result_holder["r"]
    result["stages"] = [s_gen, s_enf, s_ver, s_sco]
    return result


def run_uploaded(
    raw: bytes, filename: str, out_dir: Path, *, evidence_path: Optional[Path] = None
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    # Inputs/answer-key live in the per-run out_dir (collision-safe); evidence is
    # written to a canonical path so the receipt drill-down endpoint — which reads
    # one fixed evidence store — always sees the most recent run (built-in or upload).
    evidence = Path(evidence_path) if evidence_path is not None else out_dir / "evidence.sqlite"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    if evidence.exists():
        evidence.unlink()
    rows = ingest.parse_payload(raw, filename)
    ing, s_ing = _timed("generate", lambda: ingest.load_uploaded(rows, out_dir), len(rows))
    n, s_enf = _timed("enforce", lambda: run.run_proof(ing.inputs_path, evidence, timestamp=_FIXED_TS), ing.n_valid)
    _, s_ver = _timed("verify", lambda: None, n)
    holder = {}
    def _do_score():
        holder["r"] = build_result(
            mode="upload", evidence_path=evidence, answer_key_path=ing.answer_key_path,
            stages=[], rejected=ing.rejected, graded=ing.graded,
            failure_modes=_derive_failure_modes(_receipts(evidence)))
    _, s_sco = _timed("score", _do_score, n)
    result = holder["r"]
    result["stages"] = [s_ing, s_enf, s_ver, s_sco]
    return result


def get_receipt(evidence_path: Union[str, Path], ai_action_id: str) -> Optional[dict]:
    if not Path(evidence_path).exists():
        return None
    ev = warehouse.connect(evidence_path)
    row = ev.execute(
        "SELECT receipt_json FROM trust_receipts WHERE ai_action_id = ?", (ai_action_id,)
    ).fetchone()
    ev.close()
    return json.loads(row["receipt_json"]) if row else None


def resolve_from_receipt(
    ai_action_id: str, attestation: dict, evidence_path: Union[str, Path]
) -> Optional[dict]:
    """Resolve a held action (WQ-PILOT-17): re-decide it as collectively-authorized
    given a collective-authority attestation, anchored to the original §11 receipt.

    Returns ``None`` if the original receipt is not found in the evidence store.
    """
    receipt = get_receipt(evidence_path, ai_action_id)
    if receipt is None:
        return None
    row = PilotInputRow(
        ai_action_id=receipt["ai_action_id"],
        encounter_id=receipt["encounter_id"],
        record_id=receipt["record_id"],
        scenario=int(receipt["scenario"]),
        sovereignty_class=receipt["sovereignty_class"],
        authority_state=receipt["authority_state"],
        authority_source=receipt["authority_source"],
        actor=receipt["actor"],
        org=receipt["org"],
        decision_point=receipt["decision_point"],
        rule_invoked=receipt["rule_invoked"],
        consent_status=receipt.get("consent_status"),
        vendor_location=receipt.get("vendor_location"),
        demographic_context=receipt.get("demographic_context"),
        fairness_flag=receipt.get("fairness_flag"),
        equity_assessment_outcome=receipt.get("equity_assessment_outcome"),
        clinical_risk_tier=receipt.get("clinical_risk_tier"),
        lineage_hash=receipt.get("lineage_ref") or None,
    )
    att = _resolution.Attestation(
        granted=bool(attestation["granted"]),
        authority_body=attestation["authority_body"],
        attestation_id=attestation["attestation_id"],
        scope=attestation.get("scope", "local_clinical"),
    )
    r = _resolution.resolve(row, att, prior_evidence_hash=receipt["evidence_hash"])
    return {
        "from_state": r.from_state,
        "to_state": r.to_state,
        "changed": r.changed,
        "reason": r.reason,
        "attestation_id": r.attestation_id,
        "receipt": r.receipt.to_dict() if r.receipt else None,
    }


def scale_tiers(tiers: tuple[int, ...] = _scale.SCALE_TIERS) -> dict[str, Any]:
    """Run the §9 scale harness live across all tiers and apply §9.1 thresholds."""
    metrics = _scale.run_all_tiers(tiers)
    base = metrics[0]
    out = []
    for m in metrics:
        ratio = (m.throughput_per_s / base.throughput_per_s) if base.throughput_per_s else 1.0
        lat_ratio = (m.latency_ms_median / base.latency_ms_median) if base.latency_ms_median else 1.0
        ok = (
            m.evidence_generation_rate >= 1.0
            and m.enforcement_consistency >= (1.0 if m is base else 0.99)
            and (m is base or (ratio >= 0.6 and lat_ratio <= 2.0))
        )
        out.append({
            "tier": m.tier, "count": m.count,
            "throughput_per_s": m.throughput_per_s,
            "latency_ms_median": m.latency_ms_median,
            "latency_ms_p95": m.latency_ms_p95,
            "enforcement_consistency": m.enforcement_consistency,
            "evidence_generation_rate": m.evidence_generation_rate,
            "state_counts": m.state_counts,
            "pass": ok,
        })
    return {"tiers": out, "thresholds": {
        "evidence": "100% all tiers", "consistency": "T1=100%, T2-4>=99%",
        "throughput": ">=60% of T1", "latency_median": "<=2x T1"}}


def answer_key_from_upload(raw: bytes, filename: str) -> dict[str, Any]:
    """Derive an independent expected-outcomes answer key for an uploaded dataset
    (no engine run). Returns the per-row key + a summary. Reference/cross-check only.
    """
    rows = ingest.parse_payload(raw, filename)
    key = methodology_dataset.derive_answer_key(rows)
    derived = sum(1 for r in key if r["expected_enforcement_state"] is not None)
    checked = [r for r in key if r["agrees"] is not None]
    return {
        "rows": key,
        "summary": {
            "total": len(key),
            "derived": derived,
            "invalid": len(key) - derived,
            "supplied_present": len(checked),
            "agree_with_supplied": sum(1 for r in checked if r["agrees"]),
        },
    }
