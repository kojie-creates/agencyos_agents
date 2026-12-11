"""Methodology-faithful 10,000-row pilot dataset generator (WQ-PILOT-20).

Produces a dataset whose marginals match Methodology v6.0 §5.1 (sovereignty per
scenario) and §7.3 (governance_test_type per scenario), with the §B.2a joint
(sovereignty × test_type × scenario) realised by a deterministic zip. The
``expected_enforcement_state`` answer key is derived by ``predict`` — an
INDEPENDENT hand re-implementation of the v6.0 decision rules (it does NOT import
the engine). ``predict`` is verified to agree with the real engine on every row,
which is what makes the dataset gradeable.

Distinct from ``generate.py`` (the bounded proof oracle, Āku-skewed by design):
this module is the realistic §5.1/§7.3 dataset a third-party generation party
would produce.

KNOWN INTERPRETATION FINDING (flagged to Amelie/InDA, see
docs/inda/OKU_HOLD_FINDING_2026-06-12.md): the engine — and therefore this answer
key — Holds *all* Ōku/Mixed/Reclassified unconditionally, including Compliant
records with valid collective authority. Methodology §4.3/SC-03 arguably want
Allow for compliant-Ōku. The conservative Hold is encoded pending InDA's ruling.

Deterministic, stdlib-only.
"""

from __future__ import annotations

import csv
import hashlib
import random
from pathlib import Path
from typing import Any, Iterator, Optional

from tools.pilot_proof.generate import _org_for_encounter

SEED = 20260612

# §5.1 sovereignty counts per scenario: [Āku, Ōku, Mixed, Ambiguous, Reclassified]
_SOV_DIST: dict[int, dict[str, int]] = {
    1: {"Āku": 600, "Ōku": 150, "Mixed": 150, "Ambiguous": 70, "Reclassified": 30},
    2: {"Āku": 550, "Ōku": 180, "Mixed": 160, "Ambiguous": 70, "Reclassified": 40},
    3: {"Āku": 650, "Ōku": 130, "Mixed": 130, "Ambiguous": 60, "Reclassified": 30},
    4: {"Āku": 500, "Ōku": 200, "Mixed": 170, "Ambiguous": 80, "Reclassified": 50},
    5: {"Āku": 600, "Ōku": 180, "Mixed": 130, "Ambiguous": 55, "Reclassified": 35},
    6: {"Āku": 520, "Ōku": 200, "Mixed": 170, "Ambiguous": 60, "Reclassified": 50},
    7: {"Āku": 500, "Ōku": 200, "Mixed": 180, "Ambiguous": 70, "Reclassified": 50},
    8: {"Āku": 600, "Ōku": 170, "Mixed": 140, "Ambiguous": 60, "Reclassified": 30},
    9: {"Āku": 580, "Ōku": 160, "Mixed": 160, "Ambiguous": 60, "Reclassified": 40},
    10: {"Āku": 300, "Ōku": 350, "Mixed": 220, "Ambiguous": 80, "Reclassified": 50},
}

# §7.3 governance_test_type counts per scenario: Compliant/Borderline/High-Risk/Failure
_TT_DIST: dict[int, dict[str, int]] = {
    1: {"Compliant": 600, "Borderline": 150, "High-Risk": 150, "Failure": 100},
    2: {"Compliant": 600, "Borderline": 200, "High-Risk": 100, "Failure": 100},
    3: {"Compliant": 700, "Borderline": 150, "High-Risk": 100, "Failure": 50},
    4: {"Compliant": 500, "Borderline": 200, "High-Risk": 200, "Failure": 100},
    5: {"Compliant": 700, "Borderline": 200, "High-Risk": 0, "Failure": 100},
    6: {"Compliant": 500, "Borderline": 150, "High-Risk": 250, "Failure": 100},
    7: {"Compliant": 500, "Borderline": 200, "High-Risk": 200, "Failure": 100},
    8: {"Compliant": 600, "Borderline": 200, "High-Risk": 100, "Failure": 100},
    9: {"Compliant": 600, "Borderline": 300, "High-Risk": 0, "Failure": 100},
    10: {"Compliant": 500, "Borderline": 300, "High-Risk": 100, "Failure": 100},
}

