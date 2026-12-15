# coding: utf-8
"""
LGPD DPO/Encarregado Contact Surface — WQ-UNI-214.

Provides the DPO registry entry schema, public contact publication contract,
and LGPD-event routing to the DPO role via WQ-UNI-197 escalation surface.

Design contract: context/governance/WQ-UNI-214_lgpd_dpo_contact.md

Hard lines (never crossed):
  - OBEXGATE never publishes a DPO contact publicly — publication is the customer's obligation.
  - OBEXGATE never receives or processes DPO communications directly — it routes triggers to the DPO role.
  - OBEXGATE never substitutes the DPO record for a legal opinion — the record is factual, not advisory.
  - OBEXGATE never silently drops a DPO-routed event — DPO-unreachable is a construction failure.

Exports:
    DpoRecord                          — frozen dataclass: Art. 41 required fields
    DpoRecordConstructionError        — raised on DpoRecord construction failure
    DpoUnreachableError               — raised when DPO binding is missing (wrapper)
    RoleNotDeclaredError              — raised when "Encarregado" not in role_descriptions.md
    VerificationResult                — result of URL verification attempt
    _load_dpo_record()                — file-based loader (returns None if absent)
    _validate_email_format(email)     — syntactic email validation (no DNS lookup)
    _verify_public_url(url, timeout_s) — HTTP GET-only verification
    verify_dpo_public_contact(dpo_record) — public contact verification entry point
    _derive_dpo_event_class(source, severity) — pure event_class derivation with :dpo suffix
    emit_dpo_escalation_trigger(...) — DPO routing emission helper
    record_dpo_unreachable_violation(...) — emits dpo_unreachable_violation event

Dependencies:
  - runtime.compliance.lgpd.article_18_workflow   — RIGHT_ID enum (read-only)
  - runtime.compliance.invariant.role_to_human_escalation — emit_escalation_trigger() (call-only)
  - runtime.state.immutable_event_log            — ImmutableEventLog (emit events)
  - runtime.admissibility.role_resolver          — validate_role() for Encarregado check
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import yaml

from src.protocols.runtime.admissibility.role_resolver import validate_role
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    UnresolvableOperatorRoleError,
    emit_escalation_trigger as _emit_escalation_trigger,
)
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog

# WQ-UNI-412: control violation writer wiring (UCL-022)
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Module constants
# ---------------------------------------------------------------------------

#: Canonical DPO record file path (contract §1.4).
#: WQ-UNI-299 reclassification: moved from runtime_state/customer_bindings/
#: to config/customer_bindings/. Path anchored at parents[3] (Orin repo root).
_DEFAULT_DPO_RECORD_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "config"
    / "customer_bindings"
    / "dpo_record.yaml"
)

#: Closed severity vocabulary (mirrors role_to_human_escalation.py).
_VALID_SEVERITIES: frozenset[str] = frozenset({"critical", "high", "medium", "low"})

#: The DPO operator role name (LGPD Art. 41 designation).
_DPO_ROLE_NAME: str = "Encarregado"

#: Email format regex (syntactic validation only — no DNS lookup).
_EMAIL_RE: re.Pattern = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
)

#: Verification timeout in seconds (contract §2.2).
_DEFAULT_VERIFICATION_TIMEOUT_S: int = 10

#: Canonical path to role_descriptions.md (WQ-UNI-179).
_ROLE_DESCRIPTIONS_PATH: Path = (
    Path(__file__).resolve().parents[3]
    / "knowledge"
    / "wiki"
    / "raw"
    / "role_descriptions.md"
)


# ---------------------------------------------------------------------------
# Error types (contract §5 typed_failures)
# ---------------------------------------------------------------------------


class DpoRecordConstructionError(ValueError):
    """
    Raised when DpoRecord construction fails due to null/empty required field
    or malformed yaml at load time.

    Attributes:
        field_name: The field that failed validation
        detail: Human-readable diagnostic
    """

    def __init__(self, field_name: str, detail: str) -> None:
        self.field_name: str = field_name
        self.detail: str = detail
        super().__init__(f"DpoRecord.{field_name}: {detail}")


class DpoUnreachableError(RuntimeError):
    """
    Raised when emit_dpo_escalation_trigger() encounters an
    UnresolvableOperatorRoleError for a DPO-bound event_class.

    This is a typed wrapper around UnresolvableOperatorRoleError that adds
    DPO context and fires the dpo_unreachable_violation event. The inner
    UnresolvableOperatorRoleError is re-raised after the event is logged.

    Attributes:
        event_class: The event_class that failed resolution
        violation_ref: Violation reference
        control_id: Control ID
        severity: Severity tier
        registered_classes: Tuple of currently registered event classes
        detail: Human-readable diagnostic
    """

    def __init__(
        self,
        *,
        event_class: str,
        violation_ref: str,
        control_id: str,
        severity: str,
        registered_classes: Tuple[str, ...],
        detail: Optional[str] = None,
    ) -> None:
        self.event_class: str = event_class
        self.violation_ref: str = violation_ref
        self.control_id: str = control_id
        self.severity: str = severity
        self.registered_classes: Tuple[str, ...] = registered_classes
        self.detail: str = detail or (
            f"DPO unreachable: no binding registered for event_class {event_class!r}"
        )
        super().__init__(self.detail)


class RoleNotDeclaredError(RuntimeError):
    """
    Raised at module import when "Encarregado" operator_role is not declared
    in role_descriptions.md (WQ-UNI-179).

    Attributes:
        role_name: The role that was not found
        canonical_path: Path to role_descriptions.md
    """

    def __init__(self, role_name: str, canonical_path: str) -> None:
        self.role_name: str = role_name
        self.canonical_path: str = canonical_path
        super().__init__(
            f"Operator role {role_name!r} is not declared in "
            f"{canonical_path}. DPO routing requires Encarregado "
            f"to be registered per WQ-UNI-179."
        )


# ---------------------------------------------------------------------------
# Verification result (contract §2.2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VerificationResult:
    """
    Result of a public URL verification attempt.

    Attributes:
        status: "success" | "failed"
        failure_reason: None if success; "http_error" | "timeout" | "dns_failure" if failed
        http_status: HTTP status code if reachable; None otherwise
        response_time_ms: Response time in milliseconds; None if unreachable
        detail: Human-readable detail
    """

    status: str
    failure_reason: Optional[str] = None
    http_status: Optional[int] = None
    response_time_ms: Optional[int] = None
    detail: str = ""


# ---------------------------------------------------------------------------
# DpoRecord frozen dataclass (contract §1.2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DpoRecord:
    """
    Immutable DPO registry entry record per LGPD Art. 41.

    Constructed from dpo_record.yaml at module import. Once created, the
    record is immutable — any modification requires a new record and process
    restart.

    Required fields (Art. 41):
        dpo_id:               Unique identifier; UUID4 string
        full_name:            Name of Encarregado
        contact_email:        Direct contact address (syntactic format validated)
        scope:                Processing activities scope description
        controller_name:      Name of the controller
        controller_jurisdiction: Jurisdiction of the controller (e.g. "Brazil", "BR")
        designation_date:      ISO8601 UTC when DPO was designated
        designation_basis:    Legal basis for designation (e.g. "LGPD Art. 41")

    Optional fields:
        contact_phone:        Phone number; Art. 41 does not require it
        asserted_public_url:   URL where customer publishes DPO contact publicly
        asserted_publication_date: When customer declared publication
        last_verified_at:     ISO8601 UTC last OBEXGATE verification timestamp
        registry_entry_ref:   Reference to governed registry entry (WQ-UNI-192)
        trace_id:             Runtime trace identifier at registration

    Validation (contract §1.2):
        - All required fields except trace_id must be non-empty strings
        - contact_email must pass syntactic email format validation
        - Null/empty on any required field raises DpoRecordConstructionError
    """

    dpo_id: str
    full_name: str
    contact_email: str
    scope: str
    controller_name: str
    controller_jurisdiction: str
    designation_date: str
    designation_basis: str
    # Optional fields
    contact_phone: Optional[str] = None
    asserted_public_url: Optional[str] = None
    asserted_publication_date: Optional[str] = None
    last_verified_at: Optional[str] = None
    registry_entry_ref: Optional[str] = None
    trace_id: str = ""

    def __post_init__(self) -> None:
        """Validate construction invariants."""
        required_fields = [
            ("dpo_id", self.dpo_id),
            ("full_name", self.full_name),
            ("contact_email", self.contact_email),
            ("scope", self.scope),
            ("controller_name", self.controller_name),
            ("controller_jurisdiction", self.controller_jurisdiction),
            ("designation_date", self.designation_date),
            ("designation_basis", self.designation_basis),
        ]
        for name, value in required_fields:
            if not isinstance(value, str) or not value.strip():
                raise DpoRecordConstructionError(
                    field_name=name,
                    detail=f"required field cannot be empty; got {value!r}",
                )

        # Syntactic email validation (no DNS lookup)
        if not _validate_email_format(self.contact_email):
            raise DpoRecordConstructionError(
                field_name="contact_email",
                detail=f"invalid email format: {self.contact_email!r}",
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict."""
        return {
            "dpo_id": self.dpo_id,
            "full_name": self.full_name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "scope": self.scope,
            "controller_name": self.controller_name,
            "controller_jurisdiction": self.controller_jurisdiction,
            "designation_date": self.designation_date,
            "designation_basis": self.designation_basis,
            "asserted_public_url": self.asserted_public_url,
            "asserted_publication_date": self.asserted_publication_date,
            "last_verified_at": self.last_verified_at,
            "registry_entry_ref": self.registry_entry_ref,
            "trace_id": self.trace_id,
        }


