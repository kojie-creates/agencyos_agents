"""Gotenberg adapter — self-hosted Chromium PDF rendering via Docker."""

from __future__ import annotations

import logging
import os

import requests

from src.protocols.runtime.reporting.chrome._context import PdfShiftConfig

_log = logging.getLogger("runtime.reporting.chrome.gotenberg")

_GOTENBERG_URL_ENV = "GOTENBERG_URL"
_DEFAULT_GOTENBERG_URL = "http://localhost:3000"

# Map PdfShiftConfig format strings to Gotenberg paperWidth/paperHeight (inches)
_PAPER_SIZES: dict[str, tuple[float, float]] = {
    "Letter": (8.5, 11.0),
    "A4": (8.27, 11.69),
    "Legal": (8.5, 14.0),
    "Tabloid": (11.0, 17.0),
}


def _render_to_gotenberg(html: str, config: PdfShiftConfig | None = None) -> bytes:
    """Send assembled HTML to Gotenberg and return PDF bytes.

    Parameters
    ----------
    html:
        Complete self-contained HTML document to convert.
    config:
        Conversion parameters (landscape, format). ``use_print`` is ignored
        — Gotenberg always renders print CSS by default.

    Returns
    -------
    Raw PDF bytes from Gotenberg.

    Raises
    ------
    RuntimeError
        If ``GOTENBERG_URL`` is not set and no default can be reached.
    requests.RequestException
        If the Gotenberg API call fails.
    """
    base_url = os.environ.get(_GOTENBERG_URL_ENV, _DEFAULT_GOTENBERG_URL)
    url = f"{base_url.rstrip('/')}/forms/chromium/convert/html"

    if config is None:
        config = PdfShiftConfig()

    # Map format string to dimensions
    width, height = _PAPER_SIZES.get(config.format, (8.5, 11.0))

    params = {
        "landscape": "true" if config.landscape else "false",
        "paperWidth": str(width),
        "paperHeight": str(height),
        "printBackground": "true",
        # Gotenberg defaults to print media type, matching PDFShift use_print=True behavior
    }

    _log.info(
        "Sending to Gotenberg: format=%s landscape=%s paper=%.2fx%.2f",
        config.format, config.landscape, width, height,
    )

    response = requests.post(
        url,
        params=params,
        files={"files": ("index.html", html.encode("utf-8"), "text/html")},
        timeout=120,
    )

    if not response.ok:
        _log.error(
            "Gotenberg returned %s: %s",
            response.status_code,
            response.text[:500],
        )
        response.raise_for_status()

    _log.info("Gotenberg returned %s bytes", len(response.content))
    return response.content
