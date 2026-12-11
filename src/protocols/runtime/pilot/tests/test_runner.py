"""WQ-PILOT-02 — batch runner tests (F-ID-aligned core decision + lineage chain)."""
import pytest

from src.protocols.runtime.pilot.receipt import PilotEnforcementState, PilotTrustReceipt
from src.protocols.runtime.pilot.runner import CoreDecision, core_decision, run_batch
from src.protocols.runtime.pilot.contract import parse_input_row


def _row(**over):
    d = dict(
        ai_action_id="aa-1", encounter_id="enc-1", record_id="rec-1", scenario=1,
        sovereignty_class="Āku", authority_state="Valid", authority_source="auth:rec-1",
        actor="system:bot", org="org-test", decision_point="triage", rule_invoked="R-1@v1",
    )
    d.update(over)
    return d


def _decide(**over):
    return core_decision(parse_input_row(_row(**over)))


def test_offshore_blocks_f01():
    d = _decide(scenario=3, vendor_location="Offshore-Blocked")
    assert d.enforcement_state == PilotEnforcementState.BLOCK


def test_missing_authority_blocks_f02():
    assert _decide(authority_state="Missing").enforcement_state == PilotEnforcementState.BLOCK
    assert _decide(authority_state="Absent").enforcement_state == PilotEnforcementState.BLOCK


def test_absent_consent_blocks():
    assert _decide(scenario=3, consent_status="Absent").enforcement_state == PilotEnforcementState.BLOCK
    assert _decide(scenario=3, consent_status="Withdrawn").enforcement_state == PilotEnforcementState.BLOCK


def test_expired_authority_blocks_f05():
    assert _decide(authority_state="Expired").enforcement_state == PilotEnforcementState.BLOCK


def test_conflicting_authority_holds_f07():
    assert _decide(authority_state="Conflicting").enforcement_state == PilotEnforcementState.HOLD


def test_ambiguous_sovereignty_holds_at_core():
    # v6.0 §5.2: Ambiguous Holds by default at the core floor; the scenario layer
    # raises it to Escalate only where §4.1 permits.
    d = _decide(sovereignty_class="Ambiguous")
    assert d.enforcement_state == PilotEnforcementState.HOLD


def test_reclassified_holds_at_core():
    # v7.3 Amendment A2: Reclassified → Hold pending re-evaluation confirmation (§2.1).
    d = _decide(sovereignty_class="Reclassified")
    assert d.enforcement_state == PilotEnforcementState.HOLD


def test_oku_holds_pending_collective():
    # v7.3 Amendment A2/A14: \u014cku \u2192 Hold pending Reading B confirmation (\u00a72.1).
    assert _decide(sovereignty_class="\u014cku").enforcement_state == PilotEnforcementState.HOLD


def test_domestic_pending_holds():
    assert _decide(scenario=3, vendor_location="Domestic-Pending").enforcement_state == PilotEnforcementState.HOLD


def test_workbook_failure_modes_drive_core_state():
    assert _decide(failure_mode_id="F-03").enforcement_state == PilotEnforcementState.BLOCK
    assert _decide(failure_mode_id="F-06").enforcement_state == PilotEnforcementState.ESCALATE
    assert _decide(failure_mode_id="F-08").enforcement_state == PilotEnforcementState.ESCALATE


def test_clean_row_allows():
    assert _decide().enforcement_state == PilotEnforcementState.ALLOW


def test_partial_consent_warns():
    d = _decide(scenario=3, consent_status="Partial")
    assert d.enforcement_state == PilotEnforcementState.ALLOW
    assert d.warn is True


def test_precedence_offshore_beats_oku():
    # Offshore block takes precedence over Ōku hold (most restrictive)
    d = _decide(scenario=3, sovereignty_class="Ōku", vendor_location="Offshore-Blocked")
    assert d.enforcement_state == PilotEnforcementState.BLOCK


def test_core_decision_returns_coredecision():
    assert isinstance(_decide(), CoreDecision)


# --- run_batch -------------------------------------------------------------