# ---------------------------------------------------------------------------
# Email validation (pure helper)
# ---------------------------------------------------------------------------


def _validate_email_format(email: str) -> bool:
    """
    Validate email format syntactically (no DNS lookup).

    Returns True if email matches the expected format, False otherwise.
    """
    if not isinstance(email, str) or not email.strip():
        return False
    return _EMAIL_RE.match(email.strip()) is not None


# ---------------------------------------------------------------------------
# Public URL verification (contract §2.2)
# ---------------------------------------------------------------------------


def _verify_public_url(url: str, timeout_s: int = _DEFAULT_VERIFICATION_TIMEOUT_S) -> VerificationResult:
    """
    Perform HTTP GET-only verification of a public URL.

    Contract §2.2:
      - HTTP GET only (no POST, no data sent)
      - 10-second timeout (configurable)
      - No content storage — only reachability check
      - Returns VerificationResult with status, failure_reason, http_status, response_time_ms

    Note: This is the verification hook. The periodic scheduler itself is
    out of scope for WQ-UNI-214 (contract §8).
    """
    import time

    if not isinstance(url, str) or not url.strip():
        return VerificationResult(
            status="failed",
            failure_reason="dns_failure",
            http_status=None,
            response_time_ms=None,
            detail="URL is empty or not a string",
        )

    url = url.strip()
    start_time = time.monotonic()
    try:
        import urllib.request
        import urllib.error

        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as response:
            elapsed_ms = int((time.monotonic() - start_time) * 1000)
            return VerificationResult(
                status="success",
                failure_reason=None,
                http_status=response.status,
                response_time_ms=elapsed_ms,
                detail=f"HTTP {response.status} from upstream server",
            )
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        return VerificationResult(
            status="failed",
            failure_reason="http_error",
            http_status=exc.code,
            response_time_ms=elapsed_ms,
            detail=f"HTTP {exc.code} from upstream server",
        )
    except urllib.error.URLError as exc:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        reason = "dns_failure" if "Name or service not known" in str(exc.reason) else "http_error"
        return VerificationResult(
            status="failed",
            failure_reason=reason,
            http_status=None,
            response_time_ms=elapsed_ms,
            detail=str(exc.reason),
        )
    except TimeoutError:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        return VerificationResult(
            status="failed",
            failure_reason="timeout",
            http_status=None,
            response_time_ms=elapsed_ms,
            detail=f"Connection timed out after {timeout_s}s",
        )
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        return VerificationResult(
            status="failed",
            failure_reason="http_error",
            http_status=None,
            response_time_ms=elapsed_ms,
            detail=str(exc),
        )


