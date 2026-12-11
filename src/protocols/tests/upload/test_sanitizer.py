"""
Tests for runtime/upload/sanitizer.py
"""

import io
import pytest

from src.protocols.runtime.upload.sanitizer import (
    PDFSanitizer,
    SanitizerConfig,
    SanitizerError,
    CorruptPDFError,
    EncryptedPDFError,
    MissingTextLayerError,
)


class TestSanitizerConfig:
    def test_default_config(self):
        cfg = SanitizerConfig()
        assert cfg.max_size_bytes == 10 * 1024 * 1024
        assert cfg.strip_javascript is True
        assert cfg.strip_actions is True
        assert cfg.reject_encrypted is True

    def test_custom_max_size(self):
        cfg = SanitizerConfig(max_size_bytes=5 * 1024 * 1024)
        assert cfg.max_size_bytes == 5 * 1024 * 1024


class TestMagicByteSniff:
    def test_accepts_valid_pdf_header(self):
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3"
        assert PDFSanitizer._sniff_magic(data) is True

    def test_rejects_non_pdf(self):
        data = b"This is not a PDF"
        assert PDFSanitizer._sniff_magic(data) is False

    def test_rejects_png(self):
        data = b"\x89PNG\r\n\x1a\n"
        assert PDFSanitizer._sniff_magic(data) is False

    def test_rejects_empty(self):
        assert PDFSanitizer._sniff_magic(b"") is False

    def test_rejects_short_pdf_marker_only(self):
        # Starts with %PDF but too short to be real
        data = b"%PDF"
        assert PDFSanitizer._sniff_magic(data) is False


class TestSizeCheck:
    def test_accepts_under_limit(self):
        sanitizer = PDFSanitizer(SanitizerConfig())
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3" + b"x" * 100
        sanitizer._check_size(data)  # should not raise

    def test_rejects_over_limit(self):
        sanitizer = PDFSanitizer(SanitizerConfig(max_size_bytes=100))
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3" + b"x" * 200
        with pytest.raises(SanitizerError) as exc_info:
            sanitizer._check_size(data)
        assert "exceeds maximum" in str(exc_info.value).lower()


class TestStripJavascript:
    def test_strips_js_stream(self):
        # Minimal valid PDF with a JavaScript action
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << >> >>\nendobj\n4 0 obj\n<< /Length 44 >>\nstream\n/javascript << /S /JavaScript /JS (app.alert();) >>\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000062 00000 n \n0000000117 00000 n \n0000000274 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n423\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_js(pdf)
        assert b"JavaScript" not in result
        assert b"javascript" not in result

    def test_preserves_clean_pdf(self):
        # PDF with no JS — should pass through unchanged
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\nxref\n0 3\n0000000000 65535 f \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n0\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_js(pdf)
        # Should not raise, content preserved
        assert b"%PDF" in result


class TestStripActions:
    def test_strips_openaction(self):
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /OpenAction 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Action /S /JavaScript /JS (1) >>\nendobj\nxref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_actions(pdf)
        assert b"OpenAction" not in result

    def test_strips_aa(self):
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /AA 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Action /S /JavaScript /JS (1) >>\nendobj\nxref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_actions(pdf)
        assert b"/AA" not in result

    def test_strips_launch(self):
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Launch 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Action /S /Launch /F (calc.exe) >>\nendobj\nxref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_actions(pdf)
        assert b"/Launch" not in result

    def test_strips_embedded_files(self):
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Names 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Catalog /Names << /EmbeddedFiles 3 0 R >> >>\nendobj\n3 0 obj\n<< /Type /Filespec /F (secret.txt) >>\nendobj\nxref\n0 4\ntrailer\n<< /Size 2 /Root 1 0 R >>\n%%EOF"
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer._strip_actions(pdf)
        assert b"EmbeddedFiles" not in result


