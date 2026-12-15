from __future__ import annotations

from typing import Any


JSONDict = dict[str, Any]


def build_handoff_packet(
    *,
    command_name: str,
    target_slug: str = "",
    execution_status: str = "",
    blocked_stage: str = "",
    friction: JSONDict | None = None,
    active_owner: str = "",
    changed_fields: JSONDict | None = None,
    artifacts_state: JSONDict | None = None,
    delivery_mode: str = "none",
) -> JSONDict:
    return {
        "packet_version": "1.0",
        "command_name": command_name,
        "target_slug": target_slug,
        "execution_status": execution_status,
        "blocked_stage": blocked_stage,
        "friction": dict(friction or {}),
        "active_owner": active_owner,
        "changed_fields": dict(changed_fields or {}),
        "artifacts_state": dict(artifacts_state or {}),
        "delivery_mode": delivery_mode,
    }


def summarize_handoff_packet(packet: JSONDict | None) -> list[str]:
    packet = dict(packet or {})
    friction = packet.get("friction") or {}
    changed_fields = packet.get("changed_fields") or {}
    artifacts_state = packet.get("artifacts_state") or {}

    lines = [
        f"- packet_version: {packet.get('packet_version', 'none') or 'none'}",
        f"- command_name: {packet.get('command_name', 'none') or 'none'}",
        f"- target_slug: {packet.get('target_slug', 'none') or 'none'}",
        f"- execution_status: {packet.get('execution_status', 'none') or 'none'}",
        f"- blocked_stage: {packet.get('blocked_stage', 'none') or 'none'}",
        f"- active_owner: {packet.get('active_owner', 'none') or 'none'}",
        f"- delivery_mode: {packet.get('delivery_mode', 'none') or 'none'}",
        f"- friction_type: {friction.get('friction_type', 'none') or 'none'}",
        f"- friction_owner: {friction.get('friction_owner', 'none') or 'none'}",
        f"- friction_signal: {friction.get('friction_signal', 'none') or 'none'}",
        f"- changed_fields: {', '.join(sorted(changed_fields.keys())) if changed_fields else 'none'}",
        f"- artifacts_state: {', '.join(sorted(artifacts_state.keys())) if artifacts_state else 'none'}",
    ]
    return lines