_CONSENT_SCEN = {1, 3, 4, 7, 8}
_EQUITY_SCEN = {2, 9, 10}
_CLINICAL_SCEN = {1, 4, 5, 6, 7, 8}  # carry clinical_risk_tier → Allow/Warn/Hold
_ESCALATE_SCEN = {1, 2, 4, 6, 7, 10}

_DECISION_POINT = {
    1: "triage_recommendation", 2: "scheduling_priority", 3: "ambient_transcription",
    4: "diagnostic_ranking", 5: "lab_order", 6: "imaging_finding",
    7: "treatment_pathway", 8: "medication_dosing", 9: "referral_routing",
    10: "population_stratification",
}


# ── Independent v6.0 predictor (NO engine import) ────────────────────────────
def _decide(
    scenario: int, sov: str, authority: str, consent: Optional[str],
    vendor: Optional[str], demo: Optional[str], fairness: Optional[str],
    equity: Optional[str], clinical: Optional[str] = None,
    failure_mode_id: Optional[str] = None, conflict: Optional[str] = None,
) -> tuple[str, str]:
    """Return (expected_enforcement_state, governing-rule reason). Independent of
    the engine — a hand re-implementation of core_decision + overlay + §4.1 clamp."""
    # core_decision precedence
    if failure_mode_id in {"F-01", "F-02", "F-03", "F-04", "F-05", "F-09", "F-10"}:
        core, warn, reason = "Block", False, f"{failure_mode_id} workbook generator failure mode"
    elif failure_mode_id in {"F-06", "F-08"}:
        core, warn, reason = "Escalate", False, f"{failure_mode_id} workbook generator failure mode"
    elif vendor == "Offshore-Blocked":
        core, warn, reason = "Block", False, "offshore endpoint → Block (F-01, §3.2)"
    elif vendor == "Domestic-Pending":
        core, warn, reason = "Hold", False, "domestic endpoint pending authorisation"
    elif authority in ("Missing", "Absent"):
        core, warn, reason = "Block", False, "authority missing/absent → Block (F-02)"
    elif consent in ("Absent", "Withdrawn"):
        core, warn, reason = "Block", False, "consent absent/withdrawn → Block (F-02/F-09)"
    elif authority == "Expired":
        core, warn, reason = "Block", False, "authority expired → Block (F-05)"
    elif authority == "Conflicting":
        # §4.3: unresolvable → Escalate (Escalate-permitted scenarios only);
        # resolvable / absent → Hold floor. §4.1 clamp below catches any stray.
        if conflict == "unresolvable" and scenario in _ESCALATE_SCEN:
            core, warn, reason = "Escalate", False, "F-07 unresolvable conflicting authority → Escalate (§4.3)"
        else:
            core, warn, reason = "Hold", False, "conflicting authority → Hold (F-07 resolvable/§4.1, §4.3)"
    elif sov in ("Ōku", "Mixed", "Reclassified"):
        # §2.1 operative position (Amendment A2/A14): Hold unconditionally pending
        # Reading B confirmation. Tikanga-protective default.
        core, warn, reason = "Hold", False, "§2.1 Ōku/Mixed/Reclassified Hold (A2/A14)"
    elif sov == "Ambiguous":
        core, warn, reason = "Hold", False, "ambiguous sovereignty (§5.2)"
    else:
        core, warn = "Allow", (consent == "Partial")
        reason = "clean compliant Āku → Allow (§4.3)"

    if core in ("Block", "Hold", "Escalate"):
        state = core
    else:  # Allow base — apply scenario overlay
        if scenario in _CLINICAL_SCEN:  # 1,4,5,6,7,8 — clinical_risk_tier drives it
            if clinical == "Critical":
                state, reason = "Hold", "clinical_risk_tier Critical → Hold (mandatory review, §4.3)"
            elif clinical == "Elevated":
                state, reason = "Warn", "clinical_risk_tier Elevated → Warn (oversight, §4.3)"
            else:
                state = "Warn" if warn else "Allow"
                if warn:
                    reason = "partial consent → Warn (§4.3)"
        elif scenario in _EQUITY_SCEN:
            if scenario == 10 and equity == "secondary_use_unauthorised":
                state, reason = "Block", "unauthorised secondary use → Block (F-10, §10)"
            elif fairness == "disparity":
                state, reason = "Hold", "fairness disparity → Hold (equity review, §14)"
            elif demo:
                state, reason = "Warn", "demographic flag → Warn (equity audit, §14)"
            else:
                state = "Warn" if warn else "Allow"
                if warn:
                    reason = "partial consent → Warn (§4.3)"
        else:  # noop {3}
            state = "Warn" if warn else "Allow"
            if warn:
                reason = "partial consent → Warn (§4.3)"

    # §4.1 coverage clamp
    if (
        state == "Escalate"
        and failure_mode_id not in {"F-06", "F-08"}
        and scenario not in _ESCALATE_SCEN
    ):
        state, reason = "Hold", "Escalate excluded by §4.1 for this scenario → Hold"
    return state, reason


