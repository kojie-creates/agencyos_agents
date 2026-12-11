"""
Regenerate existing prism_reports with v2 data (mode_render_blocks,
control_evaluations).

Usage:
    python tools/regenerate_prism_reports.py [--dry-run]

Reads every row from prism_reports, loads the source event submission,
re-runs the PRISM pipeline, and upserts the result with v2 fields
populated (C_SUITE → narrative blocks, AUDITOR → control evaluations,
REGULATORY → regulatory blocks).

Skips reports whose source submission cannot be found.
"""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from datetime import datetime, timezone

from src.protocols.runtime.event.intake.session_lookup import get_submission
from src.protocols.runtime.event.intake.supabase_persistence import SupabasePersistenceAdapter
from src.protocols.runtime.persistence.backend import Filter
from src.protocols.runtime.persistence.factory import get_backend
from src.protocols.runtime.prism.api.prism_pipeline import PRISMPipeline
from src.protocols.runtime.prism.api.report_generator import (
    PRISMDecisionPackage,
    _principal_org_id,
)
from src.protocols.runtime.prism.schema import PrismMode, PrismReport
from tools.secret_loader import get_secret

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
_log = logging.getLogger("regenerate-prism")


def _get_submission_id(row: dict) -> str | None:
    """Extract submission/session id from a prism_reports row."""
    # New schema: source_submission_id column
    sid = row.get("source_submission_id")
    if sid:
        return str(sid)
    # Legacy schema: assessment_id column
    aid = row.get("assessment_id")
    if aid:
        return str(aid)
    return None


def _resolve_mode(row: dict) -> PrismMode:
    """Map report_type/report_json to a PrismMode."""
    rtype = row.get("report_type", "")
    rj = row.get("report_json", {}) or {}
    mode_str = rj.get("prism_mode", "") or ""
    if mode_str:
        try:
            return PrismMode(mode_str)
        except ValueError:
            pass
    if rtype == "auditor":
        return PrismMode.AUDITOR
    if rtype == "regulatory":
        return PrismMode.REGULATORY
    return PrismMode.C_SUITE  # default


