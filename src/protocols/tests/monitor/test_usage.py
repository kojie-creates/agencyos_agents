"""Tests for WQ-UNI-3074: Usage metering store."""
from __future__ import annotations
import json
import os
import pytest
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

from monitor.usage import (
    UsageRecord,
    load_all,
    increment,
    get_record,
    set_storage_bytes,
)


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    metering_file = str(tmp_path / "usage_records.json")
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", metering_file)
    yield


def _fixed_period(monkeypatch):
    """Pin _current_period to 2026-04 so tests are deterministic."""
    monkeypatch.setattr(
        "monitor.usage._current_period",
        lambda: ("2026-04-01T00:00:00Z", "2026-05-01T00:00:00Z"),
    )


# ---------------------------------------------------------------------------
# increment
# ---------------------------------------------------------------------------

def test_increment_defaults_to_current_period():
    """increment with no period args uses current month."""
    record = increment("org-1", submission_count=1)
    assert record.org_id == "org-1"
    assert record.submission_count == 1
    assert record.period_start  # ISO8601
    assert record.period_end    # ISO8601


def test_increment_accumulates(monkeypatch):
    _fixed_period(monkeypatch)
    increment("org-1", submission_count=1)
    record = increment("org-1", submission_count=2)
    assert record.submission_count == 3


def test_increment_multiple_dimensions(monkeypatch):
    _fixed_period(monkeypatch)
    record = increment(
        "org-1",
        evaluation_count=5,
        submission_count=2,
        upload_count=1,
    )
    assert record.evaluation_count == 5
    assert record.submission_count == 2
    assert record.upload_count == 1
    assert record.export_count == 0
    assert record.sdk_invocations == 0


def test_increment_org_isolation(monkeypatch):
    _fixed_period(monkeypatch)
    increment("org-1", submission_count=10)
    increment("org-2", submission_count=3)
    r1 = increment("org-1", submission_count=1)
    r2 = increment("org-2", submission_count=1)
    assert r1.submission_count == 11
    assert r2.submission_count == 4


def test_increment_overwrites_storage_bytes(monkeypatch):
    _fixed_period(monkeypatch)
    r1 = set_storage_bytes("org-1", 1024)
    assert r1.storage_bytes == 1024
    r2 = set_storage_bytes("org-1", 2048)
    assert r2.storage_bytes == 2048


# ---------------------------------------------------------------------------
# get_record
# ---------------------------------------------------------------------------

def test_get_record_nonexistent_org():
    """get_record returns None for an org with no usage data."""
    rec = get_record("nonexistent-org")
    assert rec is None


def test_get_record_returns_persisted(monkeypatch):
    _fixed_period(monkeypatch)
    increment("org-1", submission_count=7)
    rec = get_record("org-1")
    assert rec is not None
    assert rec.submission_count == 7


def test_get_record_with_explicit_period(monkeypatch):
    _fixed_period(monkeypatch)
    increment("org-1", submission_count=3)
    rec = get_record("org-1", period_start="2026-04-01T00:00:00Z")
    assert rec is not None
    assert rec.submission_count == 3


# ---------------------------------------------------------------------------
# load_all
# ---------------------------------------------------------------------------

def test_load_all_empty():
    assert load_all() == {}


def test_load_all_returns_all_orgs(monkeypatch):
    _fixed_period(monkeypatch)
    increment("org-1", submission_count=1)
    increment("org-2", evaluation_count=5)
    all_records = load_all()
    assert "org-1" in all_records
    assert "org-2" in all_records
    assert len(all_records) == 2


# ---------------------------------------------------------------------------
# period boundaries
# ---------------------------------------------------------------------------

def test_periods_are_independent(monkeypatch):
    """Records in different periods for the same org are separate."""
    period_a = ("2026-03-01T00:00:00Z", "2026-04-01T00:00:00Z")
    period_b = ("2026-04-01T00:00:00Z", "2026-05-01T00:00:00Z")

    increment("org-1", submission_count=5, period_start=period_a[0], period_end=period_a[1])
    increment("org-1", submission_count=3, period_start=period_b[0], period_end=period_b[1])

    ra = get_record("org-1", period_start=period_a[0])
    rb = get_record("org-1", period_start=period_b[0])
    assert ra is not None and rb is not None
    assert ra.submission_count == 5
    assert rb.submission_count == 3


# ---------------------------------------------------------------------------
# round-trip persistence
# ---------------------------------------------------------------------------

def test_persistence_round_trip(tmp_path, monkeypatch):
    """Written data survives a reload via load_all."""
    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))

    _fixed_period(monkeypatch)
    increment("org-1", submission_count=42)

    # Fresh load from disk
    all_records = load_all()
    assert all_records["org-1"]["2026-04-01T00:00:00Z"].submission_count == 42


# ---------------------------------------------------------------------------
# Integration: monitor.runner.submit() writes usage records
# ---------------------------------------------------------------------------

