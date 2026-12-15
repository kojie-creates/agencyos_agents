"""
Tests for runtime/upload/isolation.py
"""

import hashlib
import pytest

from src.protocols.runtime.upload.isolation import (
    OrgScopeError,
    check_org_scope,
    validate_upload_key_for_org,
)


class TestCheckOrgScope:
    def test_key_matches_org_passes(self):
        # No exception raised
        check_org_scope(
            key="evf-uploads/org_abc/sess_xyz/abc123.pdf",
            org_id="org_abc",
        )

    def test_key_mismatch_raises(self):
        with pytest.raises(OrgScopeError) as exc_info:
            check_org_scope(
                key="evf-uploads/org_abc/sess_xyz/abc123.pdf",
                org_id="org_malicious",
            )
        assert "org_abc" in str(exc_info.value)
        assert "org_malicious" in str(exc_info.value)

    def test_key_with_different_subsystem(self):
        # Different subsystem but same org — should pass
        check_org_scope(
            key="workflow-uploads/org_abc/sess_xyz/abc123.pdf",
            org_id="org_abc",
        )

    def test_empty_key_raises(self):
        with pytest.raises(OrgScopeError):
            check_org_scope(key="", org_id="org_abc")

    def test_key_with_empty_org_segment(self):
        # Key has empty second segment — this is an malformed key
        with pytest.raises(OrgScopeError):
            check_org_scope(
                key="evf-uploads//sess_xyz/abc123.pdf",
                org_id="org_abc",
            )


class TestValidateUploadKeyForOrg:
    def test_valid_key_returns_parsed(self):
        import hashlib
        sha = hashlib.sha256(b"test content").hexdigest()
        key = f"evf-uploads/org_abc/sess_xyz/{sha}.pdf"
        result = validate_upload_key_for_org(key, "org_abc")
        assert result.subsystem == "evf"
        assert result.org_id == "org_abc"
        assert result.session_id == "sess_xyz"

    def test_mismatched_org_raises(self):
        sha = hashlib.sha256(b"test").hexdigest()
        key = f"evf-uploads/org_abc/sess_xyz/{sha}.pdf"
        with pytest.raises(OrgScopeError):
            validate_upload_key_for_org(key, "org_wrong")

    def test_invalid_key_format_raises(self):
        from src.protocols.runtime.upload.r2_keying import InvalidKeyError
        with pytest.raises(InvalidKeyError):
            validate_upload_key_for_org("not-a-valid-key", "org_abc")


class TestCheckOrgScopeEdgeCases:
    def test_too_few_segments_raises(self):
        # Covers isolation.py line 68: len(segments) < 2 branch.
        from src.protocols.runtime.upload.isolation import check_org_scope, OrgScopeError
        with pytest.raises(OrgScopeError) as exc_info:
            check_org_scope("nopath", "org_abc")
        assert "too few path segments" in str(exc_info.value)
