"""Tests for sovereignty_stack_reconcile classifier + render.

WQ-UNI-3385.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from tools.reports.sovereignty_stack_reconcile import (
    classify,
    main,
    reconcile,
    render_text,
)

# ---------------------------------------------------------------------------
# classify()
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "title,bucket",
    [
        ("Sovereignty Stack product maturity assessment", "meta"),
        ("Evidence Packager 100% coverage backfill", "operational"),
        ("Handoff persistence drift fix", "operational"),
        ("Gap: No Deployment Pipeline - CI stops", "operational"),
        ("Analytics: Launch-Day Monitoring Baseline", "operational"),
        ("Roopa Patel medical app integration scoping", "partnership"),
        ("Research 25 AI governance investor targets", "fundraising"),
        ("SBIR/grant paths for runtime AI governance", "fundraising"),
        ("Rewrite 5-slide AI group deck punch-first", "marketing"),
        ("Click-by-click live demo script", "marketing"),
        ("AGENCYOS GBP mirror pricing + tier descriptions", "marketing"),
        ("Persona post library", "marketing"),
        ("Scope exception authority and emergency halt", "governance"),
        ("Multi-jurisdiction sovereign LLM architecture", "sovereignty"),
        ("DriftAlert receipt-archival hookup", "memory"),
        ("Implement local SQLite and JSONL trust receipt bridge", "memory"),
        ("Chain rotation policy for Witness chains", "memory"),
        (
            "System Integrity Assurance / Second-Order Monitor Verification",
            "reflection",
        ),
        ("Something Nobody Anticipated", "unassigned"),
        ("", "unassigned"),
    ],
)
def test_classify_routes_by_keyword(title, bucket):
    assert classify(title) == bucket


def test_classify_first_match_wins_meta_over_marketing():
    # "Sovereignty Stack ... marketing note" would match marketing too;
    # meta rule appears first and must win.
    assert classify("Sovereignty Stack marketing note") == "meta"


# ---------------------------------------------------------------------------
# reconcile() + render_text() with fake client
# ---------------------------------------------------------------------------


class _FakeTicket:
    def __init__(self, wq_id, title, status, stage="product_steward", priority="P2"):
        self.wq_id = wq_id
        self.title = title
        self.status = status
        self.stage = stage
        self.priority = priority


class _FakeClient:
    def __init__(self, open_rows, deferred_rows):
        self._open = open_rows
        self._deferred = deferred_rows

    def query_tickets(self, status):
        return self._open if status == "open" else self._deferred


@pytest.fixture
def fake_client(monkeypatch):
    open_rows = [
        _FakeTicket("WQ-UNI-9001", "DriftAlert receipt-archival hookup", "open"),
        _FakeTicket("WQ-UNI-9002", "Multi-jurisdiction sovereign LLM", "open"),
        _FakeTicket("WQ-UNI-9003", "Persona post library", "open"),
    ]
    deferred_rows = [
        _FakeTicket("MOCK-JW-099", "Gap: No Deployment Pipeline", "deferred"),
    ]
    fake = _FakeClient(open_rows, deferred_rows)
    monkeypatch.setattr("tools.ticketing.default_client", lambda: fake)
    return fake


def test_reconcile_groups_correctly(fake_client):
    report = reconcile()
    assert report["total"] == 4
    assert {t["wq_id"] for t in report["buckets"]["memory"]} == {"WQ-UNI-9001"}
    assert {t["wq_id"] for t in report["buckets"]["sovereignty"]} == {"WQ-UNI-9002"}
    assert {t["wq_id"] for t in report["buckets"]["marketing"]} == {"WQ-UNI-9003"}
    assert {t["wq_id"] for t in report["buckets"]["operational"]} == {"MOCK-JW-099"}


def test_render_text_includes_bucket_labels(fake_client):
    out = render_text(reconcile())
    assert "Memory (6)" in out
    assert "Sovereignty (2)" in out
    assert "Marketing / outreach" in out
    assert "Operational / infra debt" in out
    assert "WQ-UNI-9001" in out


def test_render_text_skips_empty_buckets(fake_client):
    out = render_text(reconcile())
    # No Liability or Negotiation tickets in fixture, must not appear.
    assert "Liability" not in out
    assert "Negotiation" not in out


def test_main_text_output(fake_client, capsys):
    rc = main([])
    assert rc == 0
    out = capsys.readouterr().out
    assert "reconciliation" in out
    assert "WQ-UNI-9001" in out


def test_main_json_output(fake_client, capsys):
    rc = main(["--format", "json"])
    assert rc == 0
    out = capsys.readouterr().out
    parsed = json.loads(out)
    assert parsed["total"] == 4
    assert "memory" in parsed["buckets"]
