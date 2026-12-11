"""
Tests for runtime/evf/upload_art17 Art.17 erasure executor — WQ-UNI-3026.

Per slice §4.3:
  - Submit erasure for org X → enumerate evf-uploads/X/... keys, delete via
    R2 client, emit evf_upload.purged per object, set store status ERASED.
  - R2 delete failure on at least one key → store status FAILED.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.gdpr.art17.engine import Art17Engine
from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureRequestTrigger,
    StoreErasureStatus,
)
from src.protocols.runtime.evf.upload_art17 import (
    EVF_UPLOAD_PREFIX,
    EVF_UPLOAD_STORE_ID,
    EvfErasureResult,
    execute_evf_uploads_erasure,
)


def _make_engine_with_pending_request(org_id: str) -> tuple[Art17Engine, str]:
    """Submit a request and pre-stage the cascading erasure with our store."""
    engine = Art17Engine()
    res = engine.submit_erasure_request(
        data_subject_id=f"actor_{org_id}",
        trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
    )
    request_id = res.erasure_request.request_id
    engine.execute_erasure(request_id, [EVF_UPLOAD_STORE_ID])
    return engine, request_id


class TestExecuteEvfUploadsErasure:
    def test_inputs_validated(self):
        engine = Art17Engine()
        with pytest.raises(ValueError):
            execute_evf_uploads_erasure(
                engine=engine,
                request_id="req",
                org_id="",
                r2_client=MagicMock(),
                bucket="b",
                audit_emit=lambda e: None,
            )
        with pytest.raises(ValueError):
            execute_evf_uploads_erasure(
                engine=engine,
                request_id="",
                org_id="org_a",
                r2_client=MagicMock(),
                bucket="b",
                audit_emit=lambda e: None,
            )

    def test_full_flow_deletes_and_emits_purged_per_object(self):
        engine, request_id = _make_engine_with_pending_request("org_a")

        # Two keys belonging to org_a.
        keys = [
            f"{EVF_UPLOAD_PREFIX}/org_a/sess_1/abc.pdf",
            f"{EVF_UPLOAD_PREFIX}/org_a/sess_2/def.pdf",
        ]
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {
            "Contents": [{"Key": k} for k in keys]
        }
        emitted: list[dict] = []

        result: EvfErasureResult = execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_a",
            r2_client=r2,
            bucket="evf-uploads-bucket",
            audit_emit=emitted.append,
        )

        # Verified per-object delete.
        assert r2.delete_object.call_count == 2
        delete_keys = {c.kwargs["Key"] for c in r2.delete_object.call_args_list}
        assert delete_keys == set(keys)
        # All deletes scoped to the same bucket.
        for c in r2.delete_object.call_args_list:
            assert c.kwargs["Bucket"] == "evf-uploads-bucket"

        # One purged event per deleted object.
        assert len(emitted) == 2
        for evt in emitted:
            assert evt["event_type"] == "evf_upload.purged"
            assert evt["org_id"] == "org_a"
            assert evt["retention_policy"] == "art17_erasure"
            assert evt["erasure_request_id"] == request_id

        # Store status updated to ERASED.
        assert result.status == StoreErasureStatus.ERASED
        assert result.keys_enumerated == 2
        assert result.keys_deleted == 2
        assert result.failures == []

        # Engine reflects ERASED for the store.
        per_store = engine.get_request(request_id).per_store_status
        assert per_store[EVF_UPLOAD_STORE_ID] == StoreErasureStatus.ERASED

    def test_partial_failure_marks_store_failed(self):
        engine, request_id = _make_engine_with_pending_request("org_b")
        keys = [
            f"{EVF_UPLOAD_PREFIX}/org_b/sess_1/aaa.pdf",
            f"{EVF_UPLOAD_PREFIX}/org_b/sess_2/bbb.pdf",
        ]
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {
            "Contents": [{"Key": k} for k in keys]
        }

        # First delete OK, second raises.
        def delete_side_effect(Bucket, Key):  # noqa: N803
            if Key.endswith("bbb.pdf"):
                raise RuntimeError("simulated R2 failure")

        r2.delete_object.side_effect = delete_side_effect

        emitted: list[dict] = []
        result = execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_b",
            r2_client=r2,
            bucket="bucket",
            audit_emit=emitted.append,
        )

        assert result.status == StoreErasureStatus.FAILED
        assert result.keys_deleted == 1
        # Failure recorded with key id and exception message.
        assert any("bbb.pdf" in f for f in result.failures)
        # Only one purged event emitted for the successful delete.
        assert len(emitted) == 1

        per_store = engine.get_request(request_id).per_store_status
        assert per_store[EVF_UPLOAD_STORE_ID] == StoreErasureStatus.FAILED

    def test_empty_prefix_marks_not_found(self):
        engine, request_id = _make_engine_with_pending_request("org_c")
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {"Contents": []}
        result = execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_c",
            r2_client=r2,
            bucket="bucket",
            audit_emit=lambda e: None,
        )
        assert result.status == StoreErasureStatus.NOT_FOUND
        assert result.keys_enumerated == 0
        r2.delete_object.assert_not_called()

    def test_list_objects_response_with_no_contents_key(self):
        """`list_objects_v2` may legitimately omit Contents for empty buckets."""
        engine, request_id = _make_engine_with_pending_request("org_d")
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {}  # no Contents key at all
        result = execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_d",
            r2_client=r2,
            bucket="bucket",
            audit_emit=lambda e: None,
        )
        assert result.status == StoreErasureStatus.NOT_FOUND

    def test_upload_id_resolver_used_when_provided(self):
        engine, request_id = _make_engine_with_pending_request("org_e")
        keys = [f"{EVF_UPLOAD_PREFIX}/org_e/sess_1/zzz.pdf"]
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {"Contents": [{"Key": k} for k in keys]}
        emitted: list[dict] = []
        execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_e",
            r2_client=r2,
            bucket="b",
            audit_emit=emitted.append,
            upload_id_resolver=lambda key: f"upload_for_{key}",
        )
        assert emitted[0]["upload_id"] == f"upload_for_{keys[0]}"

    def test_default_resolver_falls_back_to_sha_segment(self):
        engine, request_id = _make_engine_with_pending_request("org_f")
        keys = [f"{EVF_UPLOAD_PREFIX}/org_f/sess_1/deadbeef.pdf"]
        r2 = MagicMock()
        r2.list_objects_v2.return_value = {"Contents": [{"Key": k} for k in keys]}
        emitted: list[dict] = []
        execute_evf_uploads_erasure(
            engine=engine,
            request_id=request_id,
            org_id="org_f",
            r2_client=r2,
            bucket="b",
            audit_emit=emitted.append,
        )
        assert emitted[0]["upload_id"] == "deadbeef"

    def test_default_resolver_handles_keys_without_pdf_extension(self):
        from src.protocols.runtime.evf.upload_art17 import _sha_from_key

        assert _sha_from_key("evf-uploads/org_a/sess/abc.pdf") == "abc"
        assert _sha_from_key("evf-uploads/org_a/sess/abc") == "abc"
        assert _sha_from_key("abc") == "abc"
