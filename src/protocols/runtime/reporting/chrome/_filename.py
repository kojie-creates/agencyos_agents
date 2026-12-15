"""OBEXGATE filename generation."""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.reporting.chrome._context import DocType


def generate_filename(
    doc_type: DocType,
    client_slug: str,
    report_ref: str,
) -> str:
    """Generate an OBEXGATE-convention PDF filename.

    Pattern: ``OBEXGATE_[DocType]_[client-slug]_[reportRef]_[YYYYMMDD].pdf``

    Parameters
    ----------
    doc_type:
        OBEXGATE document type enum member.
    client_slug:
        Short alphanumeric slug identifying the client.
    report_ref:
        Report reference string.

    Returns
    -------
    Filename conforming to the OBEXGATE naming convention.
    """
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"OBEXGATE_{doc_type.value}_{client_slug}_{report_ref}_{today}.pdf"
