"""
Framework Bridge — WQ-UNI-008
==============================
Translates framework-specific schemas (UCL, ISO27001, SOC2) to a common
NormalizedControl schema for cross-framework comparison.

Design constraints:
- Known frameworks: "ucl", "iso27001", "soc2" (case-insensitive).
- Unknown frameworks → status="unverifiable", required_state="unverifiable".
- Missing or malformed control data → status="unverifiable".
- All outputs deterministic — no inferred states.
- normalize() returns None only if the framework is completely unrecognized
  AND no control_id can be matched — otherwise returns NormalizedControl with
  status="unverifiable".

Schema mappings:
  UCL:      control_state field (e.g. "enabled", "disabled", "required", "prohibited")
  ISO27001: control_status field (e.g. "implemented", "not_implemented", "partial")
  SOC2:     control_effective field (e.g. "effective", "ineffective", "not_tested")

Common required_state values produced by the bridge:
  "compliant"    — control is fully implemented/effective/enabled
  "non_compliant"— control is not implemented/ineffective/disabled
  "partial"      — partial implementation or deprecated state
  "unverifiable" — missing, unknown, or unverifiable data
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

KNOWN_FRAMEWORKS = frozenset({"ucl", "iso27001", "soc2"})

# Mapping tables for each framework's field values → common required_state.
_UCL_STATE_MAP: Dict[str, str] = {
    "enabled": "compliant",
    "required": "compliant",
    "implemented": "compliant",
    "disabled": "non_compliant",
    "prohibited": "non_compliant",
    "not_implemented": "non_compliant",
    "partial": "partial",
    "deprecated": "partial",
}

_ISO27001_STATE_MAP: Dict[str, str] = {
    "implemented": "compliant",
    "not_implemented": "non_compliant",
    "partial": "partial",
    "not_applicable": "unverifiable",
    "planned": "partial",
}

_SOC2_STATE_MAP: Dict[str, str] = {
    "effective": "compliant",
    "ineffective": "non_compliant",
    "not_tested": "unverifiable",
    "partial": "partial",
    "not_applicable": "unverifiable",
}


@dataclass(frozen=True)
class NormalizedControl:
    """
    Common normalized control schema produced by FrameworkBridge.

    Fields:
        control_id:      The UCL control identifier.
        framework:       The source framework name (lowercased).
        required_state:  Normalized state: "compliant" | "non_compliant" | "partial" | "unverifiable".
        raw_state:       The raw state value from the source framework.
        valid_from:      ISO 8601 timestamp of when this control's state was recorded (optional).
        valid_until:     ISO 8601 timestamp of when this control's state expires (optional).
        status:          "ok" | "unverifiable".
    """
    control_id: str
    framework: str
    required_state: str
    raw_state: str
    valid_from: Optional[str]
    valid_until: Optional[str]
    status: str


class FrameworkBridge:
    """
    Normalizes framework-specific control schemas to a common NormalizedControl.

    Supports UCL, ISO27001, and SOC2 frameworks. Unknown frameworks and missing
    control data are mapped to status="unverifiable".

    Usage::

        bridge = FrameworkBridge()
        norm = bridge.normalize("ucl", {"control_state": "enabled", ...}, "UCL-001")
        # norm.required_state == "compliant"
        # norm.status == "ok"
    """

    def normalize(
        self,
        framework_name: str,
        framework_state: Dict[str, Any],
        control_id: str,
    ) -> Optional[NormalizedControl]:
        """
        Normalize a framework-specific control state dict to NormalizedControl.

        Parameters
        ----------
        framework_name:
            The name of the framework (e.g. "ucl", "iso27001", "soc2").
            Case-insensitive.
        framework_state:
            Raw framework state dict containing framework-specific fields.
        control_id:
            The UCL control identifier being normalized.

        Returns
        -------
        NormalizedControl or None.
            Returns None only for completely unrecognized frameworks.
            Returns NormalizedControl with status="unverifiable" for missing/malformed data.
        """
        name = framework_name.lower()

        if name not in KNOWN_FRAMEWORKS:
            # Unknown framework — return None so the state machine can treat as unverifiable.
            return None

        valid_from = framework_state.get("valid_from")
        valid_until = framework_state.get("valid_until")

        if name == "ucl":
            return self._normalize_ucl(framework_state, control_id, valid_from, valid_until)
        elif name == "iso27001":
            return self._normalize_iso27001(framework_state, control_id, valid_from, valid_until)
        elif name == "soc2":
            return self._normalize_soc2(framework_state, control_id, valid_from, valid_until)

        # Should not reach here given KNOWN_FRAMEWORKS guard above.
        return None

    def _normalize_ucl(
        self,
        state: Dict[str, Any],
        control_id: str,
        valid_from: Optional[str],
        valid_until: Optional[str],
    ) -> NormalizedControl:
        raw = state.get("control_state")
        if raw is None:
            return NormalizedControl(
                control_id=control_id,
                framework="ucl",
                required_state="unverifiable",
                raw_state="",
                valid_from=valid_from,
                valid_until=valid_until,
                status="unverifiable",
            )
        normalized = _UCL_STATE_MAP.get(str(raw).lower(), "unverifiable")
        return NormalizedControl(
            control_id=control_id,
            framework="ucl",
            required_state=normalized,
            raw_state=str(raw),
            valid_from=valid_from,
            valid_until=valid_until,
            status="ok" if normalized != "unverifiable" else "unverifiable",
        )

    def _normalize_iso27001(
        self,
        state: Dict[str, Any],
        control_id: str,
        valid_from: Optional[str],
        valid_until: Optional[str],
    ) -> NormalizedControl:
        raw = state.get("control_status")
        if raw is None:
            return NormalizedControl(
                control_id=control_id,
                framework="iso27001",
                required_state="unverifiable",
                raw_state="",
                valid_from=valid_from,
                valid_until=valid_until,
                status="unverifiable",
            )
        normalized = _ISO27001_STATE_MAP.get(str(raw).lower(), "unverifiable")
        return NormalizedControl(
            control_id=control_id,
            framework="iso27001",
            required_state=normalized,
            raw_state=str(raw),
            valid_from=valid_from,
            valid_until=valid_until,
            status="ok" if normalized != "unverifiable" else "unverifiable",
        )

    def _normalize_soc2(
        self,
        state: Dict[str, Any],
        control_id: str,
        valid_from: Optional[str],
        valid_until: Optional[str],
    ) -> NormalizedControl:
        raw = state.get("control_effective")
        if raw is None:
            return NormalizedControl(
                control_id=control_id,
                framework="soc2",
                required_state="unverifiable",
                raw_state="",
                valid_from=valid_from,
                valid_until=valid_until,
                status="unverifiable",
            )
        normalized = _SOC2_STATE_MAP.get(str(raw).lower(), "unverifiable")
        return NormalizedControl(
            control_id=control_id,
            framework="soc2",
            required_state=normalized,
            raw_state=str(raw),
            valid_from=valid_from,
            valid_until=valid_until,
            status="ok" if normalized != "unverifiable" else "unverifiable",
        )
