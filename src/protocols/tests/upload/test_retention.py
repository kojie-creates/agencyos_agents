"""
Tests for runtime/upload/retention.py
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
import pytest

from src.protocols.runtime.upload.retention import (
    RetentionPolicy,
    UploadRetentionRecord,
    RetentionSweeper,
    RetentionError,
    PRECONFIRM_TTL,
    POSTCONFIRM_TTL,
)


class TestRetentionPolicy:
    def test_preconfirm_policy(self):
        policy = RetentionPolicy.PRECONFIRM
        assert policy.ttl_hours == 24
        assert policy.label == "24h"

    def test_postconfirm_policy(self):
        policy = RetentionPolicy.POSTCONFIRM
        assert policy.ttl_hours == 720  # 30 days per architect §6
        assert policy.label == "30d"


class TestUploadRetentionRecord:
    def test_default_is_preconfirm(self):
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
        )
        assert record.policy == RetentionPolicy.PRECONFIRM
        assert record.expires_at is not None

    def test_postconfirm_record(self):
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=True,
        )
        assert record.policy == RetentionPolicy.POSTCONFIRM

    def test_custom_ttl_overrides_policy(self):
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
            custom_ttl_hours=48,
        )
        assert record.policy.label == "24h"  # policy is still the enum member
        assert record.expires_at is not None


class TestRetentionSweeper:
    # Note: is_expired uses datetime.now(timezone.utc) at call time.
    # Tests pass explicit created_at times relative to "now" so they work
    # without a time-freezing fixture.

    def test_preconfirm_expired_detected(self):
        # Uploaded 25 hours ago — past 24h TTL
        created_at = datetime.now(timezone.utc) - timedelta(hours=25)
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
            created_at=created_at,
        )
        sweeper = RetentionSweeper(r2_client=MagicMock())
        assert sweeper.is_expired(record) is True

    def test_preconfirm_not_expired(self):
        # Uploaded 12 hours ago — within 24h TTL
        created_at = datetime.now(timezone.utc) - timedelta(hours=12)
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
            created_at=created_at,
        )
        sweeper = RetentionSweeper(r2_client=MagicMock())
        assert sweeper.is_expired(record) is False

    def test_postconfirm_expired(self):
        # Confirmed, 31 days ago — past 30d TTL
        created_at = datetime.now(timezone.utc) - timedelta(days=31)
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=True,
            created_at=created_at,
        )
        sweeper = RetentionSweeper(r2_client=MagicMock())
        assert sweeper.is_expired(record) is True

    def test_postconfirm_not_expired(self):
        # Confirmed, 10 days ago — within 30d TTL
        created_at = datetime.now(timezone.utc) - timedelta(days=10)
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=True,
            created_at=created_at,
        )
        sweeper = RetentionSweeper(r2_client=MagicMock())
        assert sweeper.is_expired(record) is False

    def test_sweep_runs_for_single_org(self):
        """Sweep is org-scoped: records for other orgs are not evaluated."""
        created_at = datetime.now(timezone.utc) - timedelta(hours=25)
        records = [
            # Other org, expired — should NOT be picked up
            UploadRetentionRecord(
                upload_id="upload_other",
                org_id="org_other",
                r2_key="evf-uploads/org_other/sess_abc/hash.pdf",
                confirmed=False,
                created_at=created_at,
            ),
            # Our org, expired — should be picked up
            UploadRetentionRecord(
                upload_id="upload_abc",
                org_id="org_abc",
                r2_key="evf-uploads/org_abc/sess_xyz/hash.pdf",
                confirmed=False,
                created_at=created_at,
            ),
        ]
        r2_client = MagicMock()
        sweeper = RetentionSweeper(r2_client=r2_client)
        sweep_results = sweeper.sweep_for_org("org_abc", records)
        assert len(sweep_results) == 1
        assert sweep_results[0].upload_id == "upload_abc"
        # R2 delete should only be called once (for our org)
        assert r2_client.delete_object.call_count == 1

    def test_sweep_only_calls_delete_for_expired(self):
        """Only expired records in the target org trigger R2 delete."""
        created_at_old = datetime.now(timezone.utc) - timedelta(hours=25)
        created_at_recent = datetime.now(timezone.utc) - timedelta(hours=1)
        records = [
            # Our org, expired
            UploadRetentionRecord(
                upload_id="upload_expired",
                org_id="org_abc",
                r2_key="evf-uploads/org_abc/sess_abc/hash1.pdf",
                confirmed=False,
                created_at=created_at_old,
            ),
            # Our org, NOT expired
            UploadRetentionRecord(
                upload_id="upload_recent",
                org_id="org_abc",
                r2_key="evf-uploads/org_abc/sess_abc/hash2.pdf",
                confirmed=False,
                created_at=created_at_recent,
            ),
        ]
        r2_client = MagicMock()
        sweeper = RetentionSweeper(r2_client=r2_client)
        sweep_results = sweeper.sweep_for_org("org_abc", records)
        assert len(sweep_results) == 2
        expired_results = [r for r in sweep_results if r.reason == "expired"]
        assert len(expired_results) == 1
        assert expired_results[0].upload_id == "upload_expired"
        assert r2_client.delete_object.call_count == 1

    def test_confirm_transitions_to_postconfirm(self):
        """Confirming an upload switches it to POSTCONFIRM TTL."""
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
        )
        assert record.policy == RetentionPolicy.PRECONFIRM
        record.confirmed = True
        assert record.policy == RetentionPolicy.POSTCONFIRM

    def test_discard_immediate_delete(self):
        """Discarded uploads should be deleted immediately (no retention sweep)."""
        record = UploadRetentionRecord(
            upload_id="upload_abc",
            org_id="org_xyz",
            r2_key="evf-uploads/org_xyz/sess_abc/hash.pdf",
            confirmed=False,
            discarded=True,
        )
        sweeper = RetentionSweeper(r2_client=MagicMock())
        assert record.discarded is True
        assert sweeper.is_expired(record) is True  # discarded => immediately expired


class TestRetentionConstants:
    def test_preconfirm_ttl_hours(self):
        assert PRECONFIRM_TTL == 24

    def test_postconfirm_ttl_hours(self):
        assert POSTCONFIRM_TTL == 720  # 30 days * 24 hours = 720 (per architect §6)


class TestRecordPolicyEdgeCases:
    def test_discarded_record_policy_is_preconfirm(self):
        # Covers retention.py line 89: discarded short-circuit in policy property.
        record = UploadRetentionRecord(
            upload_id="u1",
            org_id="org",
            r2_key="evf-uploads/org/s/x.pdf",
            discarded=True,
            confirmed=True,  # Even if confirmed, discarded wins
        )
        assert record.policy == RetentionPolicy.PRECONFIRM


class TestSweeperR2Failure:
    def test_r2_delete_exception_is_swallowed(self):
        # Covers retention.py lines 184-187: R2 delete exception path.
        # The sweeper logs the error but does not fail the job; the result
        # for that record is recorded with deleted=False.
        r2 = MagicMock()
        r2.delete_object.side_effect = RuntimeError("R2 unavailable")
        sweeper = RetentionSweeper(r2_client=r2)

        old = datetime.now(timezone.utc) - timedelta(hours=PRECONFIRM_TTL + 1)
        record = UploadRetentionRecord(
            upload_id="u1",
            org_id="org",
            r2_key="evf-uploads/org/s/x.pdf",
            created_at=old,
        )
        results = sweeper.sweep_for_org("org", [record])
        assert len(results) == 1
        assert results[0].deleted is False
        assert results[0].reason == "expired"
        r2.delete_object.assert_called_once_with("evf-uploads/org/s/x.pdf")
