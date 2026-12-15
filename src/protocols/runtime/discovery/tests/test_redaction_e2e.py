"""End-to-end negative test for evidence redaction (WQ-UNI-3560, REQ-3560-009).

Plants one SYNTHETIC secret per pattern class in a fake provider, drives
the real pipeline (ScannerEngine.run_scan -> daemon-style persistence ->
PilotExportBuilder -> both exporters), then byte-scans every artifact the
pilot ships: zero raw secret occurrences, markers present, and the export
bundle's integrity hash verifies over the redacted content.

All secrets are clearly fake values (SYNTHETIC_KEY convention).
"""

from __future__ import annotations

from src.protocols.runtime.discovery.persistence import write_diff, write_inventory
from src.protocols.runtime.discovery.pilot_export import (
    PilotExportBuilder,
    PilotJSONExporter,
    PilotMarkdownExporter,
)
from src.protocols.runtime.discovery.scanner import ScannerEngine, ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


# One synthetic secret per pattern class (design section 2.3).
PLANTED_SECRETS = {
    "key-name": "synthetic-keyname-raw-value-0000",
    "secret-format": "sk-syntheticFAKEsyntheticFAKE0000",
    "high-entropy": "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789",
    "email": "shadow.operator@example.com",
}

EXPECTED_MARKERS = [
    "[REDACTED:key-name]",
    "[REDACTED:secret-format]",
    "[REDACTED:high-entropy]",
    "[REDACTED:email]",
]

TENANT = "pilot-tenant"
ENDPOINT = "tcp://10.0.0.5:11434"


class _PlantedSecretProvider(ScannerProvider):
    """Fake provider emitting one agent that carries all planted secrets."""

    @property
    def provider_name(self) -> str:
        return "planted_secret"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        return [
            DiscoveredAgent(
                agent_id="planted-1",
                agent_name=f"agent behind {PLANTED_SECRETS['secret-format']}",
                agent_type="llm",
                discovered_at="2026-07-02T10:15:30+00:00",
                source_provider="planted_secret",
                endpoint=ENDPOINT,
                metadata={
                    "OPENAI_API_KEY": PLANTED_SECRETS["key-name"],
                    "banner_snippet": (
                        f"HTTP/1.1 200 OK {PLANTED_SECRETS['secret-format']}"
                    ),
                    "session_blob": PLANTED_SECRETS["high-entropy"],
                    "contact": f"escalate to {PLANTED_SECRETS['email']}",
                },
            )
        ]


def test_no_planted_secret_survives_the_write_path(tmp_path):
    # --- capture: engine hook (REQ-007 path) ---
    engine = ScannerEngine(providers=[_PlantedSecretProvider()])
    scan = engine.run_scan("pilot-env")

    # --- daemon-style persistence (daemon.py run_once shape) ---
    inventory_path = write_inventory(TENANT, scan.discovered_agents, root=tmp_path)
    diff = ReconciliationDiff(
        tenant_id=TENANT,
        scan_id=scan.scan_id,
        timestamp=scan.scanned_at,
        unregistered=tuple(scan.discovered_agents),
        drifted=(),
        clean=(),
    )
    diff_path = write_diff(TENANT, diff, root=tmp_path)
    latest_path = diff_path.parent / "latest.json"

    # --- partner deliverable: export bundle + both serializers ---
    bundle = PilotExportBuilder().build(scan_result=scan, host_id="pilot-host")
    json_path = tmp_path / "pilot_export.json"
    json_path.write_text(PilotJSONExporter().export(bundle), encoding="utf-8")
    md_path = tmp_path / "pilot_export.md"
    md_path.write_text(PilotMarkdownExporter().export(bundle), encoding="utf-8")

    artifacts = [inventory_path, diff_path, latest_path, json_path, md_path]

    # --- byte-scan: zero raw secrets in ANY shipped artifact ---
    for artifact in artifacts:
        raw = artifact.read_bytes()
        for pattern_class, secret in PLANTED_SECRETS.items():
            assert secret.encode("utf-8") not in raw, (
                f"raw {pattern_class} secret leaked into {artifact.name}"
            )

    # --- markers present in the metadata-bearing JSON artifacts ---
    for artifact in (inventory_path, diff_path, latest_path, json_path):
        text = artifact.read_text(encoding="utf-8")
        for marker in EXPECTED_MARKERS:
            assert marker in text, f"{marker} missing from {artifact.name}"

    # Markdown renders agent_name -> the secret-format marker must be
    # visible (metadata is not rendered in the Markdown table).
    md_text = md_path.read_text(encoding="utf-8")
    assert "[REDACTED:secret-format]" in md_text

    # --- discovery evidence survives redaction ---
    json_text = json_path.read_text(encoding="utf-8")
    assert ENDPOINT in json_text

    # --- tamper evidence: hash commits to the redacted content ---
    assert bundle.verify_integrity() is True