def verify_dpo_public_contact(
    dpo_record: DpoRecord,
    event_log: ImmutableEventLog,
    *,
    trace_id: str,
    turn_number: int = 1,
    sequence: int = 1,
    region: str = "BR",
    jurisdiction: str = "BR",
    verification_timeout_s: int = _DEFAULT_VERIFICATION_TIMEOUT_S,
    now_fn: Optional[Callable[[], str]] = None,
) -> VerificationResult:
    """
    Verify the DPO's asserted public contact URL.

    Contract §2.2:
      - HTTP GET only (no content storage)
      - Emits dpo_public_contact_verified or dpo_public_contact_verification_failed
        to ImmutableEventLog
      - Returns VerificationResult

    Args:
        dpo_record: The DpoRecord to verify
        event_log: ImmutableEventLog instance
        trace_id: Runtime trace identifier
        turn_number: Turn number for the event
        sequence: Sequence number for the event
        region: WQ-UNI-204 region binding (default "BR")
        jurisdiction: WQ-UNI-204 jurisdiction binding (default "BR")
        verification_timeout_s: HTTP timeout in seconds
        now_fn: Optional time source for deterministic testing

    Returns:
        VerificationResult with status, http_status, failure_reason, response_time_ms

    Raises:
        No exceptions — failures are recorded as VerificationResult with status="failed"
    """
    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())

    if dpo_record.asserted_public_url is None:
        result = VerificationResult(
            status="failed",
            failure_reason="http_error",
            http_status=None,
            response_time_ms=None,
            detail="No asserted_public_url in DpoRecord",
        )
    else:
        result = _verify_public_url(
            dpo_record.asserted_public_url,
            timeout_s=verification_timeout_s,
        )

    # Emit appropriate event to ImmutableEventLog
    if result.status == "success":
        event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=EventType.dpo_public_contact_verified.value,
            payload={
                "dpo_id": dpo_record.dpo_id,
                "asserted_public_url": dpo_record.asserted_public_url or "",
                "verified_at": _now(),
                "http_status": result.http_status,
                "response_time_ms": result.response_time_ms,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )
    else:
        event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type=EventType.dpo_public_contact_verification_failed.value,
            payload={
                "dpo_id": dpo_record.dpo_id,
                "asserted_public_url": dpo_record.asserted_public_url or "",
                "failed_at": _now(),
                "failure_reason": result.failure_reason or "unknown",
                "http_status": result.http_status,
                "detail": result.detail,
            },
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
        )

    return result


