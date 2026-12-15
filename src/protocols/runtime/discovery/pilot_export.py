"""
Pilot evidence export — WQ-UNI-3514.

Produces a single export artifact combining preflight diagnostics and
discovery scan results into a human-readable bundle for pilot stakeholders.
Follows the evidence_packager pattern (dataclass -> to_dict -> exporters)
scoped to discovery data.

Truth-preserving: every data point carries its DiscoverySourceLabel.
Empty states are explicit — never fabricate production claims.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.discovery.preflight import PreflightReport
from src.protocols.runtime.discovery.schema import DiscoveredAgent, DiscoverySourceLabel, ScanResult


# ---------------------------------------------------------------------------
# Positive / negative status sets
# ---------------------------------------------------------------------------

_POSITIVE_STATUSES = frozenset({
    "ready", "live_local", "live_lan", "live_cloud", "configured",
})

_NEGATIVE_STATUSES = frozenset({
    "not_connected", "not_authorized", "not_scanned",
})

_DEMO_HISTORICAL = frozenset({"demo", "historical"})


# ---------------------------------------------------------------------------
# PilotExportBundle
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PilotExportBundle:
    """Single pilot evidence export artifact.

    Combines preflight diagnostics, discovery scan results, and truth
    labels into one reviewable bundle.  Every section can be None when
    the underlying data was not collected.
    """

    export_id: str
    generated_at: str
    host_id: str
    mode: str  # "pilot_evidence_export"

    # Sections — None means "not collected", distinct from "empty"
    preflight: dict | None
    discovery_scan: dict | None
    findings_summary: dict
    limitations: list[dict]
    provenance: dict

    # Tamper evidence
    content_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "export_id": self.export_id,
            "generated_at": self.generated_at,
            "host_id": self.host_id,
            "mode": self.mode,
            "preflight": self.preflight,
            "discovery_scan": self.discovery_scan,
            "findings_summary": self.findings_summary,
            "limitations": self.limitations,
            "provenance": self.provenance,
            "content_hash": self.content_hash,
        }

    def verify_integrity(self) -> bool:
        expected = _compute_content_hash(
            export_id=self.export_id,
            generated_at=self.generated_at,
            host_id=self.host_id,
            mode=self.mode,
            preflight=self.preflight,
            discovery_scan=self.discovery_scan,
            findings_summary=self.findings_summary,
            limitations=self.limitations,
            provenance=self.provenance,
        )
        return expected == self.content_hash


def _compute_content_hash(
    export_id: str,
    generated_at: str,
    host_id: str,
    mode: str,
    preflight: dict | None,
    discovery_scan: dict | None,
    findings_summary: dict,
    limitations: list[dict],
    provenance: dict,
) -> str:
    payload = {
        "export_id": export_id,
        "generated_at": generated_at,
        "host_id": host_id,
        "mode": mode,
        "preflight": _sorted(preflight) if preflight else None,
        "discovery_scan": _sorted(discovery_scan) if discovery_scan else None,
        "findings_summary": _sorted(findings_summary),
        "limitations": [_sorted(li) for li in limitations],
        "provenance": _sorted(provenance),
    }
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sorted(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sorted(v) for k, v in sorted(obj.items())}
    if isinstance(obj, list):
        return [_sorted(item) for item in obj]
    return obj


# ---------------------------------------------------------------------------
# PilotExportBuilder
# ---------------------------------------------------------------------------

class PilotExportBuilder:
    """Assembles PilotExportBundle from discovery runtime data.

    Usage::

        builder = PilotExportBuilder()
        bundle = builder.build(preflight=report, scan_result=scan)
        data = bundle.to_dict()
    """

    def build(
        self,
        preflight: PreflightReport | None = None,
        scan_result: ScanResult | None = None,
        host_id: str | None = None,
    ) -> PilotExportBundle:
        export_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc).isoformat()
        host = host_id or _host_id()

        # --- preflight section ---
        preflight_dict = preflight.to_dict() if preflight is not None else None

        # --- discovery scan section ---
        discovery_dict = None
        if scan_result is not None:
            discovery_dict = _scan_to_dict(scan_result)

        # --- findings summary ---
        findings = _build_findings(preflight, scan_result)

        # --- limitations ---
        limitations = _build_limitations(preflight, scan_result)

        # --- provenance ---
        provenance = _build_provenance(export_id, generated_at, host, preflight, scan_result)

        # --- hash ---
        content_hash = _compute_content_hash(
            export_id=export_id,
            generated_at=generated_at,
            host_id=host,
            mode="pilot_evidence_export",
            preflight=preflight_dict,
            discovery_scan=discovery_dict,
            findings_summary=findings,
            limitations=limitations,
            provenance=provenance,
        )

        return PilotExportBundle(
            export_id=export_id,
            generated_at=generated_at,
            host_id=host,
            mode="pilot_evidence_export",
            preflight=preflight_dict,
            discovery_scan=discovery_dict,
            findings_summary=findings,
            limitations=limitations,
            provenance=provenance,
            content_hash=content_hash,
        )


# ---------------------------------------------------------------------------
# Section builders
# ---------------------------------------------------------------------------

def _host_id() -> str:
    import socket
    return socket.gethostname()


def _scan_to_dict(scan_result: ScanResult) -> dict:
    """Convert ScanResult to a JSON-safe dict for the export bundle."""
    return {
        "scan_id": scan_result.scan_id,
        "environment_id": scan_result.environment_id,
        "scanned_at": scan_result.scanned_at,
        "providers_used": list(scan_result.providers_used),
        "source_label": (
            scan_result.source_label.value
            if isinstance(scan_result.source_label, DiscoverySourceLabel)
            else scan_result.source_label
        ),
        "provider_statuses": dict(scan_result.provider_statuses),
        "summary": {
            "total_agents_found": scan_result.summary.total_agents_found,
            "critical_count": scan_result.summary.critical_count,
            "high_count": scan_result.summary.high_count,
            "medium_count": scan_result.summary.medium_count,
            "low_count": scan_result.summary.low_count,
            "already_registered_count": scan_result.summary.already_registered_count,
            "new_ungoverned_count": scan_result.summary.new_ungoverned_count,
        },
        "agents": [
            {
                "agent_id": a.agent_id,
                "agent_name": a.agent_name,
                "agent_type": a.agent_type,
                "discovered_at": a.discovered_at,
                "source_provider": a.source_provider,
                "endpoint": a.endpoint,
                "source_label": (
                    a.source_label.value
                    if isinstance(a.source_label, DiscoverySourceLabel)
                    else a.source_label
                ),
                "metadata": a.metadata,
            }
            for a in scan_result.discovered_agents
        ],
        "risk_classifications": [
            {
                "agent_id": rc.agent_id,
                "risk_level": rc.risk_level.value if hasattr(rc.risk_level, "value") else str(rc.risk_level),
                "risk_score": rc.risk_score,
                "risk_factors": list(rc.risk_factors),
                "recommended_action": rc.recommended_action,
                "auto_register_witness": rc.auto_register_witness,
            }
            for rc in scan_result.risk_classifications
        ],
        "recommendations": [],
    }


def _build_findings(
    preflight: PreflightReport | None,
    scan_result: ScanResult | None,
) -> dict:
    """Build the findings/evidence summary section.

    Honest empty states: if no data is available, report that explicitly.
    """
    summary: dict[str, Any] = {
        "preflight_available": preflight is not None,
        "scan_available": scan_result is not None,
    }

    if scan_result is not None:
        summary_obj = scan_result.summary
        summary["total_agents_found"] = summary_obj.total_agents_found
        summary["risk_distribution"] = {
            "critical": summary_obj.critical_count,
            "high": summary_obj.high_count,
            "medium": summary_obj.medium_count,
            "low": summary_obj.low_count,
        }
        recommendations = getattr(scan_result, "recommendations", None)
        summary["recommendations"] = (
            list(recommendations) if recommendations else []
        )
    else:
        summary["total_agents_found"] = 0
        summary["risk_distribution"] = {
            "critical": 0, "high": 0, "medium": 0, "low": 0,
        }
        summary["recommendations"] = []
        summary["empty_state_reason"] = (
            "No discovery scan has been run. Run a scan from the "
            "Discovery page to populate findings."
        )

    return summary


def _build_limitations(
    preflight: PreflightReport | None,
    scan_result: ScanResult | None,
) -> list[dict]:
    """Build explicit limitations section.

    Every NOT-connected, NOT-authorized, NOT-scanned, demo-only,
    and historical-only condition is listed explicitly.
    """
    limitations: list[dict] = []

    # From preflight probes
    if preflight is not None:
        for probe in preflight.probes:
            status = probe.status
            if status in _NEGATIVE_STATUSES:
                limitations.append({
                    "source": "preflight",
                    "probe": probe.probe,
                    "status": status,
                    "detail": probe.detail,
                })
            elif status in _DEMO_HISTORICAL:
                limitations.append({
                    "source": "preflight",
                    "probe": probe.probe,
                    "status": status,
                    "detail": f"Probe returned {status} status — data may not reflect live state",
                })

    if preflight is None:
        limitations.append({
            "source": "preflight",
            "status": "not_scanned",
            "detail": "Preflight diagnostics have not been run",
        })

    # From scan results
    if scan_result is not None:
        for agent in scan_result.discovered_agents:
            label = agent.source_label
            if isinstance(label, DiscoverySourceLabel):
                label_str = label.value
            else:
                label_str = str(label)

            if label_str in _NEGATIVE_STATUSES:
                limitations.append({
                    "source": "discovery_scan",
                    "agent_id": agent.agent_id,
                    "agent_name": agent.agent_name,
                    "source_label": label_str,
                    "detail": f"Agent '{agent.agent_name}' has source label '{label_str}'",
                })
            elif label_str in _DEMO_HISTORICAL:
                limitations.append({
                    "source": "discovery_scan",
                    "agent_id": agent.agent_id,
                    "agent_name": agent.agent_name,
                    "source_label": label_str,
                    "detail": f"Agent '{agent.agent_name}' is {label_str} — not live production evidence",
                })

    # Check for demo-only or historical-only scans
    if scan_result is not None and scan_result.discovered_agents:
        labels = set()
        for a in scan_result.discovered_agents:
            lbl = a.source_label
            labels.add(lbl.value if isinstance(lbl, DiscoverySourceLabel) else str(lbl))
        live_labels = labels & _POSITIVE_STATUSES
        if not live_labels and (labels & _DEMO_HISTORICAL):
            limitations.append({
                "source": "discovery_scan",
                "status": "demo_or_historical_only",
                "detail": (
                    f"All discovered agents are demo or historical. "
                    f"No live production evidence in this scan. "
                    f"Observed labels: {sorted(labels)}"
                ),
            })

    if scan_result is None:
        limitations.append({
            "source": "discovery_scan",
            "status": "not_scanned",
            "detail": "No discovery scan has been run",
        })

    return limitations


def _build_provenance(
    export_id: str,
    generated_at: str,
    host_id: str,
    preflight: PreflightReport | None,
    scan_result: ScanResult | None,
) -> dict:
    """Build provenance/evidence section with source labels and IDs."""
    provenance: dict[str, Any] = {
        "export_id": export_id,
        "generated_at": generated_at,
        "host_id": host_id,
        "preflight_source": (
            {"checked_at": preflight.checked_at, "host_id": preflight.host_id}
            if preflight is not None
            else None
        ),
        "scan_source": None,
        "observed_labels": [],
    }

    if scan_result is not None:
        labels = set()
        agent_ids = []
        for a in scan_result.discovered_agents:
            lbl = a.source_label
            labels.add(lbl.value if isinstance(lbl, DiscoverySourceLabel) else str(lbl))
            agent_ids.append(a.agent_id)
        provenance["scan_source"] = {
            "scan_id": scan_result.scan_id,
            "scanned_at": scan_result.scanned_at,
            "environment_id": scan_result.environment_id,
            "agent_count": len(scan_result.discovered_agents),
            "agent_ids": agent_ids,
        }
        provenance["observed_labels"] = sorted(labels)

    return provenance


# ---------------------------------------------------------------------------
# Export format serializers
# ---------------------------------------------------------------------------

class PilotJSONExporter:
    """Export PilotExportBundle as pretty-printed JSON."""

    def __init__(self, indent: int = 2) -> None:
        self._indent = indent

    def export(self, bundle: PilotExportBundle) -> str:
        return json.dumps(bundle.to_dict(), indent=self._indent, default=str)


class PilotMarkdownExporter:
    """Export PilotExportBundle as human-readable Markdown."""

    def export(self, bundle: PilotExportBundle) -> str:
        d = bundle.to_dict()
        lines: list[str] = []

        lines.append("# OBEXGATE Pilot Evidence Export")
        lines.append("")
        lines.append(f"**Export ID:** `{d['export_id']}`")
        lines.append(f"**Generated:** {d['generated_at']}")
        lines.append(f"**Host:** {d['host_id']}")
        lines.append(f"**Mode:** {d['mode']}")
        lines.append(f"**Content Hash:** `{d['content_hash']}`")
        lines.append("")

        # --- Preflight ---
        lines.append("## Preflight Diagnostics")
        lines.append("")
        pf = d["preflight"]
        if pf is not None:
            lines.append(f"**Overall status:** `{pf['overall_status']}`")
            lines.append(f"**Checked at:** {pf['checked_at']}")
            lines.append("")
            lines.append("| Probe | Status | Detail |")
            lines.append("|-------|--------|--------|")
            for probe in pf["probes"]:
                lines.append(
                    f"| {probe['probe']} | `{probe['status']}` | {probe['detail']} |"
                )
        else:
            lines.append("")
            lines.append("> *No preflight diagnostics have been run.*")
        lines.append("")

        # --- Discovery Scan ---
        lines.append("## Discovery Scan")
        lines.append("")
        ds = d["discovery_scan"]
        if ds is not None:
            lines.append(f"**Scan ID:** `{ds.get('scan_id', 'N/A')}`")
            lines.append(f"**Environment:** {ds.get('environment_id', 'N/A')}")
            lines.append(f"**Scanned at:** {ds.get('scanned_at', 'N/A')}")
            lines.append("")
            summary = ds.get("summary", {})
            lines.append(f"- Total agents found: {summary.get('total_agents_found', 0)}")
            lines.append(f"- Critical: {summary.get('critical_count', 0)}")
            lines.append(f"- High: {summary.get('high_count', 0)}")
            lines.append(f"- Medium: {summary.get('medium_count', 0)}")
            lines.append(f"- Low: {summary.get('low_count', 0)}")
            lines.append("")
            agents = ds.get("agents", [])
            if agents:
                lines.append("| Agent ID | Agent Name | Source Label | Source Provider |")
                lines.append("|----------|------------|-------------|-----------------|")
                for a in agents:
                    agent_id = a.get("agent_id", "?")
                    name = a.get("agent_name", "?")
                    label = a.get("source_label", "unknown")
                    provider = a.get("source_provider", "?")
                    lines.append(f"| {agent_id} | {name} | `{label}` | {provider} |")
            else:
                lines.append("> *No agents discovered.*")
        else:
            lines.append("")
            lines.append("> *No discovery scan has been run.*")
        lines.append("")

        # --- Findings Summary ---
        lines.append("## Findings Summary")
        lines.append("")
        fs = d["findings_summary"]
        lines.append(f"- Preflight available: {fs['preflight_available']}")
        lines.append(f"- Scan available: {fs['scan_available']}")
        lines.append(f"- Total agents found: {fs['total_agents_found']}")
        recommendations = fs.get("recommendations", [])
        if recommendations:
            lines.append("")
            lines.append("### Recommendations")
            lines.append("")
            for rec in recommendations:
                lines.append(f"- {rec}")
        empty_reason = fs.get("empty_state_reason")
        if empty_reason:
            lines.append("")
            lines.append(f"> {empty_reason}")
        lines.append("")

        # --- Limitations ---
        lines.append("## Limitations")
        lines.append("")
        lims = d["limitations"]
        if lims:
            lines.append("| Source | Identifier | Status | Detail |")
            lines.append("|--------|-----------|--------|--------|")
            for lim in lims:
                identifier = lim.get("probe") or lim.get("agent_name") or lim.get("agent_id", "-")
                status = lim.get("status") or lim.get("source_label", "unknown")
                lines.append(
                    f"| {lim['source']} | {identifier} | `{status}` | {lim['detail']} |"
                )
        else:
            lines.append("> *No limitations identified.*")
        lines.append("")

        # --- Provenance ---
        lines.append("## Provenance")
        lines.append("")
        prov = d["provenance"]
        lines.append(f"- Export ID: `{prov['export_id']}`")
        lines.append(f"- Generated at: {prov['generated_at']}")
        lines.append(f"- Host: {prov['host_id']}")
        observed = prov.get("observed_labels", [])
        lines.append(f"- Observed source labels: {', '.join(f'`{l}`' for l in observed) if observed else 'none'}")
        scan_src = prov.get("scan_source")
        if scan_src:
            lines.append(f"- Scan ID: `{scan_src['scan_id']}`")
            lines.append(f"- Scanned at: {scan_src['scanned_at']}")
            lines.append(f"- Environment: {scan_src['environment_id']}")
            lines.append(f"- Agents in scan: {scan_src['agent_count']}")

        return "\n".join(lines) + "\n"


def _get_label(record: dict) -> str:
    """Extract source label string from a record dict."""
    label = record.get("source_label", "unknown")
    if hasattr(label, "value"):
        return label.value
    return str(label)


def _get_risk(record: dict) -> str:
    """Extract risk level string from a record dict."""
    risk = record.get("risk_level", "unknown")
    if hasattr(risk, "value"):
        return risk.value
    return str(risk)


__all__ = [
    "PilotExportBundle",
    "PilotExportBuilder",
    "PilotJSONExporter",
    "PilotMarkdownExporter",
]
