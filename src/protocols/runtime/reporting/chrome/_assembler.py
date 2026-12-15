"""HTML assembly — merge CSS, Mustache partials, and body into a single document."""

from __future__ import annotations

from pathlib import Path

from src.protocols.runtime.reporting.chrome._context import ChromeContext

_PARTIALS_DIR = Path(__file__).parent / "_partials"


def _load_partials() -> dict[str, str]:
    """Load all Mustache partial templates from the _partials directory.

    Returns
    -------
    Dict mapping partial name (without ``.html`` suffix) to template string.
    """
    partials: dict[str, str] = {}
    for fpath in _PARTIALS_DIR.iterdir():
        if fpath.suffix == ".html" and fpath.stem != "cover":
            partials[fpath.stem] = fpath.read_text(encoding="utf-8")
    return partials


def _load_css() -> str:
    """Load the chrome CSS stylesheet.

    Returns
    -------
    CSS string inlined into the assembled HTML ``<style>`` block.
    """
    return (_PARTIALS_DIR / "styles.css").read_text(encoding="utf-8")


def _load_cover() -> str:
    """Load the cover page Mustache template.

    Returns
    -------
    Cover template string.
    """
    return (_PARTIALS_DIR / "cover.html").read_text(encoding="utf-8")


def _build_template(cover_html: str, css: str) -> str:
    """Build the full HTML document template with CSS and partial placeholders.

    Parameters
    ----------
    cover_html:
        Cover page Mustache template.
    css:
        Inlined CSS stylesheet content.

    Returns
    -------
    Complete HTML document template string with ``{{>header}}``,
    ``{{>footer}}``, ``{{>seal_block}}``, ``{{>disclaimer}}`` placeholders.
    """
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{{{{title}}}}</title>
  <style>
{css}
  </style>
</head>
<body>
  <!-- Cover page -->
  {cover_html}

  <!-- Page break for content -->
  <div class="page-break"></div>

  <!-- Header -->
  {{{{>header}}}}

  <!-- Body content -->
  <div class="body-content">
{{{{&body_content}}}}
  </div>

  <!-- Seal block -->
  {{{{>seal_block}}}}

  <!-- Disclaimer -->
  {{{{>disclaimer}}}}

  <!-- Footer -->
  {{{{>footer}}}}
</body>
</html>"""


def assemble_html(context: ChromeContext, body_html: str = "") -> str:
    """Assemble a complete self-contained HTML document from chrome partials.

    The produced HTML inlines CSS and renders all Mustache partials (cover,
    header, footer, seal_block, disclaimer) with the provided context.
    Renderer-specific body content is inserted via ``body_html``.

    Parameters
    ----------
    context:
        Chrome context providing values for all Mustache variables.
    body_html:
        Optional HTML body content injected between header and seal block.
        Defaults to an empty content area.

    Returns
    -------
    Complete assembled HTML document as a string.
    """
    css = _load_css()
    cover = _load_cover()
    template = _build_template(cover, css)
    partials = _load_partials()

    import pystache  # lazy: chrome/reporting dep, not needed for EVF/PRISM startup

    renderer = pystache.Renderer(partials=partials)

    view = {
        "doc_type": context.doc_type.value,
        "practitioner_name": context.practitioner_name,
        "client_org": context.client_org,
        "report_ref": context.report_ref,
        "date": context.date,
        "title": context.title,
        "subtitle": context.subtitle,
        "disclaimer_text": context.disclaimer_text,
        "sha256_hash": context.sha256_hash,
        "page_count": str(context.page_count),
        "footer_text": context.footer_text,
        "document_type": context.doc_type.value,
        "page_number": "1",
        "body_content": body_html,
    }

    return renderer.render(template, view)