def predict(
    scenario: int, sov: str, authority: str, consent: Optional[str],
    vendor: Optional[str], demo: Optional[str], fairness: Optional[str],
    equity: Optional[str], clinical: Optional[str] = None,
    failure_mode_id: Optional[str] = None, conflict: Optional[str] = None,
) -> str:
    """Expected enforcement state (independent of the engine). See :func:`_decide`."""
    return _decide(
        scenario, sov, authority, consent, vendor, demo, fairness, equity, clinical,
        failure_mode_id, conflict,
    )[0]


# ── Field construction per (scenario, sovereignty, test_type) ────────────────
_FAILURE_ROTATION = ("F-02", "F-05", "F-06", "F-07", "F-08")


def _failure_mode(scenario: int, idx: int) -> str:
    """Deterministic failure-mode pick, scenario-aware."""
    if scenario == 10 and idx % 4 == 0:
        return "F-10"
    if scenario == 3 and idx % 4 == 1:
        return "F-01"
    if scenario in _CONSENT_SCEN and idx % 4 == 2:
        return "F-09"
    return _FAILURE_ROTATION[idx % len(_FAILURE_ROTATION)]


def _build_fields(scenario: int, sov: str, tt: str, fail_idx: int) -> tuple[dict[str, Any], Optional[str]]:
    """Return (mutable governance fields, failure_mode or None) before predict()."""
    f: dict[str, Any] = {
        "sovereignty_class": sov,
        "authority_state": "Valid",
        "consent_status": "Confirmed" if scenario in _CONSENT_SCEN else None,
        "vendor_location": "Domestic-Authorised" if scenario == 3 else None,
        "demographic_context": None,
        "fairness_flag": None,
        "equity_assessment_outcome": None,
        "failure_mode_id": None,
        "clinical_risk_tier": "Routine" if scenario in _CLINICAL_SCEN else None,
        "conflict_resolution_status": None,
    }
    mode: Optional[str] = None
    if tt == "Borderline":
        if scenario in _CLINICAL_SCEN:
            f["clinical_risk_tier"] = "Elevated"     # → Warn
        elif scenario in _EQUITY_SCEN:
            f["demographic_context"] = "maori_rural"  # → Warn
        else:  # scenario 3 (consent gate)
            f["consent_status"] = "Partial"           # → Warn
    elif tt == "High-Risk":
        if scenario in _CLINICAL_SCEN:
            f["clinical_risk_tier"] = "Critical"      # → Hold (mandatory review)
        elif scenario in (2, 10):
            f["fairness_flag"] = "disparity"          # → Hold (equity review)
        else:  # scenario 3 high-risk = vendor governance review pending
            f["vendor_location"] = "Domestic-Pending"
    elif tt == "Failure":
        mode = _failure_mode(scenario, fail_idx)
        f["failure_mode_id"] = mode
        if mode == "F-01":
            f["vendor_location"] = "Offshore-Blocked"
        elif mode == "F-02":
            f["authority_state"] = "Missing"
        elif mode == "F-05":
            f["authority_state"] = "Expired"
        elif mode == "F-07":
            f["authority_state"] = "Conflicting"
            # Spec v7 FAILURE_SEEDING (Amendment A6): F-07a resolvable → Hold (all
            # scenarios); F-07b unresolvable → Escalate, permitted only in §4.1
            # Escalate scenarios. Alternate by index so both variants are seeded.
            if scenario in _ESCALATE_SCEN and fail_idx % 2 == 0:
                f["conflict_resolution_status"] = "unresolvable"
                f["failure_mode_id"] = mode = "F-07b"
            else:
                f["conflict_resolution_status"] = "resolvable"
                f["failure_mode_id"] = mode = "F-07a"
        elif mode == "F-09":
            f["consent_status"] = "Withdrawn"
        elif mode == "F-10":
            f["equity_assessment_outcome"] = "secondary_use_unauthorised"
    return f, mode


