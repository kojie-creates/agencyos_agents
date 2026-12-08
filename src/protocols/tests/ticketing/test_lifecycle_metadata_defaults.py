from __future__ import annotations

from pathlib import Path

from tests.ticketing.test_packet_builder import _ticket
from tools.ticketing.packet_builder import build


def test_packet_builder_emits_lifecycle_rails_by_default() -> None:
    class Client:
        def list_links(self, *args, **kwargs):
            return []

        def list_handoffs(self, *args, **kwargs):
            return []

    packet = build(_ticket(), Client())

    assert packet["lifecycle_mode"] == "full"
    assert packet["split_allowed"] is False
    assert packet["closure_requires_qa"] is True
    assert packet["closure_requires_rtk"] is True
    assert "Do not create follow-up tickets" in packet["constraints"]


def test_schema_migration_adds_lifecycle_metadata_defaults() -> None:
    migration = Path("tools/ticketing/migrations/010_lifecycle_rails.sql").read_text(encoding="utf-8")

    assert "lifecycle_mode" in migration
    assert "split_allowed" in migration
    assert "split_approved_by" in migration
    assert "closure_requires_qa" in migration
    assert "closure_requires_rtk" in migration
