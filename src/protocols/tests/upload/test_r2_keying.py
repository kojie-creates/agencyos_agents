"""
Tests for runtime/upload/r2_keying.py
"""

import hashlib
import pytest

from src.protocols.runtime.upload.r2_keying import (
    UploadKey,
    build_upload_key,
    parse_upload_key,
    InvalidKeyError,
)


class TestBuildUploadKey:
    def test_evf_key_format(self):
        key = build_upload_key(
            subsystem="evf",
            org_id="org_abc123",
            session_id="sess_xyz789",
            file_bytes=b"hello world",
        )
        assert key.startswith("evf-uploads/org_abc123/sess_xyz789/")
        assert key.endswith(".pdf")
        # sha256 of b"hello world"
        expected_sha = hashlib.sha256(b"hello world").hexdigest()
        assert expected_sha in key

    def test_workflow_key_format(self):
        key = build_upload_key(
            subsystem="workflow",
            org_id="org_abc123",
            session_id="sess_xyz789",
            file_bytes=b"pdf content",
        )
        assert key.startswith("workflow-uploads/org_abc123/sess_xyz789/")
        assert key.endswith(".pdf")

    def test_key_contains_sha256_suffix(self):
        content = b"test content for sha"
        sha = hashlib.sha256(content).hexdigest()
        key = build_upload_key(
            subsystem="evf",
            org_id="org_abc",
            session_id="sess_123",
            file_bytes=content,
        )
        assert key.endswith(f"{sha}.pdf")

    def test_different_content_different_key(self):
        key1 = build_upload_key(
            subsystem="evf", org_id="org", session_id="sess", file_bytes=b"content1"
        )
        key2 = build_upload_key(
            subsystem="evf", org_id="org", session_id="sess", file_bytes=b"content2"
        )
        assert key1 != key2

    def test_docx_extension(self):
        key = build_upload_key(
            subsystem="evf",
            org_id="org_abc",
            session_id="sess_xyz",
            file_bytes=b"docx content",
            extension="docx",
        )
        assert key.startswith("evf-uploads/org_abc/sess_xyz/")
        assert key.endswith(".docx")

    def test_xlsx_extension(self):
        key = build_upload_key(
            subsystem="evf",
            org_id="org_abc",
            session_id="sess_xyz",
            file_bytes=b"xlsx content",
            extension="xlsx",
        )
        assert key.startswith("evf-uploads/org_abc/sess_xyz/")
        assert key.endswith(".xlsx")

    def test_default_extension_is_pdf(self):
        key = build_upload_key(
            subsystem="evf",
            org_id="org_abc",
            session_id="sess_xyz",
            file_bytes=b"default ext",
        )
        assert key.endswith(".pdf")


class TestParseUploadKey:
    def test_parses_valid_key(self):
        sha = hashlib.sha256(b"test").hexdigest()
        key = f"evf-uploads/org_abc/sess_xyz/{sha}.pdf"
        parsed = parse_upload_key(key)
        assert parsed.subsystem == "evf"
        assert parsed.org_id == "org_abc"
        assert parsed.session_id == "sess_xyz"
        assert parsed.sha256 == sha

    def test_rejects_missing_subsystem(self):
        with pytest.raises(InvalidKeyError):
            parse_upload_key("org_abc/sess_xyz/somehash.pdf")

    def test_rejects_missing_org(self):
        with pytest.raises(InvalidKeyError):
            parse_upload_key("evf-uploads//sess_xyz/somehash.pdf")

    def test_rejects_invalid_sha_length(self):
        with pytest.raises(InvalidKeyError):
            parse_upload_key("evf-uploads/org_abc/sess_xyz/abc.pdf")

    def test_rejects_unsupported_extension(self):
        sha = hashlib.sha256(b"test").hexdigest()
        with pytest.raises(InvalidKeyError):
            parse_upload_key(f"evf-uploads/org_abc/sess_xyz/{sha}.txt")
        with pytest.raises(InvalidKeyError):
            parse_upload_key(f"evf-uploads/org_abc/sess_xyz/{sha}.png")

    def test_parses_docx_extension(self):
        sha = hashlib.sha256(b"docx content").hexdigest()
        key = f"evf-uploads/org_abc/sess_xyz/{sha}.docx"
        parsed = parse_upload_key(key)
        assert parsed.subsystem == "evf"
        assert parsed.extension == "docx"

    def test_parses_xlsx_extension(self):
        sha = hashlib.sha256(b"xlsx content").hexdigest()
        key = f"evf-uploads/org_abc/sess_xyz/{sha}.xlsx"
        parsed = parse_upload_key(key)
        assert parsed.subsystem == "evf"
        assert parsed.extension == "xlsx"

    def test_roundtrips_through_build(self):
        original = build_upload_key(
            subsystem="evf",
            org_id="org_abc123",
            session_id="sess_xyz789",
            file_bytes=b"roundtrip test",
        )
        parsed = parse_upload_key(original)
        assert parsed.subsystem == "evf"
        assert parsed.org_id == "org_abc123"
        assert parsed.session_id == "sess_xyz789"
        rebuilt = build_upload_key(
            subsystem=parsed.subsystem,
            org_id=parsed.org_id,
            session_id=parsed.session_id,
            file_bytes=b"roundtrip test",  # same bytes
        )
        assert rebuilt == original