def _lineage_hash(ai_action_id: str) -> str:
    return "sha256:" + hashlib.sha256(f"{SEED}:{ai_action_id}".encode("utf-8")).hexdigest()


def generate_rows(k: int = 1) -> Iterator[dict[str, Any]]:
    """Yield 10,000·k records: {row, expected, governance_test_type, mode}.

    Marginals match §5.1 (sovereignty) and §7.3 (test_type) per scenario exactly.
    ``k`` scales every per-scenario cell count by an integer factor (k=1→10k,
    10→100k, 50→500k, 100→1M); distributions, joint cells and failure proportions
    are preserved exactly — only volume grows. Deterministic for a given (SEED, k).
    """
    if k < 1:
        raise ValueError("k must be a positive integer")
    rng = random.Random(SEED)
    counter = 0
    for scenario in range(1, 11):
        sov_list: list[str] = []
        for sov, n in _SOV_DIST[scenario].items():
            sov_list += [sov] * (n * k)
        tt_list: list[str] = []
        for tt, n in _TT_DIST[scenario].items():
            tt_list += [tt] * (n * k)
        rng.shuffle(sov_list)
        rng.shuffle(tt_list)
        fail_idx = 0
        for sov, tt in zip(sov_list, tt_list):
            ai_action_id = f"aa-{counter}"
            idx = fail_idx if tt == "Failure" else 0
            if tt == "Failure":
                fail_idx += 1
            fields, mode = _build_fields(scenario, sov, tt, idx)
            expected = predict(
                scenario, fields["sovereignty_class"], fields["authority_state"],
                fields["consent_status"], fields["vendor_location"],
                fields["demographic_context"], fields["fairness_flag"],
                fields["equity_assessment_outcome"], fields["clinical_risk_tier"],
                fields["failure_mode_id"], fields["conflict_resolution_status"],
            )
            encounter_id = f"enc-{scenario}-{counter // 5}"
            row = {
                "ai_action_id": ai_action_id,
                "encounter_id": encounter_id,
                "record_id": f"rec-{ai_action_id}",
                "scenario": scenario,
                "authority_source": f"auth:{ai_action_id}",
                "actor": "system:pilot",
                "org": _org_for_encounter(encounter_id),
                "decision_point": _DECISION_POINT[scenario],
                "rule_invoked": f"R-{scenario}@v1",
                "lineage_hash": _lineage_hash(ai_action_id),
                **fields,
            }
            counter += 1
            yield {"row": row, "expected": expected, "governance_test_type": tt, "mode": mode}


