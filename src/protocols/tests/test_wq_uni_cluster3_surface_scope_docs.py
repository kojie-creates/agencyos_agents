"""Cluster 3 surface-scope-doc validation tests.

Scoping-first deliverables for WQ-UNI-3300/3301/3305 are documentation
artifacts (no runtime code in this lifecycle). These tests give the
engineering reports real, runnable evidence: each scope doc exists, every
REQ id from the parent architect design has a traceability row in the
deliverable, and shared surface-binding inheritance is cited.
"""
from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PARENT_DESIGN = REPO_ROOT / "team" / "handoffs" / "cluster3_agent_discovery_surfaces_architect_design.md"

SCOPE_DOCS = {
    "WQ-UNI-3300": REPO_ROOT / "docs" / "obexgate_local" / "surfaces" / "browser_extension_scope.md",
    "WQ-UNI-3301": REPO_ROOT / "docs" / "obexgate_local" / "surfaces" / "ide_cli_wrapper_contract.md",
    "WQ-UNI-3305": REPO_ROOT / "docs" / "obexgate_local" / "surfaces" / "mobile_posture_contract.md",
}

REQ_COUNTS = {
    "WQ-UNI-3300": 7,
    "WQ-UNI-3301": 7,
    "WQ-UNI-3305": 7,
}


@pytest.mark.parametrize("ticket,path", list(SCOPE_DOCS.items()))
def test_scope_doc_exists_and_nonempty(ticket, path):
    assert path.exists(), f"{ticket} scope doc missing at {path}"
    assert path.stat().st_size > 0, f"{ticket} scope doc empty"


def test_parent_design_exists():
    assert PARENT_DESIGN.exists(), f"parent design missing at {PARENT_DESIGN}"
    text = PARENT_DESIGN.read_text(encoding="utf-8")
    for ticket in SCOPE_DOCS:
        assert ticket in text, f"parent design must reference {ticket}"


@pytest.mark.parametrize("ticket,path", list(SCOPE_DOCS.items()))
def test_scope_doc_has_all_req_ids(ticket, path):
    nn = ticket.split("-")[-1]
    text = path.read_text(encoding="utf-8")
    for i in range(1, REQ_COUNTS[ticket] + 1):
        req = f"REQ-{nn}-00{i}"
        assert req in text, f"{ticket} scope doc missing {req}"


@pytest.mark.parametrize("ticket,path", list(SCOPE_DOCS.items()))
def test_scope_doc_cites_shared_contract(ticket, path):
    text = path.read_text(encoding="utf-8")
    assert "WQ-UNI-3299" in text, f"{ticket} doc must cite endpoint agent (WQ-UNI-3299)"
    assert "endpoint agent" in text.lower(), f"{ticket} doc must cite endpoint agent role"


@pytest.mark.parametrize("ticket,path", list(SCOPE_DOCS.items()))
def test_scope_doc_declares_no_decision_authority(ticket, path):
    text = path.read_text(encoding="utf-8").lower()
    assert "no decision authority" in text or "holds no decision authority" in text or "delegates to" in text, (
        f"{ticket} doc must declare no-decision-authority delegation"
    )


@pytest.mark.parametrize("ticket,path", list(SCOPE_DOCS.items()))
def test_scope_doc_has_traceability_section(ticket, path):
    text = path.read_text(encoding="utf-8").lower()
    assert "requirements traceability" in text, f"{ticket} doc must include Requirements traceability"


def test_readme_indexes_all_three():
    readme = REPO_ROOT / "docs" / "obexgate_local" / "surfaces" / "README.md"
    assert readme.exists()
    text = readme.read_text(encoding="utf-8")
    for ticket, path in SCOPE_DOCS.items():
        assert ticket in text, f"README missing reference to {ticket}"
        assert path.name in text, f"README missing link to {path.name}"