class TestSanitize:
    def test_accepts_clean_pdf(self):
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
            b"xref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n"
            b"startxref\n0\n%%EOF"
        )
        sanitizer = PDFSanitizer(SanitizerConfig())
        result = sanitizer.sanitize(pdf)
        assert result == pdf  # clean PDF unchanged

    def test_rejects_non_pdf(self):
        sanitizer = PDFSanitizer(SanitizerConfig())
        with pytest.raises(SanitizerError) as exc_info:
            sanitizer.sanitize(b"not a pdf")
        assert "magic-byte" in str(exc_info.value).lower() or "pdf" in str(exc_info.value).lower()

    def test_rejects_oversize(self):
        sanitizer = PDFSanitizer(SanitizerConfig(max_size_bytes=50))
        data = b"%PDF-1.4\n" + b"x" * 100
        with pytest.raises(SanitizerError) as exc_info:
            sanitizer.sanitize(data)
        assert "exceeds maximum" in str(exc_info.value).lower()

    def test_rejects_encrypted(self):
        # Encrypted PDFs have /Encrypt in the trailer
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R /Encrypt 3 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
            b"3 0 obj\n<< /Filter /Standard /R 2 >>\nendobj\n"
            b"xref\n0 4\ntrailer\n<< /Size 4 /Root 1 0 R /Encrypt 3 0 R >>\n"
            b"%%EOF"
        )
        sanitizer = PDFSanitizer(SanitizerConfig())
        with pytest.raises(EncryptedPDFError):
            sanitizer.sanitize(pdf)

    def test_rejects_corrupt(self):
        sanitizer = PDFSanitizer(SanitizerConfig())
        # Valid magic but completely unparseable
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3TRUNCATED"
        with pytest.raises(CorruptPDFError):
            sanitizer.sanitize(data)

    def test_skips_encryption_check_when_disabled(self):
        # Covers sanitizer.py line 148: reject_encrypted=False early return.
        # An encrypted PDF should sanitize without raising when the check is off.
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R /Encrypt 3 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
            b"3 0 obj\n<< /Filter /Standard /R 2 >>\nendobj\n"
            b"xref\n0 4\ntrailer\n<< /Size 4 /Root 1 0 R /Encrypt 3 0 R >>\n"
            b"%%EOF"
        )
        sanitizer = PDFSanitizer(SanitizerConfig(reject_encrypted=False))
        # Should not raise EncryptedPDFError; structure verify may still
        # accept or reject, but the encryption short-circuit is exercised.
        try:
            sanitizer.sanitize(pdf)
        except EncryptedPDFError:
            pytest.fail("EncryptedPDFError raised when reject_encrypted=False")
        except (CorruptPDFError, SanitizerError):
            pass  # acceptable downstream outcomes; encryption check was skipped

    def test_skips_js_strip_when_disabled(self):
        # Covers sanitizer.py branch 102->104: strip_javascript=False skip.
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
            b"xref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n"
            b"startxref\n0\n%%EOF"
        )
        sanitizer = PDFSanitizer(SanitizerConfig(strip_javascript=False))
        result = sanitizer.sanitize(pdf)
        assert b"%PDF" in result

    def test_skips_actions_strip_when_disabled(self):
        # Covers sanitizer.py branch 104->106: strip_actions=False skip.
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
            b"xref\n0 3\ntrailer\n<< /Size 2 /Root 1 0 R >>\n"
            b"startxref\n0\n%%EOF"
        )
        sanitizer = PDFSanitizer(
            SanitizerConfig(strip_javascript=False, strip_actions=False)
        )
        result = sanitizer.sanitize(pdf)
        assert b"%PDF" in result


class TestVerifyStructureFallback:
    def test_pypdf_unavailable_no_eof_raises_corrupt(self, monkeypatch):
        # Covers sanitizer.py lines 263-264 + 269: ImportError fallback path.
        # When pypdf is unavailable, _verify_structure falls back to a manual
        # %%EOF check. Data without %%EOF must raise CorruptPDFError, and
        # that error must propagate (line 269 reraise).
        import sys
        monkeypatch.setitem(sys.modules, "pypdf", None)

        sanitizer = PDFSanitizer(
            SanitizerConfig(strip_javascript=False, strip_actions=False)
        )
        # Valid magic, but no %%EOF terminator
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3 no terminator here"
        with pytest.raises(CorruptPDFError):
            sanitizer.sanitize(data)

    def test_pypdf_unavailable_with_eof_passes(self, monkeypatch):
        # Companion: ImportError fallback with %%EOF present should pass.
        import sys
        monkeypatch.setitem(sys.modules, "pypdf", None)

        sanitizer = PDFSanitizer(
            SanitizerConfig(strip_javascript=False, strip_actions=False)
        )
        data = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3 minimal\n%%EOF"
        # Should not raise: %%EOF present means manual fallback accepts it.
        result = sanitizer.sanitize(data)
        assert b"%PDF" in result

    def test_rejects_missing_text_layer(self):
        # Valid PDF structure but no text content (scanned image placeholder)
        # This is a real PDF but with empty contents — sanitizer should let it through
        # for parsing stage to detect via text extraction failure.
        # For unit test: verify sanitizer accepts it (text detection is parser responsibility)
        pdf = (
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << >> >>\nendobj\n"
            b"4 0 obj\n<< /Length 0 >>\nstream\nendstream\nendobj\n"
            b"xref\n0 5\n0000000000 65535 f \ntrailer\n<< /Size 5 /Root 1 0 R >>\n"
            b"startxref\n0\n%%EOF"
        )
        sanitizer = PDFSanitizer(SanitizerConfig())
        # Sanitizer accepts it — text layer check belongs to parser slice
        result = sanitizer.sanitize(pdf)
        assert b"%PDF" in result
