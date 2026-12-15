"""SHA-256 hashing of canonical pre-render HTML."""

from __future__ import annotations

import hashlib


def compute_html_hash(html: str) -> str:
    """Compute SHA-256 hex digest of canonical pre-render HTML.

    Parameters
    ----------
    html:
        The assembled HTML string (pre-PDFShift conversion).

    Returns
    -------
    Lowercase hex-encoded SHA-256 digest.
    """
    return hashlib.sha256(html.encode("utf-8")).hexdigest()