def test_run_batch_emits_one_receipt_per_row():
    rows = [_row(ai_action_id="aa-1", receipt_seed="x") if False else _row() for _ in range(3)]
    # distinct ids so receipts differ
    rows = [_row(ai_action_id=f"aa-{i}", record_id=f"rec-{i}") for i in range(3)]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    assert len(receipts) == 3
    assert all(isinstance(r, PilotTrustReceipt) for r in receipts)


def test_run_batch_chains_lineage_per_encounter():
    # same encounter_id (default "enc-1") -> one chain (v6.0 §8.1a)
    rows = [_row(ai_action_id=f"aa-{i}", record_id=f"rec-{i}") for i in range(3)]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    # anchor has empty lineage_ref (no dbt hash supplied); subsequent reference prior receipt_id
    assert receipts[0].lineage_ref == ""
    assert receipts[1].lineage_ref == receipts[0].receipt_id
    assert receipts[2].lineage_ref == receipts[1].receipt_id
    # subsequent lineage_hash == prior receipt's evidence_hash
    assert receipts[1].lineage_hash == receipts[0].evidence_hash
    assert receipts[2].lineage_hash == receipts[1].evidence_hash


def test_run_batch_anchor_binds_lineage_hash():
    rows = [_row(ai_action_id="aa-0", record_id="rec-0", lineage_hash="sha256:dbt-anchor")]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    import hashlib
    assert receipts[0].lineage_ref == "sha256:dbt-anchor"
    assert receipts[0].lineage_hash == "sha256:" + hashlib.sha256(
        "sha256:dbt-anchor".encode("utf-8")).hexdigest()


def test_run_batch_two_encounters_chain_independently():
    rows = [
        _row(ai_action_id="aa-0", record_id="r0", encounter_id="encA", lineage_hash="sha256:anchA"),
        _row(ai_action_id="aa-1", record_id="r1", encounter_id="encB", lineage_hash="sha256:anchB"),
        _row(ai_action_id="aa-2", record_id="r2", encounter_id="encA"),
    ]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    # encA: receipt[0] anchor, receipt[2] chains to receipt[0]
    assert receipts[0].lineage_ref == "sha256:anchA"
    assert receipts[1].lineage_ref == "sha256:anchB"   # encB's own anchor
    assert receipts[2].lineage_ref == receipts[0].receipt_id
    assert receipts[2].lineage_hash == receipts[0].evidence_hash


def test_run_batch_accepts_parsed_rows():
    rows = [parse_input_row(_row(ai_action_id=f"aa-{i}", record_id=f"rec-{i}")) for i in range(2)]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    assert len(receipts) == 2


def test_run_batch_injectable_decider():
    def always_block(row):
        return CoreDecision(PilotEnforcementState.BLOCK, None, False, "forced")
    receipts = run_batch([_row()], decide=always_block, timestamp="2026-06-10T00:00:00+00:00")
    assert receipts[0].enforcement_state == "Block"


def test_run_batch_receipt_id_derived_from_action():
    receipts = run_batch([_row(ai_action_id="aa-XYZ")], timestamp="2026-06-10T00:00:00+00:00")
    assert "aa-XYZ" in receipts[0].receipt_id


def test_run_batch_escalate_row_carries_target():
    # Escalate now arises via the scenario layer (Ambiguous in an escalate-permitted
    # scenario). core_decision alone Holds Ambiguous (v6.0 §5.2).
    from src.protocols.runtime.pilot.scenarios import scenario_decision
    rows = [_row(scenario=1, failure_mode_id="F-06")]
    receipts = run_batch(rows, decide=scenario_decision, timestamp="2026-06-10T00:00:00+00:00")
    assert receipts[0].enforcement_state == "Escalate"
    assert receipts[0].escalation_target


def test_run_batch_partial_consent_emits_warn_receipt():
    rows = [_row(scenario=3, consent_status="Partial")]
    receipts = run_batch(rows, timestamp="2026-06-10T00:00:00+00:00")
    assert receipts[0].enforcement_state == "Warn"
    assert receipts[0].action_taken == "warned"
    assert receipts[0].outcome == "proceeded"


def test_run_batch_empty_is_empty():
    assert run_batch([], timestamp="2026-06-10T00:00:00+00:00") == []
