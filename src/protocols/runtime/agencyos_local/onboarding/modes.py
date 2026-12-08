"""Mode catalogue for OBEXGATE Local onboarding (WQ-UNI-3304).

Five canonical modes binding strength profile, consent prompt level, preflight
degradation tolerance, and primary authority layer. Bindings are immutable.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Mapping


class Mode(str, Enum):
    M1 = "M1"  # Personal productivity
    M2 = "M2"  # Chatbot risk monitoring (default)
    M3 = "M3"  # Solo developer regulated-builder support
    M4 = "M4"  # Agent / tool execution
    M5 = "M5"  # Enterprise-managed endpoint


class StrengthProfile(str, Enum):
    LENIENT = "lenient"
    OBSERVATION_FIRST = "observation-first"
    REGULATED_STRICT = "regulated-strict"
    AGENT_BOUNDED = "agent-bounded"
    ENTERPRISE_CANONICAL = "enterprise-canonical"


class ConsentLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    BATCHED = "batched"
    ENTERPRISE_DEFINED = "enterprise-defined"


class PreflightTolerance(str, Enum):
    DEGRADED_OK_ON_RESUME = "degraded-OK"
    STRICT = "strict"


class AuthorityLayer(str, Enum):
    LOCAL = "local"
    LAN = "lan"
    ENTERPRISE = "enterprise"
    REGULATORY_DISCOVERY = "regulatory_discovery"


@dataclass(frozen=True)
class ModeBinding:
    mode: Mode
    primary_authority_layer: AuthorityLayer
    strength: StrengthProfile
    consent: ConsentLevel
    preflight_tolerance: PreflightTolerance
    requires_overlay_pack: bool
    requires_agent_pack: bool
    user_downgradable: bool


_BINDINGS: dict[Mode, ModeBinding] = {
    Mode.M1: ModeBinding(
        mode=Mode.M1,
        primary_authority_layer=AuthorityLayer.LOCAL,
        strength=StrengthProfile.LENIENT,
        consent=ConsentLevel.LOW,
        preflight_tolerance=PreflightTolerance.DEGRADED_OK_ON_RESUME,
        requires_overlay_pack=False,
        requires_agent_pack=False,
        user_downgradable=True,
    ),
    Mode.M2: ModeBinding(
        mode=Mode.M2,
        primary_authority_layer=AuthorityLayer.LOCAL,
        strength=StrengthProfile.OBSERVATION_FIRST,
        consent=ConsentLevel.MEDIUM,
        preflight_tolerance=PreflightTolerance.STRICT,
        requires_overlay_pack=False,
        requires_agent_pack=False,
        user_downgradable=True,
    ),
    Mode.M3: ModeBinding(
        mode=Mode.M3,
        primary_authority_layer=AuthorityLayer.LOCAL,
        strength=StrengthProfile.REGULATED_STRICT,
        consent=ConsentLevel.HIGH,
        preflight_tolerance=PreflightTolerance.STRICT,
        requires_overlay_pack=True,
        requires_agent_pack=False,
        user_downgradable=True,
    ),
    Mode.M4: ModeBinding(
        mode=Mode.M4,
        primary_authority_layer=AuthorityLayer.LOCAL,
        strength=StrengthProfile.AGENT_BOUNDED,
        consent=ConsentLevel.BATCHED,
        preflight_tolerance=PreflightTolerance.STRICT,
        requires_overlay_pack=False,
        requires_agent_pack=True,
        user_downgradable=True,
    ),
    Mode.M5: ModeBinding(
        mode=Mode.M5,
        primary_authority_layer=AuthorityLayer.ENTERPRISE,
        strength=StrengthProfile.ENTERPRISE_CANONICAL,
        consent=ConsentLevel.ENTERPRISE_DEFINED,
        preflight_tolerance=PreflightTolerance.STRICT,
        requires_overlay_pack=False,
        requires_agent_pack=False,
        user_downgradable=False,
    ),
}


MODE_BINDINGS: Mapping[Mode, ModeBinding] = MappingProxyType(_BINDINGS)


DEFAULT_MODE: Mode = Mode.M2