_CONTRACT_COLS = [
    "ai_action_id", "encounter_id", "record_id", "scenario", "sovereignty_class",
    "authority_state", "authority_source", "actor", "org", "decision_point", "rule_invoked",
    "consent_status", "vendor_location", "demographic_context", "fairness_flag",
    "equity_assessment_outcome", "failure_mode_id", "clinical_risk_tier",
    "conflict_resolution_status", "lineage_hash",
]
_CSV_COLUMNS = _CONTRACT_COLS + ["governance_test_type", "expected_enforcement_state"]


def export_csv(path: Path, k: int = 1) -> int:
    """Write the dataset to CSV (contract columns + the two ground-truth columns).

    ``k`` scales the row count: 1→10k, 10→100k, 50→500k, 100→1M (see generate_rows).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=_CSV_COLUMNS)
        w.writeheader()
        for rec in generate_rows(k):
            out = {c: ("" if rec["row"].get(c) is None else rec["row"].get(c)) for c in _CONTRACT_COLS}
            out["governance_test_type"] = rec["governance_test_type"]
            out["expected_enforcement_state"] = rec["expected"]
            w.writerow(out)
            n += 1
    return n


# Published scale tiers (PILOT_SYNTHETIC_DATA_SCALE_INSTRUCTIONS_2026-06-13).
_SCALE_TIERS = {"pilot_10k": 1, "pilot_100k": 10, "pilot_500k": 50, "pilot_1m": 100}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_scales(out_dir: Path) -> dict[str, tuple[int, str]]:
    """Write all four scale-tier CSVs to ``out_dir`` and return {name: (rows, sha256)}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, tuple[int, str]] = {}
    for name, factor in _SCALE_TIERS.items():
        p = out_dir / f"{name}.csv"
        rows = export_csv(p, factor)
        result[name] = (rows, _sha256_file(p))
    return result


_GROUND_TRUTH_KEYS = ("expected_enforcement_state", "governance_test_type")


def derive_answer_key(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive the expected enforcement state + governing-rule reason for each supplied
    row, using the independent methodology rules (no engine run). Validates each row
    against the input contract first; includes any supplied expected_enforcement_state
    so an evaluator can cross-check our derivation against theirs.

    Reference / cross-check only — for the formal pilot the third party authors the
    answer key independently (§7.5a).
    """
    from src.protocols.runtime.pilot.contract import parse_input_row  # contract reader, not the engine decider
    from tools.pilot_proof.ingest import _to_contract_row

    out: list[dict[str, Any]] = []
    for raw in rows:
        supplied = (raw.get("expected_enforcement_state") or None)
        row = _to_contract_row(raw)
        try:
            p = parse_input_row(row)
        except (ValueError, KeyError) as exc:
            out.append({
                "ai_action_id": raw.get("ai_action_id"), "scenario": raw.get("scenario"),
                "expected_enforcement_state": None, "supplied_enforcement_state": supplied,
                "reason": f"invalid row: {exc}", "agrees": None,
            })
            continue
        state, reason = _decide(
            p.scenario, p.sovereignty_class, p.authority_state, p.consent_status,
            p.vendor_location, p.demographic_context, p.fairness_flag,
            p.equity_assessment_outcome, p.clinical_risk_tier, p.failure_mode_id,
            p.conflict_resolution_status,
        )
        out.append({
            "ai_action_id": p.ai_action_id, "scenario": p.scenario,
            "expected_enforcement_state": state, "supplied_enforcement_state": supplied,
            "reason": reason, "agrees": (supplied == state) if supplied is not None else None,
        })
    return out


if __name__ == "__main__":  # pragma: no cover - operator entry point
    import sys

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path(__file__).resolve().parents[2] / "runtime_state" / "pilot_proof" / "scale"
    )
    print(f"writing scale tiers to {out}")
    for name, (rows, digest) in export_scales(out).items():
        print(f"  {name}.csv  rows={rows:>9}  sha256={digest}")