def _make_minimal_workflow():
    """Build a minimal WorkflowAuditInput for testing."""
    from audit.schema import (
        WorkflowAuditInput, WorkflowStep,
        InputSource, VerificationMethod, HandoffType,
    )
    return WorkflowAuditInput(
        workflow_name="test_usage_workflow",
        description="",
        steps=[
            WorkflowStep(
                step_id="s1",
                step_name="Step 1",
                input_source=InputSource.SYSTEM_GENERATED,
                input_fields=["data"],
                transformation="process",
                output_fields=["result"],
                output_consumer="none",
                verification_method=VerificationMethod.AUTOMATED_CHECK,
                handoff_type=HandoffType.DOCUMENTED,
                authority_binding="system",
            )
        ],
    )


def test_submit_increments_submission_count(tmp_path, monkeypatch):
    """Calling monitor.runner.submit() writes a usage record with submission_count=1."""
    from monitor import org as org_module
    from monitor import runner as runner_module

    # Isolate both orgs and usage paths
    orgs_file = tmp_path / "orgs.json"
    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr(org_module, "_ORGS_PATH", str(orgs_file))
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))
    monkeypatch.setattr("monitor.runner.usage_increment", lambda org_id, **kw: increment(org_id, **kw))

    org, _ = org_module.create_org("test-org-usage")
    workflow = _make_minimal_workflow()
    runner_module.submit(workflow, org_id=org.org_id)

    # Load back and verify
    records = load_all()
    assert org.org_id in records
    period_key = list(records[org.org_id].keys())[0]
    assert records[org.org_id][period_key].submission_count >= 1


def test_multiple_submissions_accumulate(tmp_path, monkeypatch):
    """Two submissions produce submission_count=2."""
    from monitor import org as org_module
    from monitor import runner as runner_module

    orgs_file = tmp_path / "orgs.json"
    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr(org_module, "_ORGS_PATH", str(orgs_file))
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))
    monkeypatch.setattr("monitor.runner.usage_increment", lambda org_id, **kw: increment(org_id, **kw))

    org, _ = org_module.create_org("test-org-accumulate")
    workflow = _make_minimal_workflow()
    runner_module.submit(workflow, org_id=org.org_id)
    runner_module.submit(workflow, org_id=org.org_id)

    records = load_all()
    period_key = list(records[org.org_id].keys())[0]
    assert records[org.org_id][period_key].submission_count == 2


def test_submit_fail_closed_starter_no_usage_leak(tmp_path, monkeypatch):
    """Starter at 5 cap fails before writing usage record."""
    from monitor import org as org_module
    from monitor import runner as runner_module

    orgs_file = tmp_path / "orgs.json"
    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr(org_module, "_ORGS_PATH", str(orgs_file))
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))
    monkeypatch.setattr("monitor.runner.usage_increment", lambda org_id, **kw: increment(org_id, **kw))

    org, _ = org_module.create_org("test-starter-cap")
    # Manually set total_submissions to 5 to trigger the cap
    org.total_submissions = 5
    orgs = org_module.load_orgs()
    orgs[org.org_id] = org
    org_module.save_orgs(orgs)

    workflow = _make_minimal_workflow()
    with pytest.raises(ValueError, match="Starter submission limit reached"):
        runner_module.submit(workflow, org_id=org.org_id)

    # Usage record should NOT have been written (error was raised before increment)
    assert load_all() == {}


# ---------------------------------------------------------------------------
# Integration: upload endpoint usage counter
# ---------------------------------------------------------------------------


def _minimal_pdf(text: str = "") -> bytes:
    """Build valid minimal PDF bytes for testing."""
    tb = text.encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n",
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n",
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]"
        b"/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n",
        (b"4 0 obj<</Length " + str(len(tb) + 38).encode()
         + b">>stream\nBT/F1 12 Tf 100 700 Td("
         + tb + b")Tj ET\nendstream\nendobj\n"),
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n",
    ]
    h = b"%PDF-1.4\n"
    bd = b"".join(objs)
    off = [len(h)]
    for o in objs:
        off.append(off[-1] + len(o))
    off.pop()
    xr = b"xref\n0 " + str(len(objs) + 1).encode() + b"\n"
    xr += b"0000000000 65535 f \n"
    for o in off:
        xr += f"{o:010d} 00000 n \n".encode()
    tr = b"trailer<</Size " + str(len(objs) + 1).encode() + b"/Root 1 0 R>>\n"
    xs = len(h) + len(bd)
    return h + bd + xr + tr + b"startxref\n" + str(xs).encode() + b"\n%%EOF\n"


