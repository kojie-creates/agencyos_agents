"""
SME simplified Annex IV bridge — Art 11(2) technical documentation form.

Pre-built skeleton for the EU AI Act SME simplified Annex IV form.
Activated by flipping is_active in annex_iv_sme_config.json when the EU
Commission publishes the official simplified form.

The SME form has the same 9 content sections as full Annex IV; only
the format is simplified. This bridge maps compliance engine outputs
to the SME form fields.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

try:
    from src.protocols.runtime.compliance.eu_ai_act.art16_29_conformity_pack import (
        Art1629ConformityPack,
    )
    _CONFORMITY_AVAILABLE = True
except ImportError:
    _CONFORMITY_AVAILABLE = False
    Art1629ConformityPack = None  # type: ignore[assignment]

try:
    from src.protocols.runtime.compliance.gdpr.art35.schema import (
        RiskAssessment,
        MitigationMeasure,
    )
    _DPIA_AVAILABLE = True
except ImportError:
    _DPIA_AVAILABLE = False
    RiskAssessment = None  # type: ignore
    MitigationMeasure = None  # type: ignore

try:
    from src.protocols.runtime.reporting.bucket_registry import (
        Bucket3FixedFormat,
        FixedSection,
        default_registry,
    )
    _BUCKET_AVAILABLE = True
except ImportError:
    _BUCKET_AVAILABLE = False
    Bucket3FixedFormat = None  # type: ignore
    FixedSection = None  # type: ignore
    default_registry = None  # type: ignore

_log = logging.getLogger("runtime.compliance.eu_ai_act.annex_iv_sme_bridge")

_CONFIG_PATH = "runtime/reporting/templates/annex_iv_sme_config.json"


class AnnexIVSMEBridge:
    """Bridge for the SME simplified Annex IV technical documentation form.

    Produces Bucket3FixedFormat reports from compliance engine outputs.
    Only operational when ``annex_iv_sme_config.json`` has ``is_active: true``.

    Usage:
        bridge = AnnexIVSMEBridge()
        if bridge.is_active():
            report = bridge.build(conformity_pack, risk_assessments, mitigations)
    """

    def __init__(self, config_path: str = _CONFIG_PATH) -> None:
        self._config_path = Path(config_path)
        self._config: Optional[dict[str, Any]] = None
        self._load_config()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_active(self) -> bool:
        """Check whether the SME simplified form is active.

        Returns False until the EU Commission publishes the official
        simplified form and the config is updated.
        """
        if self._config is None:
            return False
        return bool(self._config.get("is_active", False))

    def activation_status(self) -> dict[str, Any]:
        """Return current activation status for monitoring purposes.

        Returns dict with keys:
            is_active, commission_publication_date, effective_date,
            publication_source_url, activation_instructions
        """
        if self._config is None:
            return {
                "is_active": False,
                "commission_publication_date": None,
                "effective_date": None,
                "publication_source_url": "",
                "activation_instructions": "Config not loaded — check annec_iv_sme_config.json path",
            }
        return {
            "is_active": self._config.get("is_active", False),
            "commission_publication_date": self._config.get("commission_publication_date"),
            "effective_date": self._config.get("effective_date"),
            "publication_source_url": self._config.get("publication_source_url", ""),
            "activation_instructions": self._config.get("activation_instructions", ""),
        }

    def build(
        self,
        conformity_pack: Any = None,
        risk_assessments: Optional[list[Any]] = None,
        mitigation_measures: Optional[list[Any]] = None,
        provider_name: str = "",
        system_name: str = "",
        **kwargs: Any,
    ) -> Any:
        """Build an SME simplified Annex IV report.

        Parameters
        ----------
        conformity_pack:
            Art1629ConformityPack with technical documentation, standards,
            and declaration of conformity.
        risk_assessments:
            Risk assessments for risk management section (Art 9).
        mitigation_measures:
            Mitigation measures for risk management section.
        provider_name:
            Provider name for general description.
        system_name:
            AI system name for general description.
        **kwargs:
            Additional field overrides.

        Returns
        -------
        Bucket3FixedFormat or None if inactive.

        Raises
        ------
        RuntimeError
            If bridge is not active (is_active false).
        """
        if not self.is_active():
            raise RuntimeError(
                "SME simplified Annex IV form is not active. "
                "Wait for EU Commission publication and set is_active=true "
                "in annec_iv_sme_config.json"
            )

        if not _BUCKET_AVAILABLE:
            raise RuntimeError("Bucket registry modules not available")

        if self._config is None:
            raise RuntimeError("Annex IV config not loaded")

        sections_config = self._config.get("sections", [])
        fixed_sections: list[Any] = []

        for sec_cfg in sections_config:
            body_parts: list[str] = []
            for sub in sec_cfg.get("subsections", []):
                label = sub.get("label", "")
                fields = sub.get("fields", [])
                field_values = {f: kwargs.get(f, "") for f in fields}
                populated = {k: v for k, v in field_values.items() if v}
                if populated:
                    body_parts.append(f"{label}: {', '.join(f'{k}={v}' for k, v in populated.items())}")

            body = "\n".join(body_parts) if body_parts else f"{sec_cfg['title']} — pending SME input"
            fixed_sections.append(
                FixedSection(
                    section_id=sec_cfg["section_id"],
                    title=sec_cfg["title"],
                    body=body,
                )
            )

        return Bucket3FixedFormat(
            format_id=f"annex_iv_sme_{provider_name or 'unknown'}_{system_name or 'unknown'}",
            framework_id="EU_AI_ACT_SME",
            template_path=str(self._config_path),
            sections=tuple(fixed_sections),
            generated_at="",
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_config(self) -> None:
        """Load annex_iv_sme_config.json."""
        if not self._config_path.exists():
            _log.warning("Annex IV SME config not found at %s", self._config_path)
            self._config = None
            return
        try:
            with open(self._config_path, encoding="utf-8") as f:
                self._config = json.load(f)
        except (json.JSONDecodeError, OSError) as exc:
            _log.warning("Failed to load Annex IV SME config: %s", exc)
            self._config = None