def regenerate_reports(dry_run: bool = False) -> None:
    """Iterate prism_reports, re-run pipeline, upsert v2 data."""
    backend = get_backend()

    # 1. Fetch all existing reports
    try:
        rows = backend.select("prism_reports", limit=1000)
    except Exception as exc:
        _log.error("failed to query prism_reports: %s", exc)
        sys.exit(1)

    if not rows:
        _log.info("no prism_reports found — nothing to regenerate")
        return

    _log.info("found %d report(s) to process", len(rows))

    # 2. Build persistence adapter (needed to load submissions)
    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_SECRET_KEY") or get_secret("SUPABASE_SERVICE_KEY")
    if not url or not key:
        _log.error("SUPABASE_URL and SUPABASE_SECRET_KEY must be set")
        sys.exit(1)
    persistence = SupabasePersistenceAdapter(url=url, service_key=key)

    # 3. Build pipeline (reused across reports)
    pipeline = PRISMPipeline()

    stats = {"regenerated": 0, "skipped": 0, "errors": 0}

    for row in rows:
        package_id = row.get("package_id", "?")
        submission_id = _get_submission_id(row)
        mode = _resolve_mode(row)

        if not submission_id:
            _log.warning(
                "skip package_id=%s: no submission/session id found",
                package_id,
            )
            stats["skipped"] += 1
            continue

        _log.info(
            "processing package_id=%s submission_id=%s mode=%s",
            package_id,
            submission_id,
            mode.value,
        )

        if dry_run:
            _log.info("[dry-run] would regenerate report for %s", submission_id)
            stats["skipped"] += 1
            continue

        # 4. Load the event submission
        try:
            submission = get_submission(
                submission_id,
                persistence=persistence,
            )
        except Exception as exc:
            _log.warning(
                "skip package_id=%s: cannot load submission %s: %s",
                package_id,
                submission_id,
                exc,
            )
            stats["skipped"] += 1
            continue

        # 5. Run pipeline
        try:
            decision_package = pipeline.run_to_package(submission)
            control_evaluations = pipeline.evaluate_controls(submission)
        except Exception as exc:
            _log.error(
                "error package_id=%s: pipeline failed: %s",
                package_id,
                exc,
            )
            stats["errors"] += 1
            continue

        # 6. Build mode_render_blocks based on mode
        mode_blocks = ()
        if mode is PrismMode.C_SUITE:
            try:
                from src.protocols.runtime.prism.api.narrative_generator import (
                    NarrativeStyle,
                    generate_narrative,
                )

                narrative = generate_narrative(
                    report_id=package_id,
                    decision_package=decision_package,
                    style=NarrativeStyle.DETERMINISTIC,
                    force_deterministic=True,
                )
                mode_blocks = narrative.narrative_blocks
            except Exception as exc:
                _log.warning(
                    "narrative generation failed for %s: %s",
                    package_id,
                    exc,
                )
        elif mode is PrismMode.AUDITOR:
            from src.protocols.runtime.prism.schema import ModeRenderBlock

            blocks = [
                ModeRenderBlock(
                    block_id=f"control-{ce.criterion_id}",
                    title=f"{ce.criterion_name} ({ce.domain.value})",
                    body=f"Score: {ce.score:.2f}. {ce.finding}",
                    citations=ce.regulatory_refs,
                )
                for ce in control_evaluations
            ]
            mode_blocks = tuple(blocks)
        elif mode is PrismMode.REGULATORY:
            try:
                from src.protocols.runtime.prism.regulatory_block_builder import (
                    build_regulatory_blocks,
                )
                from src.protocols.runtime.prism.regulatory_map_reader import (
                    read_regulatory_map,
                )

                map_entries = read_regulatory_map()
                mode_blocks = build_regulatory_blocks(
                    decision_package,
                    map_entries,
                    witness_event_id=None,
                )
            except Exception as exc:
                _log.warning(
                    "regulatory block build failed for %s: %s",
                    package_id,
                    exc,
                )

        # 7. Build the updated prism_reports row
        now_iso = datetime.now(timezone.utc).isoformat()

        # Serialize mode_render_blocks to dicts
        blocks_json = [b.to_dict() for b in mode_blocks]
        control_evals_json = [ce.to_dict() for ce in control_evaluations]

        # Merge decision_package into report_json
        report_json = row.get("report_json", {}) or {}
        report_json.update(
            {
                "package_id": decision_package.package_id,
                "system_id": decision_package.system_id,
                "overall_score": decision_package.overall_score,
                "deployable": decision_package.deployable,
                "domain_evaluations": [
                    de.to_dict() for de in decision_package.domain_evaluations
                ],
                "gaps": [g.to_dict() for g in decision_package.gaps],
                "remediation_actions": [
                    a.to_dict() for a in decision_package.remediation_actions
                ],
                "prism_mode": mode.value,
                "regenerated_at": now_iso,
            }
        )

        prism_row = {
            "package_id": package_id,
            "report_json": report_json,
            "overall_score": decision_package.overall_score,
            "deployable": decision_package.deployable,
            "generated_at": now_iso,
            "schema_version": "prism_report.v4",
            "prism_mode": mode.value,
            "mode_render_blocks": blocks_json,
            "control_evaluations": control_evals_json,
            "source_submission_id": submission_id,
        }

        # 8. Upsert into prism_reports
        try:
            backend.upsert(
                "prism_reports",
                [prism_row],
                on_conflict=["package_id"],
            )
            _log.info(
                "regenerated package_id=%s with %d block(s), %d control(s)",
                package_id,
                len(blocks_json),
                len(control_evals_json),
            )
            stats["regenerated"] += 1
        except Exception as exc:
            _log.error(
                "upsert failed for package_id=%s: %s",
                package_id,
                exc,
            )
            stats["errors"] += 1

    _log.info(
        "done — regenerated=%d skipped=%d errors=%d",
        stats["regenerated"],
        stats["skipped"],
        stats["errors"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Regenerate prism_reports with v2 data",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan reports without writing changes",
    )
    args = parser.parse_args()
    regenerate_reports(dry_run=args.dry_run)