class TestUploadKey:
    def test_upload_key_equality(self):
        sha = hashlib.sha256(b"x").hexdigest()
        key1 = UploadKey(
            subsystem="evf",
            org_id="org",
            session_id="sess",
            sha256=sha,
        )
        key2 = UploadKey(
            subsystem="evf",
            org_id="org",
            session_id="sess",
            sha256=sha,
        )
        assert key1 == key2

    def test_upload_key_inequality(self):
        sha1 = hashlib.sha256(b"x").hexdigest()
        sha2 = hashlib.sha256(b"y").hexdigest()
        key1 = UploadKey(subsystem="evf", org_id="org", session_id="sess", sha256=sha1)
        key2 = UploadKey(subsystem="evf", org_id="org", session_id="sess", sha256=sha2)
        assert key1 != key2

    def test_upload_key_str(self):
        sha = hashlib.sha256(b"x").hexdigest()
        key = UploadKey(subsystem="evf", org_id="org", session_id="sess", sha256=sha)
        assert str(key) == f"evf-uploads/org/sess/{sha}.pdf"


class TestParseEdgeCases:
    def test_empty_key_raises(self):
        # Covers r2_keying.py line 109: empty key short-circuit.
        from src.protocols.runtime.upload.r2_keying import parse_upload_key, InvalidKeyError
        with pytest.raises(InvalidKeyError) as exc_info:
            parse_upload_key("")
        assert "empty" in str(exc_info.value)

    def test_whitespace_only_key_raises(self):
        from src.protocols.runtime.upload.r2_keying import parse_upload_key, InvalidKeyError
        with pytest.raises(InvalidKeyError):
            parse_upload_key("   ")


class TestExtractKeyComponents:
    def test_extract_returns_tuple(self):
        # Covers r2_keying.py lines 136-137: extract_key_components body.
        from src.protocols.runtime.upload.r2_keying import extract_key_components
        sha = hashlib.sha256(b"payload").hexdigest()
        key = f"evf-uploads/org_a/sess_1/{sha}.pdf"
        result = extract_key_components(key)
        assert result == ("evf", "org_a", "sess_1", sha, "pdf")
        assert isinstance(result, tuple)

    def test_extract_with_docx_extension(self):
        from src.protocols.runtime.upload.r2_keying import extract_key_components
        sha = hashlib.sha256(b"doc content").hexdigest()
        key = f"evf-uploads/org_a/sess_1/{sha}.docx"
        result = extract_key_components(key)
        assert result == ("evf", "org_a", "sess_1", sha, "docx")

    def test_extract_with_xlsx_extension(self):
        from src.protocols.runtime.upload.r2_keying import extract_key_components
        sha = hashlib.sha256(b"xls content").hexdigest()
        key = f"evf-uploads/org_a/sess_1/{sha}.xlsx"
        result = extract_key_components(key)
        assert result == ("evf", "org_a", "sess_1", sha, "xlsx")