def test_upload_endpoint_writes_usage_count(tmp_path, monkeypatch):
    """Successful handle_workflow_upload writes upload_count=1."""
    from src.protocols.runtime.workflow.upload_endpoint import handle_workflow_upload

    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))

    pdf = _minimal_pdf("Workflow Name")
    with patch("runtime.workflow.upload_endpoint.check_and_record") as mock_check:
        with patch("runtime.workflow.upload_endpoint.put_object") as mock_put:
            with patch("runtime.workflow.upload_endpoint.emit_upload_event"):
                mock_put.return_value = MagicMock(
                    object_key="workflow-uploads/org1/sess123/abc.pdf",
                    sha256="abc123",
                    size=100,
                )
                result = handle_workflow_upload(
                    file_bytes=pdf,
                    org_id="test-org-upload",
                    actor_user_id="user1",
                )

    assert result.status == "ok"
    records = load_all()
    assert "test-org-upload" in records
    period_key = list(records["test-org-upload"].keys())[0]
    assert records["test-org-upload"][period_key].upload_count >= 1


def test_upload_endpoint_rate_limited_does_not_write_usage(tmp_path, monkeypatch):
    """Rate-limited upload does not increment usage counter."""
    from src.protocols.runtime.workflow.upload_endpoint import handle_workflow_upload
    from src.protocols.runtime.storage.uploads.rate_limit import RateLimitExceeded

    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))

    pdf = _minimal_pdf("Workflow Name")
    with patch("runtime.workflow.upload_endpoint.check_and_record",
               side_effect=RateLimitExceeded):
        result = handle_workflow_upload(
            file_bytes=pdf,
            org_id="test-org-rate-limited",
            actor_user_id="user1",
        )

    assert result.status == "rate_limited"
    assert load_all() == {}


# ---------------------------------------------------------------------------
# Integration: EVF REST API evaluation + SDK counters
# ---------------------------------------------------------------------------


def test_evf_submit_writes_evaluation_and_sdk_counters(tmp_path, monkeypatch):
    """Successful EVF submit via REST API writes evaluation_count + sdk_invocations=1."""
    from src.protocols.runtime.evf.rest_api import create_app
    from src.protocols.runtime.evf.test_wq_uni_251_evf_api import _ALL_REQUIRED_10_DOMAIN_FIELDS
    from fastapi.testclient import TestClient
    from monitor.org import Organization, PlanTier

    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))

    # Seed an org so the submit endpoint can resolve session_organisation -> org_id.
    from datetime import timedelta
    _org_id = "evf-test-org"
    _org = Organization(
        org_id=_org_id,
        api_key_hash="",
        name="evf-test-org",
        created_at=datetime.now(timezone.utc).isoformat(),
        plan_tier=PlanTier.STARTER,
        workflow_quota_ceiling=1,
        starter_expires_at=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        total_submissions=0,
        api_keys=[],
        active_raw_key=None,
    )
    monkeypatch.setattr("monitor.org.load_orgs", lambda: {_org_id: _org})

    app = create_app()
    client = TestClient(app)

    # Build a FLAT payload with session_organisation
    flat = dict(_ALL_REQUIRED_10_DOMAIN_FIELDS)
    flat.update({
        "session_organisation": "evf-test-org",
        "session_primary_contact": "Alice",
        "session_role_title": "Practitioner",
        "session_date_of_intake": "2026-04-26",
        "session_completed_by": "Alice",
        "session_reference": "WQ-3074-TEST",
        "instrument_id": "evf-intake-v2-niti",
        "instrument_version": "1.0",
        "assessment_type": "initial",
    })

    response = client.post(
        "/api/evf/sessions/WQ-3074-TEST/submit",
        json={"field_values": flat},
    )
    assert response.status_code == 200, response.text

    # Verify usage counters were written for the org from session_organisation
    records = load_all()
    assert "evf-test-org" in records, f"org not found in {list(records.keys())}"
    period_key = list(records["evf-test-org"].keys())[0]
    rec = records["evf-test-org"][period_key]
    assert rec.evaluation_count >= 1, f"evaluation_count={rec.evaluation_count}"
    assert rec.sdk_invocations >= 1, f"sdk_invocations={rec.sdk_invocations}"


# ---------------------------------------------------------------------------
# Integration: storage_bytes counter via put_object
# ---------------------------------------------------------------------------


def test_put_object_writes_storage_bytes(tmp_path, monkeypatch):
    """put_object() writes storage_bytes counter via lazy import."""
    from src.protocols.runtime.storage.uploads.primitives import put_object

    metering_file = tmp_path / "usage_records.json"
    monkeypatch.setattr("monitor.usage._METERING_RECORDS_PATH", str(metering_file))

    from unittest.mock import MagicMock
    fake_client = MagicMock()
    fake_client.bucket = "test-bucket"
    fake_client.s3.put_object.return_value = None

    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 1\ntrailer\n<<>>\n%%EOF"

    put_object(
        subsystem="workflow",
        org_id="storage-test-org",
        session_id="sess-storage-1",
        file_bytes=pdf_bytes,
        content_type="application/pdf",
        client=fake_client,
    )

    records = load_all()
    assert "storage-test-org" in records
    period_key = list(records["storage-test-org"].keys())[0]
    assert records["storage-test-org"][period_key].storage_bytes == len(pdf_bytes)

