"""
Hardened-PDF sanitizer — WQ-UNI-3030 (per WQ-UNI-3009 §5).

Strips active-content entries from a PDF without rendering it. The strip is
byte-level/dictionary-level only; we do NOT execute or interpret PDF
contents.

Stripped names: /JS, /JavaScript, /OpenAction, /AA, /Launch, /EmbeddedFile.
Rejects encrypted PDFs and non-PDF input.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PDF_MAGIC = b"%PDF-"

# Names we strip. Order matters only for deterministic `stripped` output.
_DANGEROUS_NAMES = (
    "/JavaScript",
    "/JS",
    "/OpenAction",
    "/AA",
    "/Launch",
    "/EmbeddedFile",
)


@dataclass(frozen=True)
class SanitizeResult:
    sanitized_bytes: bytes
    stripped: list  # list[str] — names of stripped entries


class SanitizeError(Exception):
    """Base for sanitizer errors."""


class EncryptedPdfError(SanitizeError):
    """The PDF carries an /Encrypt trailer entry — refused per 3009 §5."""


class CorruptPdfError(SanitizeError):
    """Parser raised an unrecoverable error while inspecting the PDF."""


class NotPdfError(SanitizeError):
    """Magic-byte sniff missed; not a PDF."""


def _strip_name_pair(data: bytes, name: str) -> tuple[bytes, int]:
    """
    Strip occurrences of `/<name>` and the immediately following PDF object.

    Conservative substitution: we replace the name token with `/Removed_<name>`
    so the dictionary stays well-formed but the entry is inert. The associated
    value is left in the byte stream (it's no longer referenced by any active
    name) — this matches the "never render" invariant: we don't traverse the
    structure, we just rename the dangerous keys.

    Returns (new_bytes, count_replaced).
    """
    pattern = re.compile(re.escape(name.encode("ascii")) + rb"(?=[\s/\(<\[])")
    replacement = ("/Removed_" + name.lstrip("/")).encode("ascii")
    new_data, n = pattern.subn(replacement, data)
    return new_data, n


def sanitize_pdf(file_bytes: bytes) -> SanitizeResult:
    """
    Sanitize a PDF byte string.

    Steps (per 3009 §5):
      1. Magic-byte sniff `%PDF-` → NotPdfError on miss.
      2. Encryption probe (`/Encrypt` in trailer) → EncryptedPdfError.
      3. Strip /JS, /JavaScript, /OpenAction, /AA, /Launch, /EmbeddedFile.
      4. Never renders; on parser exception → CorruptPdfError.
    """
    if not isinstance(file_bytes, (bytes, bytearray)):
        raise NotPdfError("file_bytes must be bytes-like")
    if not file_bytes.startswith(_PDF_MAGIC):
        raise NotPdfError("Missing %PDF- magic header")

    try:
        # Encryption probe. PDFs use /Encrypt in the trailer dict to signal
        # password protection. We refuse to process such files at all —
        # matches 3009 §5 "rejects encrypted".
        if re.search(rb"/Encrypt\b", file_bytes):
            raise EncryptedPdfError("PDF carries an /Encrypt trailer entry")

        out = bytes(file_bytes)
        stripped: list = []
        for name in _DANGEROUS_NAMES:
            out, n = _strip_name_pair(out, name)
            if n > 0:
                stripped.append(name)
        return SanitizeResult(sanitized_bytes=out, stripped=stripped)
    except SanitizeError:
        raise
    except Exception as exc:  # pragma: no cover - regex.sub never raises in practice
        raise CorruptPdfError(f"PDF parse error: {exc}") from exc
