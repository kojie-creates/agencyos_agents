"""
WQ-UNI-3110 — Orchestrator dataclasses, FrameworkVerdict enum, precedence rank,
and tenant-config JSON loader (Decision F).

Storage (Decision F): TenantComplianceConfig is loaded from
    runtime_state/tenant_compliance_config/{tenant_id}.json
Missing file ⇒ `load_tenant_config(...)` returns a config with no enabled
frameworks (the orchestrator then runs UCL only). Supabase migration is OUT
OF SCOPE for WQ-UNI-3110.

Precedence (Decision H — statutory severity): see PRECEDENCE_RANK below.
Frameworks not in the explicit list receive rank 1000 + alphabetical-tiebreak
via `precedence_key()`.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Optional


# ---------------------------------------------------------------------------
# Verdict enum (FrameworkDecision.verdict)
# ---------------------------------------------------------------------------


class FrameworkVerdict(str, Enum):
    PASS = "pass"
    BLOCK = "block"
    ADVISORY = "advisory"
    ERROR = "error"


# ---------------------------------------------------------------------------
# Decision input / output dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ComplianceDecisionContext:
    """Inputs the orchestrator passes (or makes available) to engines."""

    trace_id: str
    turn_number: int
    sequence: int
    tenant_id: str
    system_id: str
    provider_name: str
    region: str
    jurisdiction: str
    domain_tags: tuple[str, ...] = ()
    decision_payload: Mapping[str, Any] = field(default_factory=dict)
    ucl_control_id: str = ""
    ucl_state: str = ""  # EnforcementState string value (avoids hard import)


@dataclass(frozen=True)
class TenantComplianceConfig:
    """v1 tenant config (Decision F: JSON file on disk)."""

    tenant_id: str
    jurisdiction: str
    enabled_frameworks: frozenset[str] = frozenset()
    domain_profiles: frozenset[str] = frozenset()
    block_on_engine_error: bool = True
    per_engine_timeout_ms: int = 200
    indigenous_data_scope: bool = False


@dataclass(frozen=True)
class FrameworkDecision:
    framework_id: str
    engine_class: str
    verdict: FrameworkVerdict
    cvr_emitted: bool = False
    details: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "framework_id": self.framework_id,
            "engine_class": self.engine_class,
            "verdict": self.verdict.value,
            "cvr_emitted": self.cvr_emitted,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class AggregatedComplianceResult:
    overall_state: str  # EnforcementState string value
    contributing_decisions: tuple[FrameworkDecision, ...]
    blocked_by: tuple[str, ...]
    quarantined: tuple[str, ...]
    evaluated_at: str
    latency_ms_per_engine: Mapping[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "overall_state": self.overall_state,
            "contributing_decisions": [d.to_dict() for d in self.contributing_decisions],
            "blocked_by": list(self.blocked_by),
            "quarantined": list(self.quarantined),
            "evaluated_at": self.evaluated_at,
            "latency_ms_per_engine": dict(self.latency_ms_per_engine),
        }


# ---------------------------------------------------------------------------
# Decision H — blocked_by precedence rank
# ---------------------------------------------------------------------------


PRECEDENCE_RANK: dict[str, int] = {
    "eu_ai_act_art4": 1,           # definitions & scope
    "eu_ai_act_art5": 2,           # prohibited use
    "eu_ai_act_art6_15": 3,        # high-risk gating Art 6–15
    "eu_ai_act_art9": 4,           # risk management
    "eu_ai_act_art10": 5,          # data governance
    "eu_ai_act_art11": 6,          # technical documentation
    "eu_ai_act_art12": 7,          # record keeping
    "eu_ai_act_art13": 8,          # transparency
    "eu_ai_act_art14": 9,          # human oversight
    "eu_ai_act_art15": 10,         # accuracy & robustness
    "eu_ai_act_art26": 11,         # deployer obligations
    "gdpr_art22": 12,
    "gdpr_art9": 13,
    "uk_smcr": 14,
    "eidas": 15,
    "fda_samd_class3": 16,
    "hipaa": 17,
    "ftc_section5": 18,
}


def precedence_key(framework_id: str) -> tuple[int, str]:
    """Sort key for `blocked_by` ordering.

    Listed frameworks: explicit rank, alphabetical tiebreak by framework_id.
    Unlisted frameworks: rank 1000 + alphabetical-by-framework_id tiebreak.
    """
    if framework_id in PRECEDENCE_RANK:
        return (PRECEDENCE_RANK[framework_id], framework_id)
    return (1000, framework_id)


# ---------------------------------------------------------------------------
# Decision F — tenant config JSON loader
# ---------------------------------------------------------------------------


def _coerce_frozenset(value: Any) -> frozenset[str]:
    if value is None:
        return frozenset()
    if isinstance(value, (list, tuple, set, frozenset)):
        return frozenset(str(v) for v in value)
    raise TypeError(f"expected list/tuple/set, got {type(value).__name__}")


def load_tenant_config(
    tenant_id: str,
    *,
    config_dir: Optional[Path] = None,
) -> TenantComplianceConfig:
    """Load `TenantComplianceConfig` for `tenant_id` from disk.

    Decision F: missing file ⇒ tenant has no enabled frameworks (no error).
    The returned config carries the supplied tenant_id and an empty
    enabled_frameworks set; jurisdiction defaults to "" so the engine
    selector's stage 2 (jurisdiction intersect) rejects everything by design.

    `frameworks_enabled` is accepted as an alias for `enabled_frameworks`
    inside the loader (canonical name on the dataclass is `enabled_frameworks`).
    """
    if config_dir is None:
        from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import (
            DEFAULT_TENANT_CONFIG_DIR,
        )
        config_dir = DEFAULT_TENANT_CONFIG_DIR

    path = Path(config_dir) / f"{tenant_id}.json"
    if not path.exists():
        return TenantComplianceConfig(
            tenant_id=tenant_id,
            jurisdiction="",
        )

    raw = json.loads(path.read_text(encoding="utf-8"))
    enabled = raw.get("enabled_frameworks", raw.get("frameworks_enabled"))
    indigenous_data_scope = raw.get("indigenous_data_scope")
    if indigenous_data_scope is None:
        logger = logging.getLogger(__name__)
        logger.info(
            "indigenous_data_scope not set in tenant config %s; "
            "defaulting to False (backward compat)",
            path.name,
        )
        indigenous_data_scope = False
    return TenantComplianceConfig(
        tenant_id=str(raw.get("tenant_id", tenant_id)),
        jurisdiction=str(raw.get("jurisdiction", "")),
        enabled_frameworks=_coerce_frozenset(enabled),
        domain_profiles=_coerce_frozenset(raw.get("domain_profiles")),
        block_on_engine_error=bool(raw.get("block_on_engine_error", True)),
        per_engine_timeout_ms=int(raw.get("per_engine_timeout_ms", 200)),
        indigenous_data_scope=bool(indigenous_data_scope),
    )
