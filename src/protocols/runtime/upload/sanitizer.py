"""
Hardened PDF sanitizer — WQ-UNI-3024.

Strips /JS, /JavaScript, /OpenAction, /AA, /Launch, /EmbeddedFile
from uploaded PDFs. Never renders the PDF server-side.

Usage:
    sanitizer = PDFSanitizer(SanitizerConfig())
    clean_pdf = sanitizer.sanitize(pdf_bytes)  # raises on failure
"""

from __future__ import annotations

import io
import re
import struct
from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class SanitizerError(Exception):
    """Base sanitizer error."""


class CorruptPDFError(SanitizerError):
    """PDF is structurally corrupt or unparseable."""


class EncryptedPDFError(SanitizerError):
    """PDF is password/encryption-protected."""


class MissingTextLayerError(SanitizerError):
    """PDF contains no extractable text (scanned image)."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SanitizerConfig:
    """Configuration for PDF sanitization."""

    max_size_bytes: int = 10 * 1024 * 1024  # 10 MB hard cap
    strip_javascript: bool = True
    strip_actions: bool = True
    reject_encrypted: bool = True


# ---------------------------------------------------------------------------
# PDF Sanitizer
# ---------------------------------------------------------------------------


class PDFSanitizer:
    """
    Server-side PDF hardening utility.

    Enforces:
    - Magic-byte MIME sniff (%PDF- header)
    - Size cap
    - Strip /JS, /JavaScript script streams
    - Strip /OpenAction, /AA, /Launch, /EmbeddedFile entries
    - Reject encrypted/password-protected PDFs

    Does NOT render the PDF. Does NOT perform OCR.
    """

    _MAGIC = b"%PDF-"
    _MIN_MAGIC_LEN = 5

    def __init__(self, config: Optional[SanitizerConfig] = None) -> None:
        self._config = config or SanitizerConfig()

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def sanitize(self, data: bytes) -> bytes:
        """
        Run full sanitization pipeline and return clean PDF bytes.

        Raises:
            SanitizerError: size, magic-byte, or structural failure
            CorruptPDFError: PDF structure invalid
            EncryptedPDFError: PDF is encrypted

        Returns:
            Hardened PDF bytes (same content, dangerous elements stripped)
        """
        self._check_size(data)
        self._sniff_or_raise(data)
        self._check_encrypted(data)
        result = data
        if self._config.strip_javascript:
            result = self._strip_js(result)
        if self._config.strip_actions:
            result = self._strip_actions(result)
        self._verify_structure(result)
        return result

    # -----------------------------------------------------------------------
    # Internal checks
    # -----------------------------------------------------------------------

    @staticmethod
    def _sniff_magic(data: bytes) -> bool:
        """Return True if data begins with %PDF- magic bytes."""
        if len(data) < PDFSanitizer._MIN_MAGIC_LEN:
            return False
        return data[:5] == PDFSanitizer._MAGIC

    def _sniff_or_raise(self, data: bytes) -> None:
        """Raise SanitizerError if magic bytes are absent."""
        if not self._sniff_magic(data):
            raise SanitizerError(
                "magic-byte check failed: file does not begin with %PDF-. "
                "Only PDF files are supported."
            )

    def _check_size(self, data: bytes) -> None:
        """Raise if data exceeds configured size cap."""
        limit = self._config.max_size_bytes
        if len(data) > limit:
            raise SanitizerError(
                f"file size {len(data):,} bytes exceeds maximum "
                f"size of {limit:,} bytes (10 MB)."
            )

    # -----------------------------------------------------------------------
    # Encryption check
    # -----------------------------------------------------------------------

    def _check_encrypted(self, data: bytes) -> None:
        """
        Raise EncryptedPDFError if /Encrypt appears in the PDF trailer.

        Per §5: encrypted/password-protected PDFs are rejected outright.
        """
        if not self._config.reject_encrypted:
            return
        trailer_match = re.search(
            rb"/Encrypt\s"  # /Encrypt as a key
            rb"|"
            rb"trailer[^\n]*\n<<[^>]* /Encrypt[^\n]*",  # /Encrypt in trailer
            data,
            re.DOTALL | re.IGNORECASE,
        )
        if trailer_match:
            raise EncryptedPDFError(
                "This PDF is password-protected. Please remove the password "
                "and re-upload."
            )

    # -----------------------------------------------------------------------
    # JS strip
    # -----------------------------------------------------------------------

    def _strip_js(self, data: bytes) -> bytes:
        """
        Remove JavaScript script streams and entries from PDF.

        Strips:
        - /JS /JavaScript entries in dictionaries
        - Content streams containing JavaScript actions
        """
        result = data

        # Remove /JS and /JavaScript dictionary entries
        result = re.sub(
            rb"/J(?:\x00|S)[^\n]*"  # /JS or /JavaScript with whitespace
            rb"|"
            rb"/JavaScript[^\n]*",
            b"",
            result,
            flags=re.IGNORECASE,
        )

        # Remove any standalone /JavaScript key entirely
        result = re.sub(
            rb"/JavaScript[ \t\r\n]*<<[^>>]*>>",
            b"",
            result,
            flags=re.IGNORECASE | re.DOTALL,
        )

        # Remove /JS standalone references
        result = re.sub(
            rb"/JS[ \t\r\n]*\([^)]*\)",
            b"",
            result,
            flags=re.IGNORECASE,
        )

        return result

    # -----------------------------------------------------------------------
    # Action strip
    # -----------------------------------------------------------------------

    def _strip_actions(self, data: bytes) -> bytes:
        """
        Remove dangerous action entries from PDF.

        Strips:
        - /OpenAction
        - /AA (Additional Actions)
        - /Launch
        - /EmbeddedFiles /EmbeddedFile
        """
        result = data

        for key in (b"/OpenAction", b"/AA", b"/Launch", b"/EmbeddedFiles", b"/EmbeddedFile"):
            # Strip key and its value object
            result = re.sub(
                rb"%b[ \t\r\n]*<<[^>>]*>>" % key,
                b"",
                result,
                flags=re.DOTALL,
            )
            # Also strip bare key (in case value is simple)
            result = re.sub(rb"%b[ \t\r\n]*\d*" % key, b"", result, flags=re.IGNORECASE)

        # Also strip any /Names entry with embedded files reference
        result = re.sub(
            rb"/Names[ \t\r\n]*<<[^>>]* /EmbeddedFiles[^\n]*",
            b"",
            result,
            flags=re.IGNORECASE | re.DOTALL,
        )

        return result

    # -----------------------------------------------------------------------
    # Structure verification
    # -----------------------------------------------------------------------

    def _verify_structure(self, data: bytes) -> None:
        """
        Verify the PDF is parseable after hardening.

        Raises CorruptPDFError if the PDF cannot be parsed at a basic level.
        """
        try:
            # Use PyPDF2 or pypdf to do a basic validation parse
            # If pypdf is not available, fall back to manual %%EOF check
            try:
                import pypdf

                reader = pypdf.PdfReader(io.BytesIO(data))
                # Access a page to force a parse
                if reader.pages:
                    reader.pages[0]
            except ImportError:
                # Fallback: check for %%EOF terminator
                if b"%%EOF" not in data:
                    raise CorruptPDFError(
                        "This file appears corrupt. "
                        "Please re-export and try again."
                    )
        except CorruptPDFError:
            raise
        except Exception:
            raise CorruptPDFError(
                "This file appears corrupt. Please re-export and try again."
            )
