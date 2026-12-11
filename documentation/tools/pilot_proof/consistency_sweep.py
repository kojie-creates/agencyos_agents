"""Exhaustive engine vs independent-predictor consistency sweep (de-risk pilot).

The generated dataset only exercises the combinations the methodology distribution
calls for. A faithful third-party generator can legally emit combinations we never
generated. If the engine has a bug — or the methodology has a hidden conflict
(Item-1 class) — on an unseen combination, the third party's answer key (derived
from the methodology) and the engine will disagree mid-pilot.

This sweep enumerates the FULL cross-product of every modeled input field, for all
ten scenarios, and compares two independent implementations of the v6.0 rules:

  * the engine        — runtime/pilot (scenario_decision + warn-promotion)
  * the predictor     — tools/pilot_proof/methodology_dataset.predict
                        (a separate hand re-implementation; does NOT import engine)

Agreement across the whole modeled space ⇒ no engine bug and no internal rule
contradiction reachable by any in-contract row. A disagreement is either an engine
bug, a predictor bug, or a methodology ambiguity — all worth surfacing before lock.

Deterministic, pure functions, stdlib-only. ~720k cells, runs in seconds.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Iterator, Optional

from src.protocols.runtime.pilot.contract import parse_input_row
from src.protocols.runtime.pilot.receipt import (
    PilotEnforcementState,
    _AUTHORITY_STATES,
    _CLINICAL_RISK_TIERS,
    _CONSENT_STATUSES,
    _SOVEREIGNTY_CLASSES,
    _VENDOR_LOCATIONS,
)
from src.protocols.runtime.pilot.scenarios import scenario_decision
from tools.pilot_proof.methodology_dataset import predict

# ── Field domains (in-contract values + None for optional fields) ────────────
_SOV = sorted(_SOVEREIGNTY_CLASSES)
_AUTH = sorted(_AUTHORITY_STATES)
_CONSENT = [None] + sorted(_CONSENT_STATUSES)
_VENDOR = [None] + sorted(_VENDOR_LOCATIONS)
_CLINICAL = [None] + sorted(_CLINICAL_RISK_TIERS)
# Equity fields are not vocabulary-locked by the contract; the engine and the
# predictor branch only on these distinctions, so the representative set is
# semantically exhaustive (None / trigger value / some other non-trigger value).
_DEMO = [None, "maori_rural"]
_FAIRNESS = [None, "disparity", "other"]
_EQUITY = [None, "secondary_use_unauthorised", "other"]


def engine_state(scenario: int, sov: str, authority: str, consent: Optional[str],
                 vendor: Optional[str], demo: Optional[str], fairness: Optional[str],
                 equity: Optional[str], clinical: Optional[str]) -> str:
    """Final engine enforcement_state for one row (mirrors run_batch promotion)."""
    row = {
        "ai_action_id": "x", "encounter_id": "e", "record_id": "r",
        "scenario": scenario, "authority_source": "a", "actor": "s", "org": "org-test",
        "decision_point": "dp", "rule_invoked": "R@v1",
        "sovereignty_class": sov, "authority_state": authority,
        "consent_status": consent, "vendor_location": vendor,
        "demographic_context": demo, "fairness_flag": fairness,
        "equity_assessment_outcome": equity, "clinical_risk_tier": clinical,
    }
    d = scenario_decision(parse_input_row(row))
    st = d.enforcement_state
    if d.warn and st == PilotEnforcementState.ALLOW:
        st = PilotEnforcementState.WARN
    return st.value


@dataclass(frozen=True)
class Mismatch:
    scenario: int
    sovereignty_class: str
    authority_state: str
    consent_status: Optional[str]
    vendor_location: Optional[str]
    demographic_context: Optional[str]
    fairness_flag: Optional[str]
    equity_assessment_outcome: Optional[str]
    clinical_risk_tier: Optional[str]
    engine: str
    predictor: str


def _cells() -> Iterator[tuple]:
    for scenario in range(1, 11):
        for sov, auth, consent, vendor, demo, fair, equity, clinical in itertools.product(
            _SOV, _AUTH, _CONSENT, _VENDOR, _DEMO, _FAIRNESS, _EQUITY, _CLINICAL
        ):
            yield (scenario, sov, auth, consent, vendor, demo, fair, equity, clinical)


def sweep() -> tuple[int, list[Mismatch]]:
    """Run the exhaustive sweep. Return (total_cells, mismatches)."""
    total = 0
    mismatches: list[Mismatch] = []
    for cell in _cells():
        total += 1
        eng = engine_state(*cell)
        pred = predict(cell[0], cell[1], cell[2], cell[3], cell[4],
                       cell[5], cell[6], cell[7], cell[8])
        if eng != pred:
            mismatches.append(Mismatch(*cell, engine=eng, predictor=pred))
    return total, mismatches


if __name__ == "__main__":  # pragma: no cover - operator entry point
    import collections

    total, mm = sweep()
    print(f"swept {total:,} in-contract cells across 10 scenarios")
    print(f"disagreements: {len(mm)}")
    if mm:
        by_scen = collections.Counter(m.scenario for m in mm)
        by_pair = collections.Counter((m.engine, m.predictor) for m in mm)
        print("\nby scenario:", dict(sorted(by_scen.items())))
        print("by (engine→predictor):")
        for (e, p), n in by_pair.most_common():
            print(f"  engine={e:<8} predictor={p:<8} x{n}")
        print("\nfirst 15 disagreements:")
        for m in mm[:15]:
            print(f"  scen{m.scenario} sov={m.sovereignty_class} auth={m.authority_state} "
                  f"consent={m.consent_status} vendor={m.vendor_location} "
                  f"clinical={m.clinical_risk_tier} fair={m.fairness_flag} "
                  f"equity={m.equity_assessment_outcome} :: engine={m.engine} predictor={m.predictor}")
    else:
        print("CLEAN - engine and independent predictor agree on every in-contract combination.")