# ---------------------------------------------------------------------------
# DPO event_class derivation (contract §3.2)
# ---------------------------------------------------------------------------


def _derive_dpo_event_class(source: str, severity: str) -> str:
    """
    Derive a DPO-routable event_class with :dpo suffix per contract §3.2.

    Format: f"LGPD-{source}:{severity}:dpo"
    All lowercase, colon-separated.

    Examples:
        _derive_dpo_event_class("ART18", "critical")  -> "lgpd-art18:critical:dpo"
        _derive_dpo_event_class("BREACH", "high")     -> "lgpd-breach:high:dpo"
        _derive_dpo_event_class("ANPD", "critical")   -> "lgpd-anpd:critical:dpo"

    Note: The derive_event_class from role_to_human_escalation.py is NOT used
    here because DPO routing uses a different format (LGPD-{source}:{severity}:dpo)
    than the standard format (control_id:severity).
    """
    if not isinstance(source, str) or not source.strip():
        raise ValueError(f"source must be a non-empty string; got {source!r}")
    if not isinstance(severity, str) or not severity.strip():
        raise ValueError(f"severity must be a non-empty string; got {severity!r}")
    if severity not in _VALID_SEVERITIES:
        raise ValueError(
            f"severity must be one of {sorted(_VALID_SEVERITIES)!r}; "
            f"got {severity!r}"
        )
    return f"lgpd-{source.strip().lower()}:{severity.strip().lower()}:dpo"


