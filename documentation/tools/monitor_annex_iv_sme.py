"""
Monitor EU Commission publication of the SME simplified Annex IV form.

Checks the official EU AI Act page for updates to the SME form
referenced in Article 11(2). When detected, prints activation
instructions for Phase 4.

Usage:
    python -m tools.monitor_annex_iv_sme

Returns exit code 0 if no change detected, 1 if publication found.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(message)s")
_log = logging.getLogger("monitor_annex_iv_sme")

_CONFIG_PATH = "runtime/reporting/templates/annex_iv_sme_config.json"
_SOURCE_URL = "https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-4"
_CHECK_INTERVAL_DAYS = 7


def check_current_status() -> dict:
    """Load current config and return activation status."""
    config_path = Path(_CONFIG_PATH)
    if not config_path.exists():
        return {"error": f"Config not found at {_CONFIG_PATH}"}

    with open(config_path, encoding="utf-8") as f:
        config = json.load(f)

    return {
        "is_active": config.get("is_active", False),
        "commission_publication_date": config.get("commission_publication_date"),
        "effective_date": config.get("effective_date"),
        "template_id": config.get("template_id"),
    }


def check_publication() -> bool:
    """Check EU AI Act page for SME form publication.

    Returns True if publication appears to have occurred.
    """
    try:
        from urllib.request import urlopen, Request

        req = Request(_SOURCE_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8").lower()

        # Search for keywords suggesting SME form publication
        publication_signals = [
            "simplified form",
            "sme form",
            "article 11(2)",
            "art 11(2)",
            "sme simplified",
            "simplified annex iv",
            "simplified technical documentation",
        ]

        found_signals = [s for s in publication_signals if s in html]
        return len(found_signals) >= 2  # Require 2+ signals to avoid false positives

    except Exception as exc:
        _log.warning("Check failed: %s", exc)
        return False


def main() -> int:
    """Run publication check. Returns exit code."""
    status = check_current_status()
    _log.info("Current Annex IV SME config:")
    _log.info("  Template:    %s", status.get("template_id", "N/A"))
    _log.info("  Active:      %s", status.get("is_active", False))
    _log.info("  Pub date:    %s", status.get("commission_publication_date", "null"))
    _log.info("  Source:      %s", _SOURCE_URL)
    _log.info("  Check freq:  every %d days", _CHECK_INTERVAL_DAYS)
    _log.info("")

    if status.get("is_active", False):
        _log.info("Phase 4 already active. No action needed.")
        return 0

    _log.info("Checking EU AI Act page for publication signals...")
    published = check_publication()

    if published:
        _log.info("")
        _log.info("*** PUBLICATION SIGNAL DETECTED ***")
        _log.info("The EU AI Act page may contain the SME simplified form.")
        _log.info("")
        _log.info("Activation steps:")
        _log.info("  1. Visit %s to verify", _SOURCE_URL)
        _log.info("  2. Update %s:", _CONFIG_PATH)
        _log.info("     - set is_active = true")
        _log.info("     - set commission_publication_date")
        _log.info("     - set effective_date")
        _log.info("     - populate simplified_fields and mapping_rules")
        _log.info("  3. Run: python -m pytest tests/... -k annex_iv")
        _log.info("  4. Deploy updated config")
        return 1

    _log.info("No publication signal detected. Will recheck.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
