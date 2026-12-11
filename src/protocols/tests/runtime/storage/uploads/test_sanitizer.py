"""Tests for sanitize_pdf."""

from __future__ import annotations

import pytest

from src.protocols.runtime.storage.uploads.sanitizer import (
    CorruptPdfError,
    EncryptedPdfError,
    NotPdfError,
    sanitize_pdf,
)


def test_not_pdf_raises():
    with pytest.raises(NotPdfError):
        sanitize_pdf(b"hello world")


def test_non_bytes_input_raises():
    with pytest.raises(NotPdfError):
        sanitize_pdf("not bytes")  # type: ignore[arg-type]


def test_encrypted_pdf_raises():
    payload = b"%PDF-1.4\ntrailer << /Encrypt 1 0 R >>\n%%EOF"
    with pytest.raises(EncryptedPdfError):
        sanitize_pdf(payload)


def test_clean_pdf_passes_through(clean_pdf):
    res = sanitize_pdf(clean_pdf)
    assert res.sanitized_bytes == clean_pdf
    assert res.stripped == []


@pytest.mark.parametrize(
    "name",
    ["/JS", "/JavaScript", "/OpenAction", "/AA", "/Launch", "/EmbeddedFile"],
)
def test_each_dangerous_entry_stripped(name):
    body = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< " + name.encode("ascii") + b" (alert) >>\nendobj\n%%EOF"
    )
    res = sanitize_pdf(body)
    assert name in res.stripped
    assert name.encode("ascii") + b" " not in res.sanitized_bytes


def test_multiple_entries_all_listed():
    body = (
        b"%PDF-1.4\n<< /JS (a) /OpenAction (b) /Launch (c) >>\n%%EOF"
    )
    res = sanitize_pdf(body)
    assert "/JS" in res.stripped
    assert "/OpenAction" in res.stripped
    assert "/Launch" in res.stripped


def test_corrupt_pdf_error_class_exists():
    # Defensive: CorruptPdfError is a subclass of SanitizeError.
    from src.protocols.runtime.storage.uploads.sanitizer import SanitizeError
    assert issubclass(CorruptPdfError, SanitizeError)