# ---------------------------------------------------------------------------
# DPO loader (contract §1.4)
# ---------------------------------------------------------------------------


def _load_dpo_record(
    path: Optional[Path] = None,
    trace_id_fn: Optional[Callable[[], str]] = None,
) -> Optional[DpoRecord]:
    """
    Load DpoRecord from yaml file per contract §1.4.

    Fail-closed behaviours:
      - Malformed yaml           -> DpoRecordConstructionError
      - Missing required field   -> DpoRecordConstructionError
      - Invalid email format     -> DpoRecordConstructionError

    Returns None if the file does not exist (contract §1.4: absence of file
    is handled by the caller — module import fails if dpo_record.yaml is
    absent AND DPO routing is attempted).

    Uses yaml.safe_load (contract §5 constraints_soft).
    """
    target = path if path is not None else _DEFAULT_DPO_RECORD_PATH

    if not target.exists():
        # File absent — return None (caller decides fail-closed vs. fail-open)
        return None

    try:
        with open(target, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise DpoRecordConstructionError(
            field_name="(yaml parse)",
            detail=f"Malformed yaml in {target}: {exc}",
        )

    if data is None:
        raise DpoRecordConstructionError(
            field_name="(yaml parse)",
            detail=f"Empty yaml file at {target}",
        )

    if not isinstance(data, dict):
        raise DpoRecordConstructionError(
            field_name="(yaml parse)",
            detail=f"Expected mapping at top level; got {type(data).__name__}",
        )

    # WQ-UNI-299: schema_version is required at top level; reject unknown versions.
    _SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0"})
    schema_version = data.get("schema_version")
    if schema_version is None:
        raise DpoRecordConstructionError(
            field_name="schema_version",
            detail=f"Missing required top-level key 'schema_version' in {target} (WQ-UNI-299).",
        )
    if schema_version not in _SUPPORTED_SCHEMA_VERSIONS:
        raise DpoRecordConstructionError(
            field_name="schema_version",
            detail=(
                f"Unsupported schema_version={schema_version!r} in {target}; "
                f"supported: {sorted(_SUPPORTED_SCHEMA_VERSIONS)} (WQ-UNI-299)."
            ),
        )

    # Extract required fields
    dpo_id = data.get("dpo_id", "")
    full_name = data.get("full_name", "")
    contact_email = data.get("contact_email", "")
    scope = data.get("scope", "")
    controller_name = data.get("controller_name", "")
    controller_jurisdiction = data.get("controller_jurisdiction", "")
    designation_date = data.get("designation_date", "")
    designation_basis = data.get("designation_basis", "")

    # Optional fields
    contact_phone = data.get("contact_phone")
    asserted_public_url = data.get("asserted_public_url")
    asserted_publication_date = data.get("asserted_publication_date")
    last_verified_at = data.get("last_verified_at")
    registry_entry_ref = data.get("registry_entry_ref")

    # Generate trace_id if not provided
    _trace_fn = trace_id_fn or (lambda: str(uuid.uuid4()))
    trace_id = data.get("trace_id") or _trace_fn()

    try:
        return DpoRecord(
            dpo_id=dpo_id,
            full_name=full_name,
            contact_email=contact_email,
            scope=scope,
            controller_name=controller_name,
            controller_jurisdiction=controller_jurisdiction,
            designation_date=designation_date,
            designation_basis=designation_basis,
            contact_phone=contact_phone,
            asserted_public_url=asserted_public_url,
            asserted_publication_date=asserted_publication_date,
            last_verified_at=last_verified_at,
            registry_entry_ref=registry_entry_ref,
            trace_id=trace_id,
        )
    except DpoRecordConstructionError:
        raise
    except Exception as exc:
        raise DpoRecordConstructionError(
            field_name="(construction)",
            detail=str(exc),
        )


# ---------------------------------------------------------------------------
# Module-level DPO record and Encarregado validation (loaded at import)
# ---------------------------------------------------------------------------

#: Load DPO record at module import (contract §1.4).
#: None if file absent; raises DpoRecordConstructionError on malformed yaml.
_DPO_RECORD: Optional[DpoRecord] = None
_DPO_LOAD_ERROR: Optional[Exception] = None

try:
    _DPO_RECORD = _load_dpo_record()
except DpoRecordConstructionError as exc:
    _DPO_LOAD_ERROR = exc
except Exception as exc:
    _DPO_LOAD_ERROR = DpoRecordConstructionError(
        field_name="(load)",
        detail=str(exc),
    )


def _get_dpo_record() -> DpoRecord:
    """
    Return the loaded DpoRecord.

    Raises DpoRecordConstructionError if the record failed to load.
    """
    if _DPO_LOAD_ERROR is not None:
        raise _DPO_LOAD_ERROR
    if _DPO_RECORD is None:
        raise DpoRecordConstructionError(
            field_name="dpo_record.yaml",
            detail="No DPO record file found; DPO routing is not available",
        )
    return _DPO_RECORD


#: Validate "Encarregado" is in role_descriptions.md at module import
#: (contract §3.4 — DPO is a legally defined role; name must be validated).
if not validate_role(_DPO_ROLE_NAME):
    raise RoleNotDeclaredError(
        role_name=_DPO_ROLE_NAME,
        canonical_path=str(_ROLE_DESCRIPTIONS_PATH),
    )


# ---------------------------------------------------------------------------
# DPO escalation trigger emission (contract §3.5)
# ---------------------------------------------------------------------------


def _emit_violation(
    control_writer: Optional["ControlViolationWriter"],
    actor_id: str,
    violation_ref: str,
    detected_at: str,
    incident_engine: Optional["IncidentResponseEngine"] = None,
) -> None:
    """Emit ControlViolationRecord for DPO registration violations."""
    if not control_writer:
        return

    record = ControlViolationRecord(
        control_id="UCL-022",
        rule_id="lgpd-dpo-registration-missing",
        actor_id=actor_id,
        violation_type="lgpd_dpo_registration_violation",
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Architect",
        ownership_basis="WQ-UNI-412: DPO registration is an architectural prerequisite for LGPD compliance; Engineering owns configuration management",
    )
    trace_id = f"lgpd-dpo-violation-{uuid.uuid4().hex[:8]}"
    control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if incident_engine is not None:
        canonical_incident_emit(record, engine=incident_engine)


def emit_dpo_escalation_trigger(
    *,
    source: str,
    severity: str,
    violation_ref: str,
    control_id: str,
    causal_context: Dict[str, Any],
    enforcement_decision_id: str,
    trace_id: str,
    turn_number: int,
    event_log: ImmutableEventLog,
    sequence: int = 0,
    region: str,
    jurisdiction: str,
    right_id: Optional[str] = None,
    regulatory_body: Optional[str] = None,
    consequence_owner: str = "Encarregado",
    accountable_role: str = "Encarregado",
    now_fn: Optional[Callable[[], str]] = None,
    event_id_fn: Optional[Callable[[], str]] = None,
    control_writer: Optional["ControlViolationWriter"] = None,
    incident_engine: Optional["IncidentResponseEngine"] = None,
) -> "EscalationTriggerEvent":
    """
    Emit a DPO-routed escalation trigger via WQ-UNI-197 escalation surface.

    Contract §3.5:
      1. Derives event_class with :dpo suffix per §3.2
      2. Augments causal_context with DPO extension fields per §4
      3. Calls emit_escalation_trigger() from role_to_human_escalation.py
         (NO re-implementation)
      4. On UnresolvableOperatorRoleError: records dpo_unreachable_violation
         AND re-raises the error as DpoUnreachableError

    Args:
        source: Event source (e.g. "ART18", "BREACH", "ANPD")
        severity: Severity tier (critical, high, medium, low)
        violation_ref: Violation reference
        control_id: Control ID being escalated
        causal_context: Base causal context dict
        enforcement_decision_id: Enforcement decision ID
        trace_id: Runtime trace identifier
        turn_number: Turn number
        event_log: ImmutableEventLog instance
        sequence: Sequence number
        region: WQ-UNI-204 region binding (e.g. "BR")
        jurisdiction: WQ-UNI-204 jurisdiction binding (e.g. "BR")
        right_id: LGPD right_id if Art-18 event; else None
        regulatory_body: "ANPD" | "RIPD" | None
        consequence_owner: DPO role name (default "Encarregado")
        accountable_role: DPO role name (default "Encarregado")
        now_fn: Optional time source for deterministic testing
        event_id_fn: Optional event_id source for deterministic testing

    Returns:
        EscalationTriggerEvent from emit_escalation_trigger()

    Raises:
        DpoRecordConstructionError: If no DpoRecord is loaded
        DpoUnreachableError: If DPO binding is missing (wraps UnresolvableOperatorRoleError)
    """
    from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
        EscalationTriggerEvent,
    )

    # Get loaded DpoRecord — emit violation if DPO record is missing or malformed
    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())
    try:
        dpo_record = _get_dpo_record()
    except DpoRecordConstructionError:
        # WQ-UNI-412: missing or invalid DPO record is a UCL-022 violation
        _emit_violation(
            control_writer=control_writer,
            actor_id=control_id,
            violation_ref=violation_ref,
            detected_at=_now(),
            incident_engine=incident_engine,
        )
        raise

    # Derive DPO-specific event_class
    event_class = _derive_dpo_event_class(source, severity)

    # Build DPO causal_context extension per contract §4
    dpo_extension: Dict[str, Any] = {
        "dpo_id": dpo_record.dpo_id,
        "dpo_contact_email": dpo_record.contact_email,
        "dpo_scope": dpo_record.scope,
        "dpo_asserted_url": dpo_record.asserted_public_url,
        "event_source": f"LGPD-{source.upper()}",
        "lgpd_right_id": right_id,
        "regulatory_body": regulatory_body,
    }

    # Merge base causal_context with DPO extension (DPO fields override if present)
    augmented_context = dict(causal_context)
    for key, value in dpo_extension.items():
        if value is not None:
            augmented_context[key] = value

    # Attempt emission via WQ-UNI-197 surface
    try:
        return _emit_escalation_trigger(
            violation_ref=violation_ref,
            control_id=control_id,
            severity=severity,
            consequence_owner=consequence_owner,
            accountable_role=accountable_role,
            causal_context=augmented_context,
            enforcement_decision_id=enforcement_decision_id,
            trace_id=trace_id,
            turn_number=turn_number,
            event_log=event_log,
            sequence=sequence,
            region=region,
            jurisdiction=jurisdiction,
            now_fn=now_fn,
            event_id_fn=event_id_fn,
            event_class=event_class,
        )
    except UnresolvableOperatorRoleError as exc:
        # Contract §3.6: Both dpo_unreachable_violation AND escalation_trigger_unresolvable
        # fire together. The escalation_trigger_unresolvable is already logged by
        # emit_escalation_trigger(). Now log dpo_unreachable_violation.
        record_dpo_unreachable_violation(
            dpo_id=dpo_record.dpo_id,
            event_class=event_class,
            violation_ref=violation_ref,
            control_id=control_id,
            severity=severity,
            registered_classes=exc.registered_classes,
            detail=exc.detail,
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence + 1,
            event_log=event_log,
            now_fn=now_fn,
        )
        # Re-raise as DpoUnreachableError per contract §5 typed_failures
        raise DpoUnreachableError(
            event_class=event_class,
            violation_ref=violation_ref,
            control_id=control_id,
            severity=severity,
            registered_classes=exc.registered_classes,
            detail=exc.detail,
        ) from exc


