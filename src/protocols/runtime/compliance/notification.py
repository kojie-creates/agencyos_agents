"""
Compliance Notification Service — WQ-258.

Generates and persists notifications when regulatory frameworks are updated
and rules are impacted.

Persists to runtime/data/compliance_notifications.json.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .impact_detector import ImpactedRule

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "compliance_notifications.json"


@dataclass(frozen=True)
class ComplianceNotification:
    """A notification generated when a regulatory framework update impacts rules."""
    notification_id: str          # UUID string
    framework_id: str
    version: str
    impacted_rule_ids: list[str]
    created_at: str               # ISO8601 datetime string
    message: str


class NotificationService:
    """
    Creates and stores compliance notifications.

    Persists to runtime/data/compliance_notifications.json.
    """

    def __init__(self, data_path: Path = _DATA_PATH) -> None:
        self._path = data_path
        self._pending: list[dict] = []
        self._load()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def notify(
        self,
        framework_id: str,
        version: str,
        impacted_rules: list[ImpactedRule],
    ) -> ComplianceNotification:
        """
        Create and persist a ComplianceNotification for a framework update.

        Args:
            framework_id: The ID of the updated framework.
            version: The new version string.
            impacted_rules: Rules identified as impacted by the update.

        Returns:
            The created ComplianceNotification.
        """
        rule_ids = [r.rule_id for r in impacted_rules]
        now = datetime.now(timezone.utc).isoformat()

        if rule_ids:
            message = (
                f"Regulatory framework '{framework_id}' updated to version '{version}'. "
                f"{len(rule_ids)} rule(s) impacted: {', '.join(rule_ids)}. "
                "Review compliance mappings."
            )
        else:
            message = (
                f"Regulatory framework '{framework_id}' updated to version '{version}'. "
                "No rules flagged as impacted."
            )

        notification = ComplianceNotification(
            notification_id=str(uuid.uuid4()),
            framework_id=framework_id,
            version=version,
            impacted_rule_ids=rule_ids,
            created_at=now,
            message=message,
        )
        self._pending.append(asdict(notification))
        self._save()
        return notification

    def get_pending(self) -> list[ComplianceNotification]:
        """Return all stored notifications, oldest first."""
        return [ComplianceNotification(**n) for n in self._pending]

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._pending = raw.get("notifications", [])
        except (json.JSONDecodeError, KeyError):
            pass

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"notifications": self._pending}
        self._path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
