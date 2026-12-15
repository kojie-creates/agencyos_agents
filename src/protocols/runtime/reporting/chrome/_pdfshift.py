"""PDFShift API wrapper — thin adapter for HTML-to-PDF conversion."""

from __future__ import annotations

import logging
import os
import re

import requests

from src.protocols.runtime.reporting.chrome._context import PdfShiftConfig

_log = logging.getLogger("runtime.reporting.chrome.pdfshift")

_PDFSHIFT_API_URL = "https://api.pdfshift.io/v3/convert/pdf"
_PDFSHIFT_API_KEY_ENV = "PDFSHIFT_API_KEY"

# Patterns that indicate injection risk in user-supplied HTML.
# Rejected before being sent to PDFShift to prevent script execution,
# iframe embedding, form-based phishing, or external resource exfiltration.
_DANGEROUS_PATTERNS = [
    re.compile(r'<script[^>]*>', re.IGNORECASE),
    re.compile(r'<iframe[^>]*>', re.IGNORECASE),
    re.compile(r'<form[^>]*>', re.IGNORECASE),
    re.compile(r'javascript:', re.IGNORECASE),
    re.compile(r'on\w+\s*=', re.IGNORECASE),
    re.compile(r'<link[^>]+href\s*=\s*["\']http', re.IGNORECASE),
    re.compile(r'<base[^>]+href\s*=\s*["\']http', re.IGNORECASE),
    re.compile(r'<object[^>]*>', re.IGNORECASE),
    re.compile(r'<embed[^>]*>', re.IGNORECASE),
    re.compile(r'<import[^>]+href\s*=\s*["\']http', re.IGNORECASE),
    re.compile(r'<link[^>]+rel\s*=\s*["\']stylesheet["\'][^>]+href\s*=\s*["\']http', re.IGNORECASE),
]


class HTMLValidationError(ValueError):
    """Raised when user-supplied HTML fails pre-flight security checks."""

    pass


def _validate_html(html: str) -> None:
    """Reject HTML containing dangerous injection patterns before PDF rendering.

    Parameters
    ----------
    html:
        The HTML string to validate.

    Raises
    ------
    HTMLValidationError
        If dangerous patterns are detected.
    """
    for pattern in _DANGEROUS_PATTERNS:
        match = pattern.search(html)
        if match:
            raise HTMLValidationError(
                f"Rejected potentially dangerous HTML pattern near: "
                f"{match.group(0)!r}"
            )


def _render_to_pdfshift(html: str, config: PdfShiftConfig | None = None) -> bytes:
    """Send assembled HTML to PDFShift API and return PDF bytes.

    Parameters
    ----------
    html:
        The complete self-contained HTML document to convert.
    config:
        PDFShift conversion parameters. Uses default (landscape=False,
        use_print=False, format=Letter) when ``None``.

    Returns
    -------
    Raw PDF bytes returned by the PDFShift API.

    Raises
    ------
    RuntimeError
        If ``PDFSHIFT_API_KEY`` environment variable is not set.
    HTMLValidationError
        If the HTML fails pre-flight security checks.
    requests.RequestException
        If the PDFShift API call fails or returns a non-2xx status.
    """
    api_key = os.environ.get(_PDFSHIFT_API_KEY_ENV)
    if not api_key:
        raise RuntimeError(
            f"PDFShift API key not found in environment variable "
            f"{_PDFSHIFT_API_KEY_ENV}"
        )

    _validate_html(html)

    if config is None:
        config = PdfShiftConfig()

    payload = {
        "source": html,
        "landscape": config.landscape,
        "use_print": config.use_print,
        "format": config.format,
    }

    _log.info(
        "Sending to PDFShift: landscape=%s, use_print=%s, format=%s",
        config.landscape,
        config.use_print,
        config.format,
    )

    response = requests.post(
        _PDFSHIFT_API_URL,
        json=payload,
        headers={"Content-Type": "application/json", "X-API-Key": api_key},
        timeout=120,
    )

    if not response.ok:
        _log.error(
            "PDFShift API returned %s: %s",
            response.status_code,
            response.text[:500],
        )
        response.raise_for_status()

    _log.info("PDFShift returned %s bytes", len(response.content))
    return response.content