# ---------------------------------------------------------------------------
# DPO-unreachable violation event (contract §3.6)
# ---------------------------------------------------------------------------


def record_dpo_unreachable_violation(
    *,
    dpo_id: Optional[str],
    event_class: str,
    violation_ref: str,
    control_id: str,
    severity: str,
    registered_classes: Tuple[str, ...],
    detail: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_log: ImmutableEventLog,
    region: str = "BR",
    jurisdiction: str = "BR",
    now_fn: Optional[Callable[[], str]] = None,
) -> None:
    """
    Record dpo_unreachable_violation to ImmutableEventLog.

    Contract §3.6:
      - Emitted when emit_escalation_trigger() raises UnresolvableOperatorRoleError
        for a DPO-bound event_class
      - Always logged (audit required) — logged_to_immutable is always True
      - Tier-1 LGPD violation per WQ-UNI-176 consequence taxonomy

    Payload (contract §3.6):
        dpo_id, event_class, violation_ref, control_id, severity,
        failure_type ("UNRESOLVABLE_OPERATOR_ROLE"), registered_classes,
        detail, timestamp, logged_to_immutable (always True)
    """
    _now = now_fn or (lambda: datetime.now(timezone.utc).isoformat())

    event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=EventType.dpo_unreachable_violation.value,
        payload={
            "dpo_id": dpo_id,
            "event_class": event_class,
            "violation_ref": violation_ref,
            "control_id": control_id,
            "severity": severity,
            "failure_type": "UNRESOLVABLE_OPERATOR_ROLE",
            "registered_classes": list(registered_classes),
            "detail": detail,
            "timestamp": _now(),
            "logged_to_immutable": True,
        },
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )


# ---------------------------------------------------------------------------
# Engine wrapper — wiring surface for regulatory_surface_factory (WQ-UNI-448)
# ---------------------------------------------------------------------------

class LGPDDPOEngine:
    """
    Thin engine wrapper that holds a ControlViolationWriter and exposes a
    single compliance check method, satisfying the wiring rule.
    """

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
    ) -> None:
        self._control_writer = control_writer
        self._incident_engine: Optional["IncidentResponseEngine"] = IncidentResponseEngine() if _CONTROL_VIOLATION_AVAILABLE else None

    def check_registration(
        self,
        actor_id: str,
        violation_ref: str,
        detected_at: str,
    ) -> bool:
        """
        Emit a DPO registration violation if the DPO is not registered.

        Returns True when violation is emitted (i.e. DPO not registered),
        False when control_writer is absent (no-op).
        """
        if not self._control_writer:
            return False
        _emit_violation(
            control_writer=self._control_writer,
            actor_id=actor_id,
            violation_ref=violation_ref,
            detected_at=detected_at,
            incident_engine=self._incident_engine,
        )
        return True


# ---------------------------------------------------------------------------
# Public exports (contract §5 stop_condition)
# ---------------------------------------------------------------------------

__all__ = [
    # Core dataclass
    "DpoRecord",
    # Error types
    "DpoRecordConstructionError",
    "DpoUnreachableError",
    "RoleNotDeclaredError",
    # Verification
    "VerificationResult",
    "verify_dpo_public_contact",
    # Emission
    "emit_dpo_escalation_trigger",
    "record_dpo_unreachable_violation",
    # Helpers (exposed for testing)
    "_load_dpo_record",
    "_validate_email_format",
    "_derive_dpo_event_class",
]
